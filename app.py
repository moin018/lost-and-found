"""Lost and Found Community - server.

Uses only the Python standard library (WSGI + SQLite): nothing to install,
nothing to pay for. Run with:  python app.py
"""
import base64
import binascii
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs
from wsgiref.simple_server import WSGIServer, make_server

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "static")
DB_PATH = os.environ.get("LF_DB", os.path.join(BASE, "lostfound.db"))

CATEGORIES = ["Electronics", "Documents & Cards", "Keys", "Bags & Wallets",
              "Clothing", "Jewellery & Watches", "Books & Stationery", "Pets", "Other"]
SESSION_SECONDS = 7 * 24 * 3600
MAX_BODY = 5 * 1024 * 1024
MAX_PHOTO = 3 * 1024 * 1024
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{5,18}[0-9]$")
FAILED_LOGINS = {}  # email -> [timestamps]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
  phone TEXT NOT NULL DEFAULT '', password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  expires_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  type TEXT NOT NULL CHECK(type IN ('lost','found')),
  name TEXT NOT NULL, description TEXT NOT NULL, category TEXT NOT NULL,
  date TEXT NOT NULL, location TEXT NOT NULL, held_at TEXT NOT NULL DEFAULT '',
  contact_name TEXT NOT NULL, contact_email TEXT NOT NULL,
  contact_phone TEXT NOT NULL DEFAULT '',
  photo BLOB, photo_type TEXT,
  status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','resolved')),
  created_at TEXT NOT NULL, resolved_at TEXT);
"""
ITEM_COLUMNS = ("id, user_id, type, name, description, category, date, location, held_at, "
                "status, created_at, resolved_at, photo IS NOT NULL AS has_photo")


class ApiError(Exception):
    def __init__(self, status, message, fields=None):
        super().__init__(message)
        self.status, self.message, self.fields = status, message, fields or {}


def connect():
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def init_db():
    db = connect()
    db.executescript(SCHEMA)
    db.close()


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    return salt.hex() + "$" + digest.hex()


def check_password(password, stored):
    salt = bytes.fromhex(stored.split("$")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


def text(data, key):
    value = data.get(key, "")
    return value.strip() if isinstance(value, str) else ""


def length(errors, key, value, low, high, label):
    if not low <= len(value) <= high:
        errors[key] = f"{label} must be {low}-{high} characters."


def public_user(row):
    return {k: row[k] for k in ("id", "name", "email", "phone")}


# ---------- authentication (Epic 1) ----------

def start_session(db, user_id):
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires_at < ?", (int(time.time()),))
    db.execute("INSERT INTO sessions VALUES(?,?,?)",
               (hashlib.sha256(token.encode()).hexdigest(), user_id,
                int(time.time()) + SESSION_SECONDS))
    return token


def read_token(environ):
    try:
        cookie = SimpleCookie(environ.get("HTTP_COOKIE", ""))
    except CookieError:
        return None
    return cookie["lf_session"].value if "lf_session" in cookie else None


def current_user(db, environ):
    token = read_token(environ)
    if not token:
        return None
    return db.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ?",
        (hashlib.sha256(token.encode()).hexdigest(), int(time.time()))).fetchone()


def session_cookie(environ, token, max_age):
    secure = environ.get("wsgi.url_scheme") == "https" or \
        environ.get("HTTP_X_FORWARDED_PROTO") == "https"
    return (f"lf_session={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}"
            + ("; Secure" if secure else ""))


def register(db, data):
    name, email, phone = text(data, "name"), text(data, "email").lower(), text(data, "phone")
    password = data.get("password") if isinstance(data.get("password"), str) else ""
    errors = {}
    length(errors, "name", name, 2, 60, "Name")
    if len(email) > 120 or not EMAIL_RE.match(email):
        errors["email"] = "Enter a valid email address."
    if phone and not PHONE_RE.match(phone):
        errors["phone"] = "Enter a valid phone number, or leave it empty."
    if not (8 <= len(password) <= 128 and re.search("[A-Za-z]", password)
            and re.search("[0-9]", password)):
        errors["password"] = "Use at least 8 characters with a letter and a number."
    if data.get("confirm") != password:
        errors["confirm"] = "Passwords do not match."
    if errors:
        raise ApiError(400, "Please fix the highlighted fields.", errors)
    try:
        cur = db.execute(
            "INSERT INTO users(name,email,phone,password_hash,created_at) VALUES(?,?,?,?,?)",
            (name, email, phone, hash_password(password), now()))
    except sqlite3.IntegrityError:
        raise ApiError(409, "That email is already registered.",
                       {"email": "That email is already registered."})
    return db.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()


def login(db, data):
    email = text(data, "email").lower()
    password = data.get("password") if isinstance(data.get("password"), str) else ""
    if not email or not password:
        raise ApiError(400, "Enter your email and password.")
    recent = [t for t in FAILED_LOGINS.get(email, []) if t > time.time() - 300]
    if len(recent) >= 5:
        raise ApiError(429, "Too many failed attempts. Wait 5 minutes and try again.")
    user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not user or len(password) > 128 or not check_password(password, user["password_hash"]):
        FAILED_LOGINS[email] = recent + [time.time()]
        raise ApiError(401, "Incorrect email or password.")
    FAILED_LOGINS.pop(email, None)
    return user


# ---------- reports (Epics 2, 3, 4) ----------

def decode_photo(value):
    """Accept a base64 data URL and confirm the bytes really are that image type."""
    if not value:
        return None, None
    bad = ApiError(400, "Please fix the highlighted fields.",
                   {"photo": "Photo must be a JPG, PNG or WEBP image under 3 MB."})
    match = re.match(r"^data:(image/(?:jpeg|png|webp));base64,", value if isinstance(value, str) else "")
    if not match:
        raise bad
    try:
        raw = base64.b64decode(value[match.end():], validate=True)
    except (binascii.Error, ValueError):
        raise bad
    kind = match.group(1)
    genuine = {"image/jpeg": raw[:3] == b"\xff\xd8\xff",
               "image/png": raw[:8] == b"\x89PNG\r\n\x1a\n",
               "image/webp": raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"}[kind]
    if not genuine or len(raw) > MAX_PHOTO:
        raise bad
    return raw, kind


def create_item(db, user, data):
    f = {k: text(data, k) for k in ("type", "name", "description", "category", "date",
                                    "location", "held_at", "contact_name",
                                    "contact_email", "contact_phone")}
    errors = {}
    if f["type"] not in ("lost", "found"):
        errors["type"] = "Choose Lost or Found."
    length(errors, "name", f["name"], 2, 80, "Item name")
    length(errors, "description", f["description"], 10, 1000, "Description")
    length(errors, "location", f["location"], 2, 120, "Location")
    length(errors, "contact_name", f["contact_name"], 2, 60, "Contact name")
    length(errors, "held_at", f["held_at"], 0, 120, "This field")
    if f["category"] not in CATEGORIES:
        errors["category"] = "Choose a category."
    try:
        day = dt.date.fromisoformat(f["date"])
        # one day of slack: users east of the server can already be on "tomorrow"
        if not dt.date(2000, 1, 1) <= day <= dt.date.today() + dt.timedelta(days=1):
            errors["date"] = "Date cannot be in the future."
        f["date"] = day.isoformat()
    except ValueError:
        errors["date"] = "Enter a valid date."
    if not EMAIL_RE.match(f["contact_email"]):
        errors["contact_email"] = "Enter a valid email address."
    if f["contact_phone"] and not PHONE_RE.match(f["contact_phone"]):
        errors["contact_phone"] = "Enter a valid phone number, or leave it empty."
    if errors:
        raise ApiError(400, "Please fix the highlighted fields.", errors)
    if f["type"] == "lost":
        f["held_at"] = ""
    photo, photo_type = decode_photo(data.get("photo"))
    columns = list(f) + ["user_id", "photo", "photo_type", "created_at"]
    cur = db.execute(
        f"INSERT INTO items({','.join(columns)}) VALUES({','.join('?' * len(columns))})",
        list(f.values()) + [user["id"], photo, photo_type, now()])
    return cur.lastrowid


def item_dict(row, user):
    item = dict(row)
    item["has_photo"] = bool(item["has_photo"])
    item["mine"] = item.pop("user_id") == user["id"]
    return item


def list_items(db, user, query):
    get = lambda key: query.get(key, [""])[0].strip()
    where, args = [], []
    for column, allowed in (("type", ("lost", "found")), ("category", CATEGORIES),
                            ("status", ("open", "resolved"))):
        if get(column) in allowed:
            where.append(f"{column} = ?")
            args.append(get(column))
    for word in get("q")[:100].split():
        escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("(" + " OR ".join(
            f"{c} LIKE ? ESCAPE '\\'" for c in ("name", "description", "location", "category")) + ")")
        args += [f"%{escaped}%"] * 4
    if get("mine") == "1":
        where.append("user_id = ?")
        args.append(user["id"])
    sql = f"SELECT {ITEM_COLUMNS} FROM items"
    if where:
        sql += " WHERE " + " AND ".join(where)
    return [item_dict(r, user) for r in db.execute(sql + " ORDER BY id DESC LIMIT 200", args)]


def get_item(db, user, item_id):
    row = db.execute(f"SELECT {ITEM_COLUMNS}, contact_name, contact_email, contact_phone "
                     "FROM items WHERE id=?", (item_id,)).fetchone()
    if not row:
        raise ApiError(404, "This report does not exist.")
    return item_dict(row, user)


def resolve_item(db, user, item_id):
    item = get_item(db, user, item_id)
    if not item["mine"]:
        raise ApiError(403, "Only the person who created this report can resolve it.")
    db.execute("UPDATE items SET status='resolved', resolved_at=? WHERE id=? AND status='open'",
               (now(), item_id))
    return get_item(db, user, item_id)


# ---------- HTTP ----------

STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/penguin.js": ("penguin.js", "text/javascript; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon-192.png": ("icon-192.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
}
SECURITY_HEADERS = [
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "same-origin"),
    ("Content-Security-Policy",
     "default-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'"),
]


def reply(start_response, status, body, content_type="application/json", headers=()):
    if content_type == "application/json":
        body = json.dumps(body).encode()
    start_response(f"{status} {HTTPStatus(status).phrase}",
                   [("Content-Type", content_type), ("Content-Length", str(len(body))),
                    *SECURITY_HEADERS, *headers])
    return [body]


def read_json(environ):
    # Requiring JSON also blocks cross-site HTML form posts (CSRF).
    if not environ.get("CONTENT_TYPE", "").startswith("application/json"):
        raise ApiError(415, "Send JSON.")
    try:
        size = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        raise ApiError(400, "Bad request.")
    if not 0 <= size <= MAX_BODY:
        raise ApiError(413, "Upload is too large. Choose a smaller photo.")
    try:
        data = json.loads(environ["wsgi.input"].read(size) or b"{}")
    except (ValueError, UnicodeDecodeError):
        raise ApiError(400, "Bad request.")
    if not isinstance(data, dict):
        raise ApiError(400, "Bad request.")
    return data


def route(db, environ, start_response):
    method, path = environ["REQUEST_METHOD"], environ.get("PATH_INFO", "/")
    send = lambda status, body, **kw: reply(start_response, status, body, **kw)

    if method == "GET" and path in STATIC_FILES:
        name, kind = STATIC_FILES[path]
        with open(os.path.join(STATIC, name), "rb") as handle:
            return send(200, handle.read(), content_type=kind,
                        headers=[("Cache-Control", "no-cache")])

    if method == "GET" and path == "/api/categories":
        return send(200, CATEGORIES)

    if method == "POST" and path in ("/api/register", "/api/login"):
        data = read_json(environ)
        user = register(db, data) if path == "/api/register" else login(db, data)
        token = start_session(db, user["id"])
        return send(201 if path == "/api/register" else 200, public_user(user),
                    headers=[("Set-Cookie", session_cookie(environ, token, SESSION_SECONDS))])

    if method == "POST" and path == "/api/logout":
        token = read_token(environ)
        if token:
            db.execute("DELETE FROM sessions WHERE token_hash=?",
                       (hashlib.sha256(token.encode()).hexdigest(),))
        return send(200, {"ok": True},
                    headers=[("Set-Cookie", session_cookie(environ, "", 0))])

    if not path.startswith("/api/"):
        raise ApiError(404, "Not found.")
    user = current_user(db, environ)
    if not user:
        raise ApiError(401, "Please log in.")

    if method == "GET" and path == "/api/me":
        return send(200, public_user(user))
    if method == "GET" and path == "/api/stats":
        row = db.execute("SELECT COALESCE(SUM(status='open' AND type='lost'),0) AS lost, "
                         "COALESCE(SUM(status='open' AND type='found'),0) AS found, "
                         "COALESCE(SUM(status='resolved'),0) AS resolved FROM items").fetchone()
        return send(200, dict(row))
    if path == "/api/items":
        if method == "GET":
            return send(200, list_items(db, user, parse_qs(environ.get("QUERY_STRING", ""))))
        if method == "POST":
            item_id = create_item(db, user, read_json(environ))
            return send(201, get_item(db, user, item_id))

    match = re.fullmatch(r"/api/items/([0-9]{1,12})(/photo|/resolve)?", path)
    if match:
        item_id, action = int(match.group(1)), match.group(2)
        if method == "GET" and not action:
            return send(200, get_item(db, user, item_id))
        if method == "GET" and action == "/photo":
            row = db.execute("SELECT photo, photo_type FROM items WHERE id=?", (item_id,)).fetchone()
            if not row or row["photo"] is None:
                raise ApiError(404, "No photo.")
            return send(200, row["photo"], content_type=row["photo_type"],
                        headers=[("Cache-Control", "private, no-cache")])
        if method == "POST" and action == "/resolve":
            read_json(environ)
            return send(200, resolve_item(db, user, item_id))
    raise ApiError(404, "Not found.")


def application(environ, start_response):
    db = connect()
    try:
        with db:  # commits on success, rolls back on error
            return route(db, environ, start_response)
    except ApiError as error:
        return reply(start_response, error.status,
                     {"error": error.message, "fields": error.fields})
    finally:
        db.close()


init_db()


class ThreadedServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    host = os.environ.get("HOST", "127.0.0.1")  # HOST=0.0.0.0 to allow phones on your Wi-Fi
    print(f"Lost and Found running at http://localhost:{port}  (Ctrl+C to stop)")
    with make_server(host, port, application, server_class=ThreadedServer) as server:
        server.serve_forever()
