import importlib
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TEMPCHECK_DB", str(tmp_path / "t.db"))
    monkeypatch.delenv("ALERT_WEBHOOK_URL", raising=False)
    import main
    importlib.reload(main)
    with TestClient(main.app) as c:
        yield c


def post(c, unit, value, staff="Maria"):
    return c.post("/api/readings", json={"unit_id": unit, "value": value, "staff": staff}).json()


def test_in_range_reading_is_ok(client):
    r = post(client, "walkin", 38.0)
    assert r["status"] == "ok" and r["alert_id"] is None


def test_limits_cold_hot_frozen(client):
    assert post(client, "prep", 41.0)["status"] == "ok"        # boundary is allowed
    assert post(client, "freezer", 3.5)["status"] == "out_of_range"
    assert post(client, "hothold", 128)["status"] == "out_of_range"


def test_out_of_range_creates_alert_and_manager_message(client):
    r = post(client, "prep", 46.4)
    assert r["status"] == "out_of_range" and r["alert_id"]
    d = client.get("/api/today").json()
    assert len(d["outbox"]) == 1 and "Prep line fridge 46.4F" in d["outbox"][0]["body"]
    prep = next(u for u in d["units"] if u["id"] == "prep")
    assert prep["alert"]["state"] == "open"


def test_corrective_action_schedules_recheck_and_ok_recheck_resolves(client):
    r = post(client, "prep", 46.4)
    a = client.post(f"/api/alerts/{r['alert_id']}/action",
                    json={"action": "Moved food to walk-in fridge", "staff": "Maria"}).json()
    assert a["state"] == "action_taken" and a["recheck_due"]
    again = post(client, "prep", 39.0, "Jamal")
    assert again["status"] == "ok"
    d = client.get("/api/today").json()
    prep = next(u for u in d["units"] if u["id"] == "prep")
    assert prep["alert"] is None
    assert d["readings"][0]["is_recheck"] == 1


def test_no_duplicate_alert_while_one_is_open(client):
    post(client, "prep", 46.4)
    post(client, "prep", 47.0)
    assert len(client.get("/api/today").json()["outbox"]) == 1


def test_completion_counter(client):
    post(client, "walkin", 37)
    post(client, "freezer", -1)
    d = client.get("/api/today").json()
    assert (d["checks_done"], d["checks_total"]) == (2, 4)


def test_inspector_csv_has_action(client):
    r = post(client, "prep", 46.4)
    client.post(f"/api/alerts/{r['alert_id']}/action", json={"action": "Adjusted thermostat", "staff": "Priya"})
    csv_text = client.get("/api/report.csv").text
    assert csv_text.splitlines()[0].startswith("time,unit,temp_F,limit,status")
    assert "Adjusted thermostat" in csv_text and "out_of_range" in csv_text


def test_validation_rejects_unknown_unit_and_bad_values(client):
    assert client.post("/api/readings", json={"unit_id": "x", "value": 1, "staff": "M"}).status_code == 404
    assert client.post("/api/readings", json={"unit_id": "prep", "value": 999, "staff": "M"}).status_code == 422
