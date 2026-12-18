"""APP FILE (Flask backend). Run: python app.py  -> http://127.0.0.1:5000
Roles:
 - student : VIEW ONLY (own calendar, monthly/semester %, timetable, assignments, apply leave)
 - staff   : mark/edit attendance, approve leave, choose representatives, edit timetable
 - staff   : also creates subjects + up to 4 assignments per subject
 - rep     : a student chosen by staff; the ONLY role that can tick who submitted each assignment
 - admin   : manages staff, students, semester dates (login: admin / admin@123, not shown on the page)
"""
import os, calendar, datetime as dt
from functools import wraps
from zoneinfo import ZoneInfo
from flask import Flask, render_template, request, redirect, session, flash
from database import get_db, init_db, DB, default_student_profile

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-key")
IST = ZoneInfo("Asia/Kolkata")
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
PERIODS = range(1, 8)   # 7 periods (BREAK after 2, LUNCH after 5 are shown on the timetable page)
init_db()

# Profile fields (Roll No / Staff ID and Name come from the users table)
STUDENT_FIELDS = ["Admission No.", "Admission Date", "Register No.", "Batch", "Programme", "Section", "Semester", "Date of Birth", "Blood Group"]
STAFF_FIELDS = ["Department", "Designation", "Email", "Phone", "Date of Birth", "Blood Group"]

def ensure_profiles():
    """Makes older databases work too: creates the profiles table and fills missing student defaults."""
    db = get_db()
    db.execute("CREATE TABLE IF NOT EXISTS profiles(username TEXT, field TEXT, value TEXT, PRIMARY KEY(username, field))")
    for u in db.execute("SELECT username FROM users WHERE role='student'").fetchall():
        if not db.execute("SELECT 1 FROM profiles WHERE username=? AND field='Register No.'", (u["username"],)).fetchone():
            for k, v in default_student_profile(u["username"]).items():
                db.execute("INSERT OR IGNORE INTO profiles VALUES(?,?,?)", (u["username"], k, v))
    db.commit(); db.close()
ensure_profiles()

def ensure_departments():
    """Creates the department tables. The first time only: sets up AIML and CSE, and puts each student
    in a department by roll number (AIML... -> AIML, CSE... -> CSE). Admin can change it later."""
    db = get_db()
    db.execute("CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS student_dept(username TEXT PRIMARY KEY, dept_id INTEGER)")
    if not db.execute("SELECT 1 FROM settings WHERE key='dept_setup'").fetchone():
        for old, name in (("AM", "AIML"), ("CS", "CSE")):
            db.execute("UPDATE OR IGNORE departments SET name=? WHERE name=?", (name, old))   # from V7
            db.execute("INSERT OR IGNORE INTO departments(name) VALUES(?)", (name,))
            db.execute("INSERT OR IGNORE INTO student_dept SELECT u.username, d.id FROM users u, departments d "
                       "WHERE u.role='student' AND d.name=? AND u.username LIKE ?", (name, name + "%"))
        db.execute("INSERT OR IGNORE INTO settings VALUES('dept_setup','1')")
    db.commit(); db.close()
ensure_departments()

# ---------- staff reminder ----------
REMINDER_HOUR = 9   # 9:00 AM, laptop time

def reminder_due():
    """True from 9 AM (Monday to Saturday) until today's attendance is marked."""
    now = dt.datetime.now(IST)
    if now.weekday() == 6 or now.hour < REMINDER_HOUR:
        return False
    return not get_db().execute("SELECT 1 FROM attendance WHERE date=?", (now.date().isoformat(),)).fetchone()

@app.context_processor
def inject_reminder():
    return {"reminder_due": reminder_due}

def fields_for(role):
    return STUDENT_FIELDS if role == "student" else STAFF_FIELDS

def pretty(label, v):
    if not v:
        return "-"
    if "Date" in label and len(v) == 10 and v[4] == "-":
        y, m, d = v.split("-"); return f"{d}-{m}-{y}"
    return v

def login_required(*roles):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            if "user" not in session:
                return redirect("/")
            if roles and session["role"] not in roles:
                flash("Access denied.")
                return redirect("/home")
            return f(*a, **k)
        return w
    return deco

def semester(db):
    s = {r["key"]: r["value"] for r in db.execute("SELECT * FROM settings")}
    return dt.date.fromisoformat(s.get("sem_start", "2026-08-01")), dt.date.fromisoformat(s.get("sem_end", "2026-11-30"))

def stats(db, user, start, end):
    r = db.execute("SELECT COUNT(*) t, COALESCE(SUM(status='P'),0) p FROM attendance WHERE username=? AND date BETWEEN ? AND ?",
                   (user, start.isoformat(), end.isoformat())).fetchone()
    pct = round(r["p"] * 100 / r["t"], 1) if r["t"] else 0
    return {"present": r["p"], "total": r["t"], "pct": pct}

# ---------- login ----------
@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u, p, role = request.form["username"].strip(), request.form["password"], request.form["role"]
        row = get_db().execute("SELECT * FROM users WHERE username=? AND password=? AND role=?", (u, p, role)).fetchone()
        if row:
            session.update(user=row["username"], role=row["role"], name=row["name"], is_rep=row["is_rep"])
            return redirect("/home")
        flash("Invalid ID, password or role.")
    return render_template("login.html")

@app.route("/home")
@login_required()
def home():
    return redirect({"student": "/student", "staff": "/staff", "admin": "/admin"}[session["role"]])

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")

# ---------- student (view only) ----------
@app.route("/student")
@login_required("student")
def student():
    db, u = get_db(), session["user"]
    start, end = semester(db)
    today = dt.datetime.now(IST).date()
    try:
        y, m = map(int, request.args.get("m", today.strftime("%Y-%m")).split("-"))
        dt.date(y, m, 1)
    except (ValueError, TypeError):
        y, m = today.year, today.month
    recs = {r["date"]: r["status"] for r in db.execute("SELECT date,status FROM attendance WHERE username=?", (u,))}
    weeks = []
    for wk in calendar.monthcalendar(y, m):
        row = []
        for i, d in enumerate(wk):
            if d == 0:
                row.append(None)
            else:
                st = recs.get(f"{y}-{m:02d}-{d:02d}", "")
                row.append({"d": d, "cls": "off" if (i == 6 and not st) else {"P": "present", "A": "absent"}.get(st, "")})
            
        weeks.append(row)
    months, cur = [], dt.date(start.year, start.month, 1)
    while cur <= end:
        last = calendar.monthrange(cur.year, cur.month)[1]
        s = stats(db, u, max(cur, start), min(dt.date(cur.year, cur.month, last), end))
        s["label"], s["key"] = cur.strftime("%B %Y"), cur.strftime("%Y-%m")
        months.append(s)
        cur = dt.date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
    sel = stats(db, u, dt.date(y, m, 1), dt.date(y, m, calendar.monthrange(y, m)[1]))
    pv, nx = (dt.date(y, m, 1) - dt.timedelta(days=1)), dt.date(y, m, 28) + dt.timedelta(days=5)
    periods = []
    if today.weekday() < 6:
        periods = db.execute("SELECT period,subject FROM timetable WHERE day=? AND subject!='' ORDER BY period",
                             (DAYS[today.weekday()],)).fetchall()
    return render_template("student.html", weeks=weeks, month_name=dt.date(y, m, 1).strftime("%B %Y"), months=months,
                           sem=stats(db, u, start, end), sel=sel, prev=pv.strftime("%Y-%m"), next=nx.strftime("%Y-%m"),
                           periods=periods, today=today.strftime("%A, %d %B %Y"), start=start, end=end)

# ---------- staff ----------
@app.route("/staff/reminder")
@login_required("staff")
def staff_reminder():
    return {"due": reminder_due()}

@app.route("/staff", methods=["GET", "POST"])
@login_required("staff")
def staff():
    db = get_db()
    date = request.values.get("date", dt.datetime.now(IST).date().isoformat())
    try:
        dt.date.fromisoformat(date)
    except ValueError:
        date = dt.datetime.now(IST).date().isoformat()
    students = db.execute("SELECT username,name FROM users WHERE role='student' ORDER BY username").fetchall()
    if request.method == "POST":
        for s in students:
            v = request.form.get("s_" + s["username"])
            if v in ("P", "A"):
                db.execute("INSERT OR REPLACE INTO attendance VALUES(?,?,?)", (s["username"], date, v))
            else:
                db.execute("DELETE FROM attendance WHERE username=? AND date=?", (s["username"], date))
        db.commit()
        flash("Attendance saved for " + date)
    cur = {r["username"]: r["status"] for r in db.execute("SELECT username,status FROM attendance WHERE date=?", (date,))}
    cnt = {r["username"]: r["n"] for r in db.execute("SELECT username, SUM(submitted) n FROM submissions GROUP BY username")}
    total_a = db.execute("SELECT COUNT(*) FROM assignments").fetchone()[0]
    return render_template("staff.html", students=students, cur=cur, date=date, cnt=cnt, total_a=total_a)

@app.route("/staff/reps", methods=["GET", "POST"])
@login_required("staff")
def reps():
    db = get_db()
    if request.method == "POST":
        chosen = request.form.getlist("rep")
        db.execute("UPDATE users SET is_rep=0 WHERE role='student'")
        for c in chosen:
            db.execute("UPDATE users SET is_rep=1 WHERE username=?", (c,))
        db.commit()
        flash("Representatives updated.")
    return render_template("staff_reps.html", groups=dept_groups(db))

# ---------- departments ----------
def dept_students(db, dept_id):
    """Students of one department (dept_id None = not assigned to any department)."""
    return db.execute("SELECT u.* FROM users u LEFT JOIN student_dept s ON s.username=u.username "
                      "WHERE u.role='student' AND s.dept_id IS ? ORDER BY u.username", (dept_id,)).fetchall()

def dept_groups(db):
    groups = [{"id": d["id"], "name": d["name"], "students": dept_students(db, d["id"])}
              for d in db.execute("SELECT * FROM departments ORDER BY name").fetchall()]
    rest = dept_students(db, None)
    if rest:
        groups.append({"id": 0, "name": "Not assigned", "students": rest})
    return groups

@app.route("/departments")
@app.route("/departments/<int:did>")
@login_required()
def departments(did=None):
    if session["role"] not in ("admin", "staff"):
        flash("Access denied.")
        return redirect("/home")
    groups = dept_groups(get_db())
    if did is None:
        return render_template("departments.html", dept=None,
                               depts=[{"id": g["id"], "name": g["name"], "n": len(g["students"])} for g in groups])
    g = next((g for g in groups if g["id"] == did), None)
    if not g:
        return redirect("/departments")
    return render_template("departments.html", dept=g["name"], students=g["students"])

def rep_scope(db):
    """Students a representative handles: only those of their own department."""
    r = db.execute("SELECT dept_id FROM student_dept WHERE username=?", (session["user"],)).fetchone()
    return dept_students(db, r["dept_id"] if r else None)

# ---------- assignments ----------
# STAFF creates subjects and max 4 assignments per subject.
# REPRESENTATIVES (chosen by staff) tick which students submitted each assignment.
# Students see only their own status (view only).
def is_rep(db):
    r = db.execute("SELECT is_rep FROM users WHERE username=?", (session["user"],)).fetchone()
    return session["role"] == "student" and bool(r and r["is_rep"])

@app.route("/assignments", methods=["GET", "POST"])
@login_required()
def assignments():
    db = get_db()
    if request.method == "POST":
        if session["role"] != "staff":
            flash("Only staff can create subjects and assignments.")
            return redirect("/assignments")
        f, do = request.form, request.form["do"]
        try:
            if do == "add_subject":
                db.execute("INSERT INTO subjects(name) VALUES(?)", (f["name"].strip(),))
            elif do == "add_assignment":
                n = db.execute("SELECT COUNT(*) FROM assignments WHERE subject_id=?", (f["subject_id"],)).fetchone()[0]
                if n >= 4:
                    raise ValueError("A subject can have only 4 assignments.")
                used = {r[0] for r in db.execute("SELECT number FROM assignments WHERE subject_id=?", (f["subject_id"],))}
                n = next(i for i in range(1, 5) if i not in used) - 1   # first free number, so deleting A2 then adding gives A2 again
                db.execute("INSERT INTO assignments(subject_id,number,title,due_date,created_by) VALUES(?,?,?,?,?)",
                           (f["subject_id"], n + 1, f["title"], f["due"], session["user"]))
            elif do == "del_assignment":
                db.execute("DELETE FROM submissions WHERE assignment_id=?", (f["id"],))
                db.execute("DELETE FROM assignments WHERE id=?", (f["id"],))
            elif do == "del_subject":
                db.execute("DELETE FROM submissions WHERE assignment_id IN (SELECT id FROM assignments WHERE subject_id=?)", (f["id"],))
                db.execute("DELETE FROM assignments WHERE subject_id=?", (f["id"],))
                db.execute("DELETE FROM subjects WHERE id=?", (f["id"],))
            db.commit()
            flash("Saved.")
        except Exception as ex:
            flash("Error: " + str(ex).replace("UNIQUE constraint failed: subjects.name", "Subject already exists."))
        return redirect("/assignments")
    subs = []
    for s in db.execute("SELECT * FROM subjects ORDER BY name"):
        items = db.execute("SELECT a.*, (SELECT COUNT(*) FROM submissions x WHERE x.assignment_id=a.id AND x.submitted=1) done "
                           "FROM assignments a WHERE subject_id=? ORDER BY number", (s["id"],)).fetchall()
        subs.append({"s": s, "rows": items})
    mine = {r["assignment_id"]: r["submitted"] for r in db.execute("SELECT assignment_id,submitted FROM submissions WHERE username=?", (session["user"],))}
    total = db.execute("SELECT COUNT(*) FROM users WHERE role='student'").fetchone()[0]
    if is_rep(db):   # a representative's counts cover only their own department
        mates = {u["username"] for u in rep_scope(db)}
        ticked = db.execute("SELECT assignment_id, username FROM submissions WHERE submitted=1").fetchall()
        for b in subs:
            b["rows"] = [dict(a, done=sum(1 for t in ticked if t["assignment_id"] == a["id"] and t["username"] in mates)) for a in b["rows"]]
        total = len(mates)
    return render_template("assignments.html", subs=subs, mine=mine, total=total, rep=is_rep(db), today=dt.datetime.now(IST).date().isoformat())

@app.route("/assignments/<int:aid>", methods=["GET", "POST"])
@login_required()
def review(aid):
    db = get_db()
    a = db.execute("SELECT a.*, s.name subject FROM assignments a JOIN subjects s ON s.id=a.subject_id WHERE a.id=?", (aid,)).fetchone()
    can_edit = is_rep(db)
    if not a or not (can_edit or session["role"] in ("staff", "admin")):
        flash("Access denied.")
        return redirect("/assignments")
    students = db.execute("SELECT username,name FROM users WHERE role='student' ORDER BY username").fetchall()
    if can_edit:
        students = rep_scope(db)
    if request.method == "POST":
        if not can_edit:
            flash("Only representatives can edit submissions.")
            return redirect(f"/assignments/{aid}")
        for s in students:
            v = 1 if request.form.get("s_" + s["username"]) else 0
            db.execute("INSERT OR REPLACE INTO submissions VALUES(?,?,?)", (aid, s["username"], v))
        db.commit()
        flash("Submissions saved.")
    done = {r["username"]: r["submitted"] for r in db.execute("SELECT username,submitted FROM submissions WHERE assignment_id=?", (aid,))}
    return render_template("review.html", a=a, students=students, done=done, can_edit=can_edit)

# ---------- timetable ----------
@app.route("/timetable", methods=["GET", "POST"])
@login_required()
def timetable():
    db = get_db()
    can_edit = session["role"] in ("staff", "admin")
    if request.method == "POST" and can_edit:
        for d in DAYS:
            for p in PERIODS:
                db.execute("INSERT OR REPLACE INTO timetable VALUES(?,?,?)", (d, p, request.form.get(f"{d}{p}", "").strip()))
        db.commit()
        flash("Timetable saved.")
    tt = {r["day"] + str(r["period"]): r["subject"] for r in db.execute("SELECT * FROM timetable")}
    today = DAYS[dt.datetime.now(IST).date().weekday()] if dt.datetime.now(IST).date().weekday() < 6 else "Sunday"
    return render_template("timetable.html", tt=tt, days=DAYS, periods=PERIODS, can_edit=can_edit, today=today)

# ---------- leave ----------
@app.route("/leave", methods=["GET", "POST"])
@login_required()
def leave():
    db = get_db()
    if request.method == "POST":
        if session["role"] == "student":
            if request.form["to"] < request.form["from"]:
                flash("'To' date cannot be before 'From' date.")
                return redirect("/leave")
            db.execute("INSERT INTO leaves(username,from_date,to_date,reason) VALUES(?,?,?,?)",
                       (session["user"], request.form["from"], request.form["to"], request.form["reason"]))
            flash("Leave request submitted.")
        elif session["role"] in ("staff", "admin"):
            db.execute("UPDATE leaves SET status=?, decided_by=? WHERE id=?",
                       (request.form["decision"], session["name"], request.form["id"]))
        db.commit()
        return redirect("/leave")
    q = "SELECT * FROM leaves " + ("WHERE username=? " if session["role"] == "student" else "") + "ORDER BY id DESC"
    rows = db.execute(q, (session["user"],) if session["role"] == "student" else ()).fetchall()
    return render_template("leave.html", rows=rows)

# ---------- profile ----------
def profile_rows(db, u):
    vals = {r["field"]: r["value"] for r in db.execute("SELECT field,value FROM profiles WHERE username=?", (u["username"],))}
    rows = [("Roll No" if u["role"] == "student" else "Staff ID", u["username"]), ("Name", u["name"])]
    return rows + [(k, pretty(k, vals.get(k, ""))) for k in fields_for(u["role"])]

@app.route("/profile")
@login_required("student", "staff")
def profile():
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE username=?", (session["user"],)).fetchone()
    return render_template("profile.html", rows=profile_rows(db, u), role=u["role"])

@app.route("/admin/profile/<username>", methods=["GET", "POST"])
@login_required("admin")
def admin_profile(username):
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE username=? AND role!='admin'", (username,)).fetchone()
    if not u:
        return redirect("/admin")
    fields = fields_for(u["role"])
    if request.method == "POST":
        db.execute("UPDATE users SET name=? WHERE username=?", (request.form["name"].strip() or u["name"], username))
        for i, k in enumerate(fields):
            db.execute("INSERT OR REPLACE INTO profiles VALUES(?,?,?)", (username, k, request.form.get(f"f{i}", "").strip()))
        db.commit()
        flash("Profile saved.")
        return redirect(f"/admin/profile/{username}")
    vals = {r["field"]: r["value"] for r in db.execute("SELECT field,value FROM profiles WHERE username=?", (username,))}
    return render_template("admin_profile.html", u=u, fields=[(f"f{i}", k, vals.get(k, ""), "date" if "Date" in k else "text") for i, k in enumerate(fields)])

# ---------- admin ----------
@app.route("/admin", methods=["GET", "POST"])
@login_required("admin")
def admin():
    db = get_db()
    if request.method == "POST":
        f, do = request.form, request.form["do"]
        try:
            if do == "add_staff":
                db.execute("INSERT INTO users VALUES(?,?,?,?,0)", (f["username"].strip(), f["password"], "staff", f["name"]))
            elif do == "add_student":
                if not (f["password"].isdigit() and len(f["password"]) == 4):
                    raise ValueError("Student password must be a 4-digit number.")
                roll = f["username"].strip().upper()
                db.execute("INSERT INTO users VALUES(?,?,?,?,0)", (roll, f["password"], "student", f["name"]))
                for k, v in default_student_profile(roll).items():
                    db.execute("INSERT OR IGNORE INTO profiles VALUES(?,?,?)", (roll, k, v))
                if f.get("dept"):
                    db.execute("INSERT OR REPLACE INTO student_dept VALUES(?,?)", (roll, f["dept"]))
            elif do == "update":
                if f["role"] == "student" and not (f["password"].isdigit() and len(f["password"]) == 4):
                    raise ValueError("Student password must be a 4-digit number.")
                db.execute("UPDATE users SET name=?, password=? WHERE username=?", (f["name"], f["password"], f["username"]))
            elif do == "delete":
                db.execute("DELETE FROM users WHERE username=? AND role!='admin'", (f["username"],))
                db.execute("DELETE FROM attendance WHERE username=?", (f["username"],))
                db.execute("DELETE FROM profiles WHERE username=?", (f["username"],))
                db.execute("DELETE FROM student_dept WHERE username=?", (f["username"],))
            elif do == "add_dept":
                name = f["name"].strip().upper()
                if not name:
                    raise ValueError("Enter a department name.")
                db.execute("INSERT INTO departments(name) VALUES(?)", (name,))
            elif do == "del_dept":
                db.execute("DELETE FROM student_dept WHERE dept_id=?", (f["id"],))
                db.execute("DELETE FROM departments WHERE id=?", (f["id"],))
            elif do == "set_depts":
                for r in db.execute("SELECT username FROM users WHERE role='student'").fetchall():
                    d = f.get("d_" + r["username"])
                    if d:
                        db.execute("INSERT OR REPLACE INTO student_dept VALUES(?,?)", (r["username"], d))
                    elif d == "":
                        db.execute("DELETE FROM student_dept WHERE username=?", (r["username"],))
            elif do == "semester":
                db.execute("UPDATE settings SET value=? WHERE key='sem_start'", (f["start"],))
                db.execute("UPDATE settings SET value=? WHERE key='sem_end'", (f["end"],))
            db.commit()
            flash("Saved.")
        except Exception as e:
            db.rollback()
            flash("Error: " + str(e).replace("UNIQUE constraint failed: users.username", "This ID already exists.").replace("UNIQUE constraint failed: departments.name", "Department already exists."))
    start, end = semester(db)
    return render_template("admin.html", staff=db.execute("SELECT * FROM users WHERE role='staff'").fetchall(),
                           students=db.execute("SELECT * FROM users WHERE role='student' ORDER BY username").fetchall(), start=start, end=end,
                           depts=db.execute("SELECT d.id, d.name, COUNT(s.username) n FROM departments d LEFT JOIN student_dept s ON s.dept_id=d.id GROUP BY d.id ORDER BY d.name").fetchall(),
                           sdept={r["username"]: r["dept_id"] for r in db.execute("SELECT * FROM student_dept")})

if __name__ == "__main__":
    # host="0.0.0.0" lets your PHONE open the site (same WiFi) as well as the laptop.
    if os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        import socket
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80)); ip = s.getsockname()[0]; s.close()
        except Exception:
            ip = "<your-laptop-ip>"
        print(f"\n  Laptop : http://127.0.0.1:5000\n  Phone  : http://{ip}:5000   (phone and laptop on the same WiFi)\n")
    # debug is OFF by default (debug + 0.0.0.0 lets anyone on the WiFi run code). Set FLASK_DEBUG=1 only on your own laptop.
    app.run(host="0.0.0.0", port=5000, debug=os.environ.get("FLASK_DEBUG") == "1")
