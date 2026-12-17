"""Passwort-Hashing (scrypt, Fallback PBKDF2) - nur Standardbibliothek."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os

_SCRYPT = (2 ** 14, 8, 1)
_PBKDF2_ITER = 600_000


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def password_problem(cfg, pw: str):
    """Prüft ein neues Passwort gegen die Richtlinie. Liefert None oder (Textschlüssel, Parameter)."""
    if len(pw) < cfg.min_password:
        return "reg.pw.short", {"n": cfg.min_password}
    if cfg.pw_require_upper and not (any(c.isupper() for c in pw) and any(c.islower() for c in pw)):
        return "pw.need.upper", {}
    if cfg.pw_require_digit and not any(c.isdigit() for c in pw):
        return "pw.need.digit", {}
    if cfg.pw_require_symbol and not any(not c.isalnum() and not c.isspace() for c in pw):
        return "pw.need.symbol", {}
    return None


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    if hasattr(hashlib, "scrypt"):
        n, r, p = _SCRYPT
        dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p,
                            dklen=32, maxmem=64 * 1024 * 1024)
        return "scrypt$%d$%d$%d$%s$%s" % (n, r, p, _b64(salt), _b64(dk))
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITER, 32)
    return "pbkdf2$%d$%s$%s" % (_PBKDF2_ITER, _b64(salt), _b64(dk))


def verify_password(password: str, stored: str) -> bool:
    try:
        parts = stored.split("$")
        if parts[0] == "scrypt":
            n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
            salt, want = base64.b64decode(parts[4]), base64.b64decode(parts[5])
            dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p,
                                dklen=len(want), maxmem=64 * 1024 * 1024)
        elif parts[0] == "pbkdf2":
            it = int(parts[1])
            salt, want = base64.b64decode(parts[2]), base64.b64decode(parts[3])
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, it, len(want))
        else:
            return False
        return hmac.compare_digest(dk, want)
    except (ValueError, IndexError, TypeError):
        return False


# Wird bei unbekannten Handles geprüft, damit die Antwortzeit nichts verrät.
DUMMY_HASH = hash_password("dummy-password-for-timing")
