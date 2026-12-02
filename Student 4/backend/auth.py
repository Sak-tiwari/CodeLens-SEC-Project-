"""Password login for the dashboard.

Two shared passwords exist, one for teachers (role "instructor") and one for students.
The repository stores only salted PBKDF2 hashes, never the passwords themselves.
To use different passwords set CODELENS_TEACHER_PASSWORD / CODELENS_STUDENT_PASSWORD
before starting the server.

A successful login returns a random session token. The browser sends it as
"Authorization: Bearer <token>" and the server derives the role and user from it, so a
client can no longer claim to be a teacher by editing a header.
"""
import os
import secrets
import threading
import time

from werkzeug.security import check_password_hash, generate_password_hash

_DEFAULT_HASHES = {
    "instructor": "pbkdf2:sha256:600000$j6UbWS59x8fbo5B0$7d7b0675d4fa863bad016452dc3519100e7ec32300dbf998a647f6d0da9a6969",
    "student": "pbkdf2:sha256:600000$KBIph2tyYyP2PFEi$0e7d314d9f4a6761a447ecc8bba4d8a9d3558ab244c4df1e0002fab38a660928",
}
_ENV = {"instructor": "CODELENS_TEACHER_PASSWORD", "student": "CODELENS_STUDENT_PASSWORD"}

SESSION_SECONDS = 8 * 3600
MAX_FAILURES, FAILURE_WINDOW = 5, 60  # 5 wrong passwords per minute per address

_lock = threading.Lock()
_sessions = {}   # token -> {"role", "user_id", "name", "expires"}
_failures = {}   # address -> [timestamps]
_hashes = {}


def _hash_for(role):
    if role not in _hashes:
        env = os.environ.get(_ENV[role])
        _hashes[role] = generate_password_hash(env) if env else _DEFAULT_HASHES[role]
    return _hashes[role]


def too_many_failures(addr):
    now = time.time()
    with _lock:
        recent = [t for t in _failures.get(addr, []) if now - t < FAILURE_WINDOW]
        _failures[addr] = recent
        return len(recent) >= MAX_FAILURES


def check_password(role, password):
    if role not in _ENV or not isinstance(password, str):
        return False
    return check_password_hash(_hash_for(role), password)


def record_failure(addr):
    with _lock:
        _failures.setdefault(addr, []).append(time.time())


def create_session(role, user_id, name):
    token = secrets.token_urlsafe(32)
    with _lock:
        _sessions[token] = {"role": role, "user_id": user_id, "name": name, "expires": time.time() + SESSION_SECONDS}
    return token


def session_from_header(header):
    if not header or not header.startswith("Bearer "):
        return None
    token = header[7:].strip()
    with _lock:
        s = _sessions.get(token)
        if s and s["expires"] < time.time():
            _sessions.pop(token, None)
            s = None
    return dict(s, token=token) if s else None


def end_session(token):
    with _lock:
        _sessions.pop(token, None)


def reset():
    """Forget every session and failed attempt (used by tests)."""
    with _lock:
        _sessions.clear()
        _failures.clear()
