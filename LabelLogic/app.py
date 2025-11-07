from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3, time
from werkzeug.security import generate_password_hash, check_password_hash
import os
from urllib.parse import urlencode
import json

import config

def get_db():
    conn = sqlite3.connect(config.SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()

    # Users
    cur.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        role TEXT NOT NULL,
        pin_hash TEXT NOT NULL,
        active INTEGER DEFAULT 1
    );""")

    # Items
    cur.execute("""CREATE TABLE IF NOT EXISTS items (
        sku TEXT PRIMARY KEY,
        name TEXT,
        description TEXT
    );""")

    # Locations
    cur.execute("""CREATE TABLE IF NOT EXISTS locations (
        location_id TEXT PRIMARY KEY,
        aisle TEXT,
        level TEXT
    );""")

    # Inventory
    cur.execute("""CREATE TABLE IF NOT EXISTS inventory (
        sku TEXT NOT NULL,
        location_id TEXT NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 0,
        UNIQUE(sku, location_id)
    );""")

    # Scan logs
    cur.execute("""CREATE TABLE IF NOT EXISTS scanlogs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts INTEGER NOT NULL,
        sku TEXT NOT NULL,
        from_location TEXT,
        to_location TEXT,
        qty INTEGER NOT NULL,
        action TEXT NOT NULL,
        user_id INTEGER NOT NULL,
        details TEXT
    );""")

    conn.commit()
    conn.close()

def seed_data():
    conn = get_db()
    cur = conn.cursor()

    # Only seed if empty
    ucount = cur.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
    if ucount == 0:
        users = [
            ("Marcus","admin","1234"),
            ("Alex","admin","2233"),
            ("David","admin","3344"),
            ("Jasmine","qc","4455"),
            ("Cordell","worker","1111"),
            ("Isreal","worker","2222"),
            ("Lupe","worker","3333"),
            ("Dylon","worker","4444"),
            ("Jesus","worker","5555"),
            ("Jakyle","worker","6666"),
            ("Qaun","worker","7777"),
        ]
        for name, role, pin in users:
            cur.execute("INSERT INTO users (name, role, pin_hash) VALUES (?,?,?)",
                        (name, role, generate_password_hash(pin)))

    icount = cur.execute("SELECT COUNT(*) c FROM items").fetchone()["c"]
    if icount == 0:
        items = [
            ("SP400-XL","Solar Panel 400W","Monocrystalline 400W panel"),
            ("INV-5K","Inverter 5kW","Hybrid inverter 5kW"),
            ("MC4-10PK","MC4 Connectors (10pk)","Standard connectors"),
            ("RACKKIT-A","Racking Kit A","Rails + clamps kit"),
        ]
        cur.executemany("INSERT INTO items (sku, name, description) VALUES (?,?,?)", items)

    lcount = cur.execute("SELECT COUNT(*) c FROM locations").fetchone()["c"]
    if lcount == 0:
        locs = [
            ("A1","A","1"),
            ("A2","A","2"),
            ("B3","B","3"),
            ("B4","B","4"),
        ]
        cur.executemany("INSERT INTO locations (location_id, aisle, level) VALUES (?,?,?)", locs)

    invcount = cur.execute("SELECT COUNT(*) c FROM inventory").fetchone()["c"]
    if invcount == 0:
        invs = [
            ("SP400-XL","B3",24),
            ("INV-5K","A1",8),
            ("MC4-10PK","A2",55),
            ("RACKKIT-A","B4",15),
        ]
        for sku, loc, qty in invs:
            cur.execute("INSERT OR IGNORE INTO inventory (sku, location_id, quantity) VALUES (?,?,?)",
                        (sku, loc, qty))

    conn.commit()
    conn.close()

app = Flask(__name__)
app.config['SECRET_KEY'] = getattr(config, "SECRET_KEY", "change-me-in-production")

_did_setup = False
def ensure_setup():
    global _did_setup
    if _did_setup:
        return
    if not os.path.exists("data"):
        os.makedirs("data", exist_ok=True)
    init_db()
    seed_data()
    _did_setup = True

@app.before_request
def _run_setup_once():
    ensure_setup()

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id=? AND active=1", (uid,)).fetchone()
    conn.close()
    return user

def require_login(next_url=None):
    if not current_user():
        if not next_url:
            next_url = request.path + ("?" + request.query_string.decode() if request.query_string else "")
        return redirect(url_for("login", next=next_url))
    return None

@app.context_processor
def inject_user():
    return {"current_user": current_user()}

@app.after_request
def add_no_cache_headers(resp):
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    return resp

@app.route("/")
def home():
    return render_template("home.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        pin = request.form.get("pin","").strip()
        name = request.form.get("name","").strip()
        conn = get_db()
        row = conn.execute("SELECT * FROM users WHERE name=? AND active=1", (name,)).fetchone()
        conn.close()
        if row and check_password_hash(row["pin_hash"], pin):
            session["user_id"] = row["id"]
            flash(f"Welcome, {row['name']}!", "success")
            nxt = request.args.get("next") or url_for("home")
            return redirect(nxt)
        else:
            flash("Invalid name or PIN", "danger")
    return render_template("login.html", next=request.args.get("next",""))

@app.route("/logout", methods=["POST","GET"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))

@app.route("/action/<mode>")
def action_mode(mode):
    if mode not in ("receive","pick","move"):
        return redirect(url_for("home"))
    redir = require_login(next_url=request.url)
    if redir: return redir
    return render_template("action.html", mode=mode, base_url=config.BASE_URL)

@app.route("/scan")
def scan():
    redir = require_login(next_url=request.url)
    if redir: return redir

    sku = request.args.get("sku","").strip()
    loc = request.args.get("loc","").strip()
    qty = int(request.args.get("qty","0") or 0)
    from_loc = request.args.get("from","").strip()

    conn = get_db()
    item = conn.execute("SELECT * FROM items WHERE sku=?", (sku,)).fetchone()
    inv = conn.execute("SELECT quantity FROM inventory WHERE sku=? AND location_id=?", (sku, loc)).fetchone()
    cur_qty = inv["quantity"] if inv else 0
    conn.close()

    if not item:
        flash("Unknown SKU scanned.", "warning")
        return redirect(url_for("home"))

    return render_template("confirm.html",
        sku=sku, loc=loc, qty=qty, from_loc=from_loc, item=item, cur_qty=cur_qty
    )

@app.route("/confirm", methods=["POST"])
def confirm():
    redir = require_login(next_url=request.url)
    if redir: return redir

    user = current_user()
    action = request.form.get("action")
    sku = request.form.get("sku")
    loc = request.form.get("loc")
    qty = int(request.form.get("qty","0") or 0)
    from_loc = request.form.get("from_loc","").strip()

    if action not in ("receive","pick","move"):
        flash("Unknown action", "danger")
        return redirect(url_for("home"))

    conn = get_db()
    cur = conn.cursor()

    it = cur.execute("SELECT 1 FROM items WHERE sku=?", (sku,)).fetchone()
    lc = cur.execute("SELECT 1 FROM locations WHERE location_id=?", (loc,)).fetchone()
    if not it or not lc:
        conn.close()
        flash("Invalid SKU or Location.", "danger")
        return redirect(url_for("home"))

    if action == "receive":
        cur.execute("INSERT OR IGNORE INTO inventory (sku, location_id, quantity) VALUES (?,?,0)", (sku, loc))
        cur.execute("UPDATE inventory SET quantity = quantity + ? WHERE sku=? AND location_id=?", (qty, sku, loc))
        to_loc = loc
        from_loc_val = None

    elif action == "pick":
        cur.execute("INSERT OR IGNORE INTO inventory (sku, location_id, quantity) VALUES (?,?,0)", (sku, loc))
        current = cur.execute("SELECT quantity FROM inventory WHERE sku=? AND location_id=?", (sku, loc)).fetchone()
        have = current["quantity"] if current else 0
        if qty > have:
            conn.close()
            flash(f"Not enough stock at {loc}. Have {have}, tried to pick {qty}.", "warning")
            return redirect(url_for("home"))
        cur.execute("UPDATE inventory SET quantity = quantity - ? WHERE sku=? AND location_id=?", (qty, sku, loc))
        to_loc = loc
        from_loc_val = None

    elif action == "move":
        from_loc_val = from_loc or loc
        to_loc = loc
        if not from_loc_val:
            conn.close()
            flash("Move requires a from location.", "warning")
            return redirect(url_for("home"))
        cur.execute("INSERT OR IGNORE INTO inventory (sku, location_id, quantity) VALUES (?,?,0)", (sku, from_loc_val))
        current = cur.execute("SELECT quantity FROM inventory WHERE sku=? AND location_id=?", (sku, from_loc_val)).fetchone()
        have = current["quantity"] if current else 0
        if qty > have:
            conn.close()
            flash(f"Not enough stock at {from_loc_val}. Have {have}, tried to move {qty}.", "warning")
            return redirect(url_for("home"))
        cur.execute("UPDATE inventory SET quantity = quantity - ? WHERE sku=? AND location_id=?", (qty, sku, from_loc_val))
        cur.execute("INSERT OR IGNORE INTO inventory (sku, location_id, quantity) VALUES (?,?,0)", (sku, to_loc))
        cur.execute("UPDATE inventory SET quantity = quantity + ? WHERE sku=? AND location_id=?", (qty, sku, to_loc))

    cur.execute("""INSERT INTO scanlogs (ts, sku, from_location, to_location, qty, action, user_id, details)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (int(time.time()), sku, from_loc_val, to_loc, qty, action, user["id"], json.dumps(dict())))

    conn.commit()
    conn.close()
    flash("Action recorded.", "success")
    return redirect(url_for("home"))

@app.route("/inventory")
def inventory():
    conn = get_db()
    rows = conn.execute("""
        SELECT inv.sku, it.name, inv.location_id, inv.quantity
        FROM inventory inv
        JOIN items it ON it.sku = inv.sku
        ORDER BY it.name, inv.location_id
    """).fetchall()
    conn.close()
    return render_template("inventory.html", rows=rows)

@app.route("/dashboard")
def dashboard():
    redir = require_login(next_url=request.url)
    if redir: return redir
    user = current_user()
    if user["role"] not in ("admin","qc"):
        flash("Admins/QC only.", "warning")
        return redirect(url_for("home"))

    conn = get_db()
    scans = conn.execute("""
        SELECT s.*, u.name as user_name
        FROM scanlogs s JOIN users u ON s.user_id=u.id
        ORDER BY s.id DESC LIMIT 20
    """).fetchall()

    kpi = conn.execute("""
        SELECT COUNT(DISTINCT inv.sku) as sku_count,
               COALESCE(SUM(inv.quantity),0) as total_qty
        FROM inventory inv
    """).fetchone()

    low = conn.execute("""
        SELECT it.name, inv.sku, inv.location_id, inv.quantity
        FROM inventory inv
        JOIN items it ON it.sku = inv.sku
        WHERE inv.quantity <= 5
        ORDER BY inv.quantity ASC, it.name
        LIMIT 25
    """).fetchall()

    inv_rows = conn.execute("""
        SELECT it.name, inv.sku, inv.location_id, inv.quantity
        FROM inventory inv
        JOIN items it ON it.sku = inv.sku
        ORDER BY it.name, inv.location_id
    """).fetchall()
    conn.close()

    return render_template("dashboard.html",
                           scans=scans, kpi=kpi, low=low, inv_rows=inv_rows)

@app.route("/labels")
def labels():
    sku = request.args.get("sku","SP400-XL")
    loc = request.args.get("loc","B3")
    qty = request.args.get("qty","1")
    base = config.BASE_URL
    url = f"{base}/scan?" + urlencode({"sku": sku, "loc": loc, "qty": qty})
    return render_template("labels.html", url=url, sku=sku, loc=loc, qty=qty, base=base)

if __name__ == "__main__":
    ensure_setup()
    try:
        port = int(config.BASE_URL.split(":")[-1])
    except Exception:
        port = 5000
    app.run(host="0.0.0.0", port=port, debug=True)
