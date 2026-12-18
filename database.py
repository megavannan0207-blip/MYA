"""DATABASE FILE. Uses Postgres when DATABASE_URL is set (Vercel), otherwise a local SQLite file.
Tables are created automatically and existing data is never erased.
Run `python database.py --reset` to ERASE the local SQLite file and rebuild it.
Seeds only: admin account + 28 students (CSE24001 - CSE24028) with random unique 4-digit passwords."""
import os, random, re, sqlite3, sys

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "attendance.db")
DATABASE_URL = os.getenv("DATABASE_URL", "")
PG = bool(DATABASE_URL)
if os.getenv("VERCEL") and not PG:
    raise RuntimeError("DATABASE_URL is not set. Add it in Vercel: Settings > Environment Variables.")

# primary key and value columns, used to turn SQLite "INSERT OR REPLACE" into Postgres upserts
REPLACE = {"attendance": ("username,date", ["status"]), "timetable": ("day,period", ["subject"]),
           "submissions": ("assignment_id,username", ["submitted"]), "profiles": ("username,field", ["value"]),
           "student_dept": ("username", ["dept_id"])}

def tr(sql):
    """Translates the app's SQLite-style SQL into Postgres SQL."""
    s = sql.replace("%", "%%").replace("?", "%s")
    s = s.replace(" IS %s", " IS NOT DISTINCT FROM %s").replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
    s = s.replace("SUM(status='P')", "SUM(CASE WHEN status='P' THEN 1 ELSE 0 END)").replace("UPDATE OR IGNORE", "UPDATE")
    m = re.match(r"\s*INSERT OR REPLACE INTO (\w+)(.*)$", s, re.S)
    if m:
        t, rest = m.groups(); pk, cols = REPLACE[t]
        return f"INSERT INTO {t}{rest} ON CONFLICT ({pk}) DO UPDATE SET " + ",".join(f"{c}=EXCLUDED.{c}" for c in cols)
    m = re.match(r"\s*INSERT OR IGNORE INTO (.*)$", s, re.S)
    return "INSERT INTO " + m.group(1) + " ON CONFLICT DO NOTHING" if m else s

class Row(dict):
    """A row that works like sqlite3.Row: row["name"] and row[0] both work."""
    def __getitem__(self, k): return list(self.values())[k] if isinstance(k, int) else dict.__getitem__(self, k)

def _row_factory(cur):
    names = [c.name for c in cur.description] if cur.description else []
    return lambda vals: Row(zip(names, vals))

class _PG:
    def __init__(self):
        import psycopg
        self.c = psycopg.connect(DATABASE_URL, autocommit=True, row_factory=_row_factory, prepare_threshold=None)
    def execute(self, sql, args=()):
        cur = self.c.cursor(); cur.execute(tr(sql), tuple(args)); return cur
    def executescript(self, script):
        for part in script.split(";"):
            if part.strip(): self.execute(part)
    def commit(self): pass
    def close(self): self.c.close()

def get_db():
    if PG: return _PG()
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row; return c

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, password TEXT NOT NULL, role TEXT NOT NULL,
                   name TEXT NOT NULL, is_rep INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS attendance(username TEXT, date TEXT, status TEXT, PRIMARY KEY(username,date));
CREATE TABLE IF NOT EXISTS timetable(day TEXT, period INTEGER, subject TEXT, PRIMARY KEY(day,period));
CREATE TABLE IF NOT EXISTS leaves(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, from_date TEXT, to_date TEXT,
                    reason TEXT, status TEXT DEFAULT 'Pending', decided_by TEXT);
CREATE TABLE IF NOT EXISTS subjects(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS assignments(id INTEGER PRIMARY KEY AUTOINCREMENT, subject_id INTEGER, number INTEGER,
                         title TEXT, due_date TEXT, created_by TEXT, UNIQUE(subject_id,number));
CREATE TABLE IF NOT EXISTS submissions(assignment_id INTEGER, username TEXT, submitted INTEGER DEFAULT 0,
                         PRIMARY KEY(assignment_id,username));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS profiles(username TEXT, field TEXT, value TEXT, PRIMARY KEY(username, field));
CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS student_dept(username TEXT PRIMARY KEY, dept_id INTEGER);
"""

def default_student_profile(roll):
    """Default profile values for a student (admin can edit all of them later)."""
    tail = "".join(ch for ch in roll if ch.isdigit())[-3:].zfill(3)
    return {"Register No.": "110524148" + tail, "Batch": "2024-2028",
            "Programme": "B.E - CSE (ARTIFICIAL INTELLIGENCE AND MACHINE LEARNING ENGINEERING)",
            "Section": "A", "Semester": "5 SEMESTER"}

def init_db(reset=False):
    if reset and not PG and os.path.exists(DB): os.remove(DB)
    db = get_db(); db.executescript(SCHEMA)
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        db.execute("INSERT OR IGNORE INTO users VALUES('admin','admin@123','admin','Administrator',0)")
        pins = random.sample(range(1000, 10000), 28); lines = ["Roll Number  Password"]
        for i in range(1, 29):
            roll = f"CSE24{i:03d}"
            db.execute("INSERT OR IGNORE INTO users VALUES(?,?,?,?,0)", (roll, str(pins[i-1]), "student", f"Student {roll}"))
            lines.append(f"{roll}     {pins[i-1]}")
            for k, v in default_student_profile(roll).items():
                db.execute("INSERT OR IGNORE INTO profiles VALUES(?,?,?)", (roll, k, v))
        try: open(os.path.join(os.path.dirname(DB), "student_credentials.txt"), "w").write("\n".join(lines))
        except OSError: pass   # read-only server: the admin page shows all passwords
    db.execute("INSERT OR IGNORE INTO settings VALUES('sem_start','2026-08-01')")   # always, so a half-finished first start repairs itself
    db.execute("INSERT OR IGNORE INTO settings VALUES('sem_end','2026-11-30')")
    db.commit(); db.close()

if __name__ == "__main__":
    init_db(reset="--reset" in sys.argv)
    print("Database ready.")
