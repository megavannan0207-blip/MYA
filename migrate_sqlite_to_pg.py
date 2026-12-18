"""Copies your old SQLite data (attendance.db) into Postgres. Run it once from your PC.
PowerShell:  $env:DATABASE_URL="postgresql://..."; python migrate_sqlite_to_pg.py "C:\path\to\attendance.db"
WARNING: replaces everything currently in the Postgres tables."""
import sqlite3, sys, os
if not os.getenv("DATABASE_URL"): sys.exit("Set DATABASE_URL first.")
import database
src = sqlite3.connect(sys.argv[1] if len(sys.argv) > 1 else database.DB); pg = database.get_db()
database.init_db()
tables = ["users", "attendance", "timetable", "leaves", "subjects", "assignments", "submissions", "settings", "profiles", "departments", "student_dept"]
for t in tables: pg.execute(f"DELETE FROM {t}")
for t in tables:
    try: cur = src.execute(f"SELECT * FROM {t}")
    except sqlite3.OperationalError: continue
    cols = [c[0] for c in cur.description]; n = 0
    for r in cur:
        pg.execute(f"INSERT INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", r); n += 1
    print(t, n)
for t in ("leaves", "subjects", "assignments", "departments"):
    pg.execute(f"SELECT setval(pg_get_serial_sequence('{t}','id'), COALESCE((SELECT MAX(id) FROM {t}),0)+1, false)")
print("Done.")
