import os
import sqlite3
import secrets
import logging
from functools import wraps

from flask import (Flask, g, render_template, request, redirect,
                   url_for, session, flash, abort)
from werkzeug.security import generate_password_hash, check_password_hash

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("inventaris")

app = Flask(__name__)
# Secret dibaca dari environment variable, TIDAK ditulis di source code.
app.config["SECRET_KEY"] = os.environ["SECRET_KEY"]
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

DB_PATH = os.environ.get("DB_PATH", "data/inventaris.db")


# ---------- Database ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('ADMIN','USER')));
    CREATE TABLE IF NOT EXISTS barang(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kode TEXT UNIQUE NOT NULL,
        nama TEXT NOT NULL,
        kategori TEXT,
        stok INTEGER NOT NULL DEFAULT 0,
        harga INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS transaksi(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        barang_id INTEGER NOT NULL,
        jenis TEXT NOT NULL CHECK(jenis IN ('MASUK','KELUAR')),
        jumlah INTEGER NOT NULL,
        oleh TEXT NOT NULL,
        waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(barang_id) REFERENCES barang(id));
    CREATE TABLE IF NOT EXISTS audit_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        waktu TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        username TEXT, aksi TEXT);
    """)
    # Seed akun dari environment variable (password di-hash).
    seeds = [("admin", os.environ["ADMIN_PASSWORD"], "ADMIN"),
             ("user", os.environ["USER_PASSWORD"], "USER")]
    for u, p, r in seeds:
        db.execute("INSERT OR IGNORE INTO users(username,password_hash,role) "
                   "VALUES(?,?,?)", (u, generate_password_hash(p), r))
    db.commit()
    db.close()


def audit(aksi):
    user = session.get("username", "anonymous")
    db = get_db()
    db.execute("INSERT INTO audit_log(username,aksi) VALUES(?,?)", (user, aksi))
    db.commit()
    log.info("user=%s aksi=%s", user, aksi)


# ---------- Authentication & Authorization ----------
def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if "username" not in session:
            return redirect(url_for("login"))
        return f(*a, **kw)
    return wrapper


def role_required(role):
    def deco(f):
        @wraps(f)
        def wrapper(*a, **kw):
            if "username" not in session:
                return redirect(url_for("login"))
            if session.get("role") != role:
                audit(f"DENIED {request.method} {request.path}")
                abort(403)
            return f(*a, **kw)
        return wrapper
    return deco


# ---------- CSRF sederhana ----------
@app.context_processor
def inject_csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return {"csrf_token": session["csrf"]}


@app.before_request
def check_csrf():
    if request.method == "POST":
        if request.form.get("csrf_token") != session.get("csrf"):
            abort(400)


@app.errorhandler(403)
def forbidden(_):
    return render_template("403.html"), 403


# ---------- Routes ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        row = get_db().execute("SELECT * FROM users WHERE username=?",
                               (username,)).fetchone()
        if row and check_password_hash(row["password_hash"], password):
            session.clear()
            session["username"] = row["username"]
            session["role"] = row["role"]
            audit("LOGIN SUKSES")
            return redirect(url_for("dashboard"))
        log.warning("login gagal username=%s", username)
        get_db().execute("INSERT INTO audit_log(username,aksi) VALUES(?,?)",
                         (username or "-", "LOGIN GAGAL"))
        get_db().commit()
        flash("Username atau password salah.")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    audit("LOGOUT")
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def dashboard():
    db = get_db()
    stat = db.execute("SELECT COUNT(*) n, COALESCE(SUM(stok),0) s, "
                      "COALESCE(SUM(stok*harga),0) v FROM barang").fetchone()
    menipis = db.execute("SELECT * FROM barang WHERE stok<=5 ORDER BY stok").fetchall()
    return render_template("dashboard.html", stat=stat, menipis=menipis)


@app.route("/barang")
@login_required
def barang_list():
    rows = get_db().execute("SELECT * FROM barang ORDER BY nama").fetchall()
    return render_template("barang.html", rows=rows)


@app.route("/barang/tambah", methods=["GET", "POST"])
@role_required("ADMIN")
def barang_tambah():
    if request.method == "POST":
        f = request.form
        try:
            get_db().execute(
                "INSERT INTO barang(kode,nama,kategori,stok,harga) VALUES(?,?,?,?,?)",
                (f["kode"].strip(), f["nama"].strip(), f["kategori"].strip(),
                 int(f["stok"]), int(f["harga"])))
            get_db().commit()
            audit(f"TAMBAH barang {f['kode']}")
            return redirect(url_for("barang_list"))
        except (sqlite3.IntegrityError, ValueError):
            flash("Data tidak valid atau kode sudah ada.")
    return render_template("barang_form.html", b=None)


@app.route("/barang/<int:bid>/ubah", methods=["GET", "POST"])
@role_required("ADMIN")
def barang_ubah(bid):
    db = get_db()
    b = db.execute("SELECT * FROM barang WHERE id=?", (bid,)).fetchone()
    if b is None:
        abort(404)
    if request.method == "POST":
        f = request.form
        try:
            db.execute("UPDATE barang SET kode=?,nama=?,kategori=?,stok=?,harga=? "
                       "WHERE id=?", (f["kode"].strip(), f["nama"].strip(),
                                      f["kategori"].strip(), int(f["stok"]),
                                      int(f["harga"]), bid))
            db.commit()
            audit(f"UBAH barang id={bid}")
            return redirect(url_for("barang_list"))
        except (sqlite3.IntegrityError, ValueError):
            flash("Data tidak valid atau kode sudah ada.")
    return render_template("barang_form.html", b=b)


@app.route("/barang/<int:bid>/hapus", methods=["POST"])
@role_required("ADMIN")
def barang_hapus(bid):
    db = get_db()
    db.execute("DELETE FROM transaksi WHERE barang_id=?", (bid,))
    db.execute("DELETE FROM barang WHERE id=?", (bid,))
    db.commit()
    audit(f"HAPUS barang id={bid}")
    return redirect(url_for("barang_list"))


@app.route("/transaksi")
@login_required
def transaksi_list():
    rows = get_db().execute(
        "SELECT t.*, b.nama FROM transaksi t JOIN barang b ON b.id=t.barang_id "
        "ORDER BY t.id DESC").fetchall()
    return render_template("transaksi.html", rows=rows)


@app.route("/transaksi/tambah", methods=["GET", "POST"])
@role_required("ADMIN")
def transaksi_tambah():
    db = get_db()
    barang = db.execute("SELECT * FROM barang ORDER BY nama").fetchall()
    if request.method == "POST":
        try:
            bid = int(request.form["barang_id"])
            jumlah = int(request.form["jumlah"])
            jenis = request.form["jenis"]
            if jenis not in ("MASUK", "KELUAR") or jumlah <= 0:
                raise ValueError
            b = db.execute("SELECT * FROM barang WHERE id=?", (bid,)).fetchone()
            delta = jumlah if jenis == "MASUK" else -jumlah
            if b is None or b["stok"] + delta < 0:
                raise ValueError
            db.execute("UPDATE barang SET stok=stok+? WHERE id=?", (delta, bid))
            db.execute("INSERT INTO transaksi(barang_id,jenis,jumlah,oleh) "
                       "VALUES(?,?,?,?)", (bid, jenis, jumlah, session["username"]))
            db.commit()
            audit(f"TRANSAKSI {jenis} barang id={bid} jumlah={jumlah}")
            return redirect(url_for("transaksi_list"))
        except (ValueError, KeyError):
            flash("Transaksi tidak valid (cek jumlah/stok).")
    return render_template("transaksi_form.html", barang=barang)


@app.route("/admin")
@role_required("ADMIN")
def admin_panel():
    db = get_db()
    users = db.execute("SELECT id,username,role FROM users").fetchall()
    logs = db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 30").fetchall()
    return render_template("admin.html", users=users, logs=logs)


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
