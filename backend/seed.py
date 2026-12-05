"""Reset the demo database and add two fictional morning checks for today."""
import os, sqlite3
from datetime import datetime, timedelta
os.environ.setdefault("TEMPCHECK_DB", os.path.join(os.path.dirname(__file__), "tempcheck.db"))
import main

if os.path.exists(main.DB_PATH):
    os.remove(main.DB_PATH)
main.init_db()
base = datetime.now().replace(microsecond=0)
with main.db() as con:
    for unit, value, staff, mins in [("walkin", 37.4, "Jamal", 310), ("freezer", -2.0, "Jamal", 305)]:
        con.execute("INSERT INTO readings (unit_id, value, staff, status, created_at) VALUES (?,?,?,?,?)",
                    (unit, value, staff, "ok", (base - timedelta(minutes=mins)).isoformat()))
print("seeded", main.DB_PATH)
