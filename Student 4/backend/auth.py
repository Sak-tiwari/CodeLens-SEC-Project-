"""Password login for the dashboard.

Two shared passwords exist, one for teachers (role "instructor") and one for students.
The repository stores only salted PBKDF2 hashes, never the passwords themselves.
To use different passwords set CODELENS_TEACHER_PASSWORD / CODELENS_STUDENT_PASSWORD
before starting the server.

On a public deployment (Vercel, or CODELENS_REQUIRE_PASSWORDS=1) the built-in passwords are
refused: the tests in this public repository contain them. Sign-in only works once both
environment variables above are set.

A successful login returns a random session token. The browser sends it as
"Authorization: Bearer <token>" and the server derives the role and user from it, so a
client can no longer claim to be a teacher by editing a header. Sessions are kept in the
database (only a SHA-256 of the token), so they work when several server instances run.
"""
import hashlib
import os
import secrets
import threading
import time

from werkzeug.security import check_password_hash, generate_password_hash

from backend import database as db

_DEFAULT_HASHES = {
    "instructor": "pbkdf2:sha256:600000$j6UbWS59x8fbo5B0$7d7b0675d4fa863bad016452dc3519100e7ec32300dbf998a647f6d0da9a6969",
    "student": "pbkdf2:sha256:600000$KBIph2tyYyP2PFEi$0e7d314d9f4a6761a447ecc8bba4d8a9d3558ab244c4df1e0002fab38a660928",
}
_ENV = {"instructor": "CODELENS_TEACHER_PASSWORD", "student": "CODELENS_STUDENT_PASSWORD"}

SESSION_SECONDS = 8 * 3600
MAX_FAILURES, FAILURE_WINDOW = 5, 60  # 5 wrong passwords per minute per address

_lock = threading.Lock()
_failures = {}   # address -> [timestamps]   (per server instance)
_hashes = {}


def public_deployment():
    return bool(os.environ.get("VERCEL")) or os.environ.get("CODELENS_REQUIRE_PASSWORDS") == "1"


def _hash_for(role):
    if role not in _hashes:
        env = os.environ.get(_ENV[role])
        if env:
            _hashes[role] = generate_password_hash(env)
        else:
            _hashes[role] = None if public_deployment() else _DEFAULT_HASHES[role]
    return _hashes[role]


def passwords_configured():
    return all(_hash_for(r) for r in _ENV)


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def too_many_failures(addr):
    now = time.time()
    with _lock:
        recent = [t for t in _failures.get(addr, []) if now - t < FAILURE_WINDOW]
        _failures[addr] = recent
        return len(recent) >= MAX_FAILURES


def check_password(role, password):
    if role not in _ENV or not isinstance(password, str):
        return False
    stored = _hash_for(role)
    return bool(stored) and check_password_hash(stored, password)


def record_failure(addr):
    with _lock:
        _failures.setdefault(addr, []).append(time.time())


def create_session(role, user_id, name):
    token = secrets.token_urlsafe(32)
    now = time.time()
    with db.connect() as c:
        c.execute("DELETE FROM sessions WHERE expires < ?", (now,))
        c.execute("INSERT INTO sessions(token_hash, role, user_id, name, expires) VALUES (?,?,?,?,?)",
                  (_digest(token), role, user_id, name, now + SESSION_SECONDS))
    return token


def session_from_header(header):
    if not header or not header.startswith("Bearer "):
        return None
    token = header[7:].strip()
    if not token:
        return None
    with db.connect() as c:
        s = c.execute("SELECT role, user_id, name, expires FROM sessions WHERE token_hash=?", (_digest(token),)).fetchone()
    if not s or s["expires"] < time.time():
        return None
    return {"role": s["role"], "user_id": s["user_id"], "name": s["name"], "token": token}


def end_session(token):
    with db.connect() as c:
        c.execute("DELETE FROM sessions WHERE token_hash=?", (_digest(token),))


def reset():
    """Forget every session and failed attempt (used by tests)."""
    with db.connect() as c:
        c.execute("DELETE FROM sessions")
    with _lock:
        _failures.clear()
        _hashes.clear()
