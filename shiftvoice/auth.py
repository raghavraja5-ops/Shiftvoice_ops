"""Passcode gate for Judge Mode, live Sarvam calls, and board mutations.

The passcode is read from SHIFTVOICE_PASSCODE and never logged. If that value is
unset, protected actions stay locked.
"""
import hashlib
import hmac
import os
import time

COOKIE = "shiftvoice_session"
HEADER = "X-ShiftVoice-Passcode"
SESSION_SECONDS = 12 * 60 * 60
_PASSCODE_SALT = b"shiftvoice-ops-passcode-v1"
_PASSCODE_ROUNDS = 120000


def passcode():
    return (os.environ.get("SHIFTVOICE_PASSCODE") or "").strip()


def configured():
    return bool(passcode())


def _digest(value):
    return hashlib.pbkdf2_hmac(
        "sha256",
        str(value or "").encode("utf-8"),
        _PASSCODE_SALT,
        _PASSCODE_ROUNDS,
    )


def passcode_matches(value):
    secret = passcode()
    if not secret or value is None:
        return False
    return hmac.compare_digest(_digest(secret), _digest(value))


def _sign(payload):
    secret = passcode()
    return hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def issue_session():
    expires = str(int(time.time()) + SESSION_SECONDS)
    return f"{expires}.{_sign(expires)}"


def session_valid(token):
    secret = passcode()
    if not secret or not token or "." not in token:
        return False
    expires, signature = token.split(".", 1)
    if not expires.isdigit() or int(expires) < int(time.time()):
        return False
    expected = _sign(expires)
    if len(signature) != len(expected):
        return False
    return hmac.compare_digest(signature, expected)


def cookie_kwargs(secure):
    return {
        "httponly": True,
        "samesite": "Lax",
        "secure": bool(secure),
        "max_age": SESSION_SECONDS,
        "path": "/",
    }
