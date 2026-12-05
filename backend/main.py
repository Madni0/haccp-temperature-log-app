"""TempCheck: HACCP kitchen temperature log API for restaurants.

Staff log fridge, freezer and hot-holding temperatures from the mobile app.
Every reading is checked against its safe limit. An out-of-range reading
raises an alert, asks for a corrective action, schedules a re-check and
notifies the manager (webhook to n8n / Slack / SMS, simulated in the demo).
The manager dashboard and an inspector-ready CSV read from the same log.

Sample data is fictional ("Harbor Street Bistro").
"""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import urllib.request
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

HERE = Path(__file__).parent
DB_PATH = Path(os.environ.get("TEMPCHECK_DB", HERE / "tempcheck.db"))
WEBHOOK_URL = os.environ.get("ALERT_WEBHOOK_URL", "")  # e.g. your n8n webhook
RECHECK_MINUTES = int(os.environ.get("RECHECK_MINUTES", "30"))
BUSINESS = os.environ.get("BUSINESS_NAME", "Harbor Street Bistro (fictional)")

# Limits follow the US FDA Food Code (cold holding 41F or below, hot holding
# 135F or above, frozen 0F or below). UK kitchens can switch to Celsius limits
# (e.g. chilled 8C legal maximum, 5C recommended) by editing this list.
UNITS = [
    {"id": "walkin", "name": "Walk-in fridge", "kind": "cold", "max": 41.0, "min": None},
    {"id": "prep", "name": "Prep line fridge", "kind": "cold", "max": 41.0, "min": None},
    {"id": "freezer", "name": "Freezer", "kind": "frozen", "max": 0.0, "min": None},
    {"id": "hothold", "name": "Hot holding (soup)", "kind": "hot", "max": None, "min": 135.0},
]
UNIT_BY_ID = {u["id"]: u for u in UNITS}
CORRECTIVE_ACTIONS = [
    "Moved food to walk-in fridge",
    "Discarded food above 41F for over 4 hours",
    "Adjusted thermostat",
    "Reheated to 165F",
    "Called refrigeration engineer",
]


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db() -> None:
    with db() as con:
        con.executescript(
            """
            CREATE TABLE IF NOT EXISTS readings (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              unit_id TEXT NOT NULL,
              value REAL NOT NULL,
              staff TEXT NOT NULL,
              status TEXT NOT NULL,          -- ok | out_of_range
              created_at TEXT NOT NULL,
              is_recheck INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS alerts (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              reading_id INTEGER NOT NULL,
              unit_id TEXT NOT NULL,
              message TEXT NOT NULL,
              state TEXT NOT NULL,           -- open | action_taken | resolved
              action TEXT,
              action_by TEXT,
              action_at TEXT,
              recheck_due TEXT,
              resolved_at TEXT,
              created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS outbox (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              channel TEXT NOT NULL,
              body TEXT NOT NULL,
              delivered INTEGER NOT NULL,
              created_at TEXT NOT NULL
            );
            """
        )


def evaluate(unit: dict, value: float) -> tuple[str, str]:
    """Return (status, limit text) for a reading."""
    if unit["max"] is not None and value > unit["max"]:
        return "out_of_range", f"max {unit['max']:g}F"
    if unit["min"] is not None and value < unit["min"]:
        return "out_of_range", f"min {unit['min']:g}F"
    limit = f"max {unit['max']:g}F" if unit["max"] is not None else f"min {unit['min']:g}F"
    return "ok", limit


def notify(body: dict) -> None:
    """Send the manager alert to the webhook; always keep a copy in the outbox."""
    delivered = 0
    if WEBHOOK_URL:
        try:
            req = urllib.request.Request(
                WEBHOOK_URL, data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=5)
            delivered = 1
        except Exception:  # keep logging even if the webhook is down
            delivered = 0
    with db() as con:
        con.execute(
            "INSERT INTO outbox (channel, body, delivered, created_at) VALUES (?,?,?,?)",
            ("webhook" if WEBHOOK_URL else "simulated", body["text"], delivered, now().isoformat()))


class ReadingIn(BaseModel):
    unit_id: str
    value: float = Field(ge=-60, le=250)
    staff: str = Field(min_length=1, max_length=40)


class ActionIn(BaseModel):
    action: str = Field(min_length=3, max_length=200)
    staff: str = Field(min_length=1, max_length=40)


@asynccontextmanager
async def lifespan(_app):
    init_db()
    yield


app = FastAPI(title="TempCheck HACCP temperature log", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/api/units")
def units() -> dict:
    return {"business": BUSINESS, "units": UNITS, "actions": CORRECTIVE_ACTIONS}


@app.post("/api/readings")
def add_reading(r: ReadingIn) -> dict:
    init_db()
    unit = UNIT_BY_ID.get(r.unit_id)
    if not unit:
        raise HTTPException(404, "unknown unit")
    status, limit = evaluate(unit, r.value)
    ts = now()
    with db() as con:
        open_alert = con.execute(
            "SELECT * FROM alerts WHERE unit_id=? AND state!='resolved' ORDER BY id DESC LIMIT 1",
            (unit["id"],)).fetchone()
        is_recheck = 1 if open_alert else 0
        cur = con.execute(
            "INSERT INTO readings (unit_id, value, staff, status, created_at, is_recheck) VALUES (?,?,?,?,?,?)",
            (unit["id"], r.value, r.staff, status, ts.isoformat(), is_recheck))
        reading_id = cur.lastrowid
        alert_id = None
        if status == "out_of_range" and not open_alert:
            msg = f"{unit['name']} reads {r.value:g}F ({limit}). Logged by {r.staff} at {ts:%H:%M}."
            alert_id = con.execute(
                "INSERT INTO alerts (reading_id, unit_id, message, state, created_at) VALUES (?,?,?,?,?)",
                (reading_id, unit["id"], msg, "open", ts.isoformat())).lastrowid
        elif status == "ok" and open_alert and open_alert["state"] == "action_taken":
            con.execute("UPDATE alerts SET state='resolved', resolved_at=? WHERE id=?",
                        (ts.isoformat(), open_alert["id"]))
    if alert_id:
        notify({"type": "temperature_alert", "unit": unit["name"], "value": r.value,
                "limit": limit, "staff": r.staff, "at": ts.isoformat(),
                "text": f"TEMP ALERT {BUSINESS}: {unit['name']} {r.value:g}F ({limit}), logged by {r.staff} {ts:%H:%M}"})
    return {"id": reading_id, "status": status, "limit": limit, "alert_id": alert_id,
            "unit": unit["name"], "value": r.value, "at": ts.isoformat()}


@app.post("/api/alerts/{alert_id}/action")
def add_action(alert_id: int, a: ActionIn) -> dict:
    ts = now()
    due = ts + timedelta(minutes=RECHECK_MINUTES)
    with db() as con:
        row = con.execute("SELECT * FROM alerts WHERE id=?", (alert_id,)).fetchone()
        if not row:
            raise HTTPException(404, "unknown alert")
        con.execute(
            "UPDATE alerts SET state='action_taken', action=?, action_by=?, action_at=?, recheck_due=? WHERE id=?",
            (a.action, a.staff, ts.isoformat(), due.isoformat(), alert_id))
    return {"alert_id": alert_id, "state": "action_taken", "recheck_due": due.isoformat()}


def _today_rows(con: sqlite3.Connection, table: str) -> list[dict]:
    start = now().replace(hour=0, minute=0, second=0).isoformat()
    return [dict(x) for x in con.execute(
        f"SELECT * FROM {table} WHERE created_at >= ? ORDER BY id DESC", (start,))]


@app.get("/api/today")
def today() -> dict:
    init_db()
    with db() as con:
        readings = _today_rows(con, "readings")
        alerts = _today_rows(con, "alerts")
        outbox = _today_rows(con, "outbox")
        open_alerts = [dict(x) for x in con.execute(
            "SELECT * FROM alerts WHERE state!='resolved' ORDER BY id DESC")]
    latest = {}
    for r in reversed(readings):
        latest[r["unit_id"]] = r
    units_view = []
    for u in UNITS:
        alert = next((a for a in open_alerts if a["unit_id"] == u["id"]), None)
        units_view.append({**u, "latest": latest.get(u["id"]), "alert": alert})
    done = sum(1 for u in UNITS if u["id"] in latest)
    for r in readings:
        r["unit"] = UNIT_BY_ID[r["unit_id"]]["name"]
    return {"business": BUSINESS, "units": units_view, "readings": readings,
            "alerts": alerts, "outbox": outbox,
            "checks_done": done, "checks_total": len(UNITS)}


@app.get("/api/report.csv", response_class=PlainTextResponse)
def report_csv() -> str:
    """Inspector-ready log: every reading with its limit, status and corrective action."""
    with db() as con:
        rows = con.execute("SELECT * FROM readings ORDER BY id").fetchall()
        alerts = {a["reading_id"]: a for a in con.execute("SELECT * FROM alerts")}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["time", "unit", "temp_F", "limit", "status", "logged_by", "recheck",
                "corrective_action", "action_by"])
    for r in rows:
        unit = UNIT_BY_ID[r["unit_id"]]
        _, limit = evaluate(unit, r["value"])
        a = alerts.get(r["id"])
        w.writerow([r["created_at"], unit["name"], r["value"], limit, r["status"], r["staff"],
                    "yes" if r["is_recheck"] else "no",
                    a["action"] if a else "", a["action_by"] if a else ""])
    return buf.getvalue()


@app.get("/")
def dashboard() -> FileResponse:
    return FileResponse(HERE / "dashboard.html")


_web = HERE.parent / "app" / "dist"
if _web.exists():
    app.mount("/app", StaticFiles(directory=_web, html=True), name="app")
