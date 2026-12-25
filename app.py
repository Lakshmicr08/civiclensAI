import math, os, secrets, sqlite3, uuid, webbrowser, threading
from functools import wraps
import joblib
from flask import Flask, g, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from sklearn.metrics.pairwise import cosine_similarity
from train import train

os.chdir(os.path.dirname(os.path.abspath(__file__)))
if not os.path.exists("model/models.joblib"):
    train()
try:
    MODELS = joblib.load("model/models.joblib")
except Exception:            # model made by another library version
    train(); MODELS = joblib.load("model/models.joblib")

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
DISTRICTS = {"Mandya": (12.524, 76.896), "Mysuru": (12.296, 76.639), "Bengaluru": (12.972, 77.595)}
DEPTS = {"Road": "Public Works", "Water Supply": "Rural Water Supply", "Electricity": "Electricity Supply (ESCOM)",
         "Streetlight": "Panchayat Lighting", "Garbage": "Sanitation", "Drainage": "Drainage and Sewerage",
         "Public Health": "Health"}
STATUSES = ["Submitted", "Assigned", "In Progress", "Resolved", "Rejected"]
EXAMPLES = ["Large pothole on the road near the school, accident may happen",
            "No drinking water supply in our street for three days",
            "Street light not working near the bus stand",
            "Garbage not collected near the market for the past week",
            "Open drain without cover, children are at risk"]

def db():
    if "db" not in g:
        g.db = sqlite3.connect("civiclens.db"); g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close(_):
    if "db" in g: g.db.close()

def q(sql, *a):
    return db().execute(sql, a).fetchall()

def run(sql, *a):
    cur = db().execute(sql, a); db().commit(); return cur.lastrowid

def init_db():
    con = sqlite3.connect("civiclens.db")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, pw TEXT, role TEXT, district TEXT);
    CREATE TABLE IF NOT EXISTS complaints(id INTEGER PRIMARY KEY, user_id INT, text TEXT, photo TEXT, address TEXT, pin TEXT,
      lat REAL, lon REAL, district TEXT, category TEXT, department TEXT, priority TEXT, status TEXT DEFAULT 'Submitted',
      parent INT, score REAL, created TEXT DEFAULT (datetime('now','localtime')));
    CREATE TABLE IF NOT EXISTS updates(id INTEGER PRIMARY KEY, cid INT, status TEXT, note TEXT,
      at TEXT DEFAULT (datetime('now','localtime')));
    CREATE TABLE IF NOT EXISTS providers(id INTEGER PRIMARY KEY, name TEXT, trade TEXT, district TEXT, phone TEXT);
    """)
    if not con.execute("SELECT 1 FROM users").fetchone():
        admins = [("Main Coordinator", "coordinator@civiclens.in", "coordinator", None)]
        admins += [(f"{d} Admin", f"{d.lower()}@civiclens.in", "admin", d) for d in DISTRICTS]
        for n, e, r, d in admins:
            con.execute("INSERT INTO users(name,email,pw,role,district) VALUES(?,?,?,?,?)",
                        (n, e, generate_password_hash("Admin@123"), r, d))
        for d in DISTRICTS:
            for t in ("Plumber", "Electrician"):
                con.execute("INSERT INTO providers(name,trade,district,phone) VALUES(?,?,?,?)",
                            (f"Sample {t} ({d})", t, d, "00000 00000"))
    con.commit(); con.close()

def km(a, b, c, d):
    x = math.radians(d - b) * math.cos(math.radians((a + c) / 2)); y = math.radians(c - a)
    return 6371 * math.hypot(x, y)

def find_district(pin, lat, lon):
    if lat is not None and lon is not None:
        d = min(DISTRICTS, key=lambda k: km(lat, lon, *DISTRICTS[k]))
        if km(lat, lon, *DISTRICTS[d]) <= 50: return d
    for prefixes, d in ((("560",), "Bengaluru"), (("5714", "5718"), "Mandya"), (("570", "5711", "5713", "5716"), "Mysuru")):
        if pin.startswith(prefixes): return d

def find_duplicate(text, district, category, pin, lat, lon):
    rows = q("SELECT * FROM complaints WHERE district=? AND category=? AND parent IS NULL "
             "AND status NOT IN ('Resolved','Rejected')", district, category)
    near = [r for r in rows if (km(lat, lon, r["lat"], r["lon"]) <= 0.5
            if lat is not None and lon is not None and r["lat"] is not None and r["lon"] is not None else r["pin"] == pin)]
    if not near: return None, 0
    vec = MODELS["category"][0]
    scores = cosine_similarity(vec.transform([text]), vec.transform([r["text"] for r in near]))[0]
    i = scores.argmax()
    return (near[i]["id"], float(scores[i])) if scores[i] >= 0.5 else (None, 0)

def need(*roles):
    def deco(f):
        @wraps(f)
        def inner(*a, **k):
            if "uid" not in session: return redirect(url_for("login"))
            if roles and session["role"] not in roles: abort(403)
            return f(*a, **k)
        return inner
    return deco

@app.before_request
def csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]: abort(400)

@app.route("/")
def home():
    if "uid" not in session: return render_template("auth.html", mode="login")
    return redirect(url_for("dashboard" if session["role"] == "citizen" else "admin"))

def sign_in(u):
    session.clear(); session.update(uid=u["id"], name=u["name"], role=u["role"], district=u["district"])
    return redirect(url_for("home"))

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        email = f["email"].strip().lower()
        if len(f["password"]) < 6: flash("Use a password of at least 6 characters.")
        elif q("SELECT 1 FROM users WHERE email=?", email): flash("That email is already registered. Log in instead.")
        else:
            uid = run("INSERT INTO users(name,email,pw,role) VALUES(?,?,?,'citizen')",
                      f["name"].strip(), email, generate_password_hash(f["password"]))
            return sign_in(q("SELECT * FROM users WHERE id=?", uid)[0])
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = q("SELECT * FROM users WHERE email=?", request.form["email"].strip().lower())
        if u and check_password_hash(u[0]["pw"], request.form["password"]): return sign_in(u[0])
        flash("Email or password is wrong.")
    return render_template("auth.html", mode="login")

@app.route("/logout")
def logout():
    session.clear(); return redirect("/")

LIST = ("SELECT c.*, u.name, (SELECT COUNT(DISTINCT user_id) FROM complaints x "
        "WHERE x.id=COALESCE(c.parent,c.id) OR x.parent=COALESCE(c.parent,c.id)) affected "
        "FROM complaints c JOIN users u ON u.id=c.user_id ")

@app.route("/dashboard")
@need("citizen")
def dashboard():
    return render_template("dashboard.html", rows=q(LIST + "WHERE user_id=? ORDER BY c.id DESC", session["uid"]))

@app.route("/new", methods=["GET", "POST"])
@need("citizen")
def new():
    if request.method == "POST":
        f = request.form
        text, address, pin = f["text"].strip(), f["address"].strip(), f["pin"].strip()
        try: lat, lon = float(f["lat"]), float(f["lon"])
        except ValueError: lat = lon = None
        district = f["district"] if f["district"] in DISTRICTS else find_district(pin, lat, lon)
        pic = request.files.get("photo"); photo = None
        ext = os.path.splitext(pic.filename)[1].lower() if pic and pic.filename else ""
        if not (text and address and pin.isdigit() and len(pin) == 6):
            flash("Enter the problem, the address and a 6-digit PIN code.")
        elif not district: flash("We could not identify the district from this PIN. Choose it from the list.")
        elif ext not in ("", ".jpg", ".jpeg", ".png", ".webp"): flash("Upload a JPG, PNG or WEBP photo.")
        else:
            if ext:
                photo = uuid.uuid4().hex + ext; pic.save(os.path.join("static/uploads", photo))
            category = MODELS["category"].predict([text])[0]
            priority = MODELS["priority"].predict([text])[0]
            if any(w in text.lower() for w in ("danger", "injur", "accident", "spark", "urgent", "risk")): priority = "High"
            parent, score = find_duplicate(text, district, category, pin, lat, lon)
            status = q("SELECT status FROM complaints WHERE id=?", parent)[0]["status"] if parent else "Submitted"
            cid = run("INSERT INTO complaints(user_id,text,photo,address,pin,lat,lon,district,category,department,priority,status,parent,score)"
                      " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", session["uid"], text, photo, address, pin, lat, lon,
                      district, category, DEPTS[category], priority, status, parent, score)
            run("INSERT INTO updates(cid,status,note) VALUES(?,?,?)", cid, status,
                f"Matched with complaint #{parent}" if parent else "Complaint received")
            return redirect(url_for("detail", cid=cid))
    return render_template("new.html", examples=EXAMPLES, districts=DISTRICTS)

def get_complaint(cid):
    r = q(LIST + "WHERE c.id=?", cid)
    if not r: abort(404)
    c = r[0]
    if session["role"] == "citizen" and c["user_id"] != session["uid"]: abort(403)
    if session["role"] == "admin" and c["district"] != session["district"]: abort(403)
    return c

@app.route("/complaint/<int:cid>")
@need()
def detail(cid):
    c = get_complaint(cid)
    others = q("SELECT id,text FROM complaints WHERE district=? AND parent IS NULL AND id!=?", c["district"], cid)
    return render_template("detail.html", c=c, others=others, statuses=STATUSES, districts=DISTRICTS,
                           history=q("SELECT * FROM updates WHERE cid=? ORDER BY id", cid))

@app.route("/complaint/<int:cid>/update", methods=["POST"])
@need("admin", "coordinator")
def update(cid):
    c = get_complaint(cid); f = request.form; action = f["action"]
    if action == "status" and f["status"] in STATUSES:
        # linked duplicates follow the main complaint
        for r in q("SELECT id FROM complaints WHERE id=? OR parent=?", cid, cid):
            run("UPDATE complaints SET status=? WHERE id=?", f["status"], r["id"])
            run("INSERT INTO updates(cid,status,note) VALUES(?,?,?)", r["id"], f["status"], f.get("note", ""))
    elif action == "unlink":
        run("UPDATE complaints SET parent=NULL, score=0 WHERE id=?", cid)
        run("INSERT INTO updates(cid,status,note) VALUES(?,?,?)", cid, c["status"], "Admin removed an incorrect duplicate match")
    elif action == "link":
        p = q("SELECT id FROM complaints WHERE id=? AND district=? AND parent IS NULL AND id!=?", f["parent"], c["district"], cid)
        if p:
            run("UPDATE complaints SET parent=? WHERE id=? OR parent=?", p[0]["id"], cid, cid)
    elif action == "correct" and f["category"] in DEPTS and f["priority"] in ("Low", "Medium", "High"):
        district = f["district"] if session["role"] == "coordinator" and f["district"] in DISTRICTS else c["district"]
        if (district, f["category"]) != (c["district"], c["category"]):
            run("UPDATE complaints SET parent=NULL WHERE id=? OR parent=?", cid, cid)
        run("UPDATE complaints SET category=?, department=?, priority=?, district=? WHERE id=?",
            f["category"], DEPTS[f["category"]], f["priority"], district, cid)
        if district != c["district"]: return redirect(url_for("admin"))
    flash("Saved.")
    return redirect(url_for("detail", cid=cid))

@app.context_processor
def shared():
    return {"depts": DEPTS}

@app.route("/admin")
@need("admin", "coordinator")
def admin():
    district = session["district"] if session["role"] == "admin" else request.args.get("district", "")
    where, a = ("WHERE c.district=? ", [district]) if district else ("", [])
    rows = q(LIST + where + "ORDER BY c.status='Resolved', CASE c.priority WHEN 'High' THEN 0 WHEN 'Medium' THEN 1 ELSE 2 END, c.id DESC", *a)
    stats = {}
    for key, label in (("category", "By category"), ("status", "By status"), ("priority", "By priority"), ("district", "By district")):
        counts = {}
        for r in rows: counts[r[key]] = counts.get(r[key], 0) + 1
        stats[label] = counts
    issues = [r for r in rows if not r["parent"]]
    return render_template("admin.html", rows=rows, stats=stats, district=district, districts=DISTRICTS,
                           total=len(rows), issues=len(issues), affected=sum(r["affected"] for r in issues))

@app.route("/services", methods=["GET", "POST"])
@need()
def services():
    if request.method == "POST":
        if session["role"] != "coordinator": abort(403)
        f = request.form
        if f.get("delete"): run("DELETE FROM providers WHERE id=?", f["delete"])
        else: run("INSERT INTO providers(name,trade,district,phone) VALUES(?,?,?,?)", f["name"], f["trade"], f["district"], f["phone"])
        return redirect(url_for("services"))
    d, t = request.args.get("district", ""), request.args.get("trade", "")
    rows = q("SELECT * FROM providers WHERE (?='' OR district=?) AND (?='' OR trade=?) ORDER BY district,trade", d, d, t, t)
    return render_template("services.html", rows=rows, districts=DISTRICTS, d=d, t=t)

init_db()
if __name__ == "__main__":
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(port=5000)
