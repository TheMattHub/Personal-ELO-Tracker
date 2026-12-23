"""Request protection: same-origin checks, response headers, throttling, sessions, safe redirects."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from urllib.parse import urlsplit

from flask import current_app, g, request, session
from werkzeug.exceptions import Forbidden, TooManyRequests

from .db import get_db

ATTEMPT_WINDOW_SECONDS = 15 * 60
RESET_LINK_SECONDS = 48 * 60 * 60

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "img-src 'self' data: blob:",
        # Templates set colours and sizes with style attributes.
        "style-src 'self' 'unsafe-inline'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


def reject_cross_site_writes() -> None:
    """CSRF protection without a token in every form.

    Browsers label cross-site requests with ``Sec-Fetch-Site`` and ``Origin``. A
    request with neither header does not come from a browser, so it carries no
    victim's cookie.
    """
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    fetch_site = request.headers.get("Sec-Fetch-Site")
    if fetch_site is not None:
        if fetch_site not in {"same-origin", "none"}:
            raise Forbidden("Cross-site request refused.")
        return
    origin = request.headers.get("Origin")
    if origin is not None and urlsplit(origin).netloc != request.host:
        raise Forbidden("Cross-site request refused.")


def add_security_headers(response):
    response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.is_secure:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if response.mimetype == "text/html":
        response.headers.setdefault("Cache-Control", "no-store")
    return response


def safe_next_url(target: str, fallback: str) -> str:
    """Only follow paths on this site: ``//host`` and ``/\\host`` lead elsewhere."""
    if target.startswith("/") and target[1:2] not in {"/", "\\"} and not any(ord(char) < 32 for char in target):
        return target
    return fallback


def client_address() -> str:
    if current_app.config["HOSTED"]:
        return request.headers.get("CF-Connecting-IP") or request.remote_addr or "unknown"
    return request.remote_addr or "unknown"


def check_attempts(bucket: str, limit: int) -> None:
    since = int(time.time()) - ATTEMPT_WINDOW_SECONDS
    total = get_db().execute(
        "SELECT COUNT(*) AS total FROM failed_attempts WHERE bucket = ? AND created_at > ?",
        (bucket, since),
    ).fetchone()["total"]
    if total >= limit:
        raise TooManyRequests("Too many attempts. Wait 15 minutes and try again.")


def record_failed_attempt(*buckets: str) -> None:
    db = get_db()
    now = int(time.time())
    db.execute("DELETE FROM failed_attempts WHERE created_at <= ?", (now - ATTEMPT_WINDOW_SECONDS,))
    db.executemany("INSERT INTO failed_attempts (bucket, created_at) VALUES (?, ?)", [(bucket, now) for bucket in buckets])
    db.commit()


def clear_attempts(bucket: str) -> None:
    get_db().execute("DELETE FROM failed_attempts WHERE bucket = ?", (bucket,))


def _password_stamp(user) -> str:
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, user["password_hash"].encode(), hashlib.sha256).hexdigest()[:16]


def start_session(user) -> None:
    """Sign ``user`` in. The stamp ends every session when the password changes."""
    kept = {key: session[key] for key in ("pending_invite", "language") if key in session}
    session.clear()
    session.update(kept)
    session.permanent = True
    session["user_id"] = user["id"]
    session["stamp"] = _password_stamp(user)


def load_session_user():
    user_id = session.get("user_id")
    if user_id is None:
        return None
    user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None or not hmac.compare_digest(session.get("stamp", ""), _password_stamp(user)):
        session.clear()
        return None
    return user


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_reset_token(db, user_id: int) -> str:
    token = secrets.token_urlsafe(24)
    now = int(time.time())
    db.execute("DELETE FROM password_resets WHERE user_id = ? OR expires_at < ?", (user_id, now))
    db.execute(
        "INSERT INTO password_resets (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
        (_token_hash(token), user_id, now + RESET_LINK_SECONDS),
    )
    return token


def user_for_reset_token(db, token: str):
    return db.execute(
        """
        SELECT u.*
        FROM password_resets r
        JOIN users u ON u.id = r.user_id
        WHERE r.token_hash = ? AND r.expires_at > ?
        """,
        (_token_hash(token), int(time.time())),
    ).fetchone()


def delete_reset_tokens(db, user_id: int) -> None:
    db.execute("DELETE FROM password_resets WHERE user_id = ?", (user_id,))


def is_group_admin(group) -> bool:
    return group["membership_role"] in {"owner", "admin"}


def current_user_id() -> int | None:
    return g.user["id"] if g.user else None
