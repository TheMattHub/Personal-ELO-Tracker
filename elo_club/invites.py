"""Invite links and the address people should use to reach the app."""

from __future__ import annotations

import socket

import segno
from flask import current_app, request, session, url_for
from werkzeug.exceptions import TooManyRequests

from .presentation import tr
from .security import check_attempts, client_address, record_failed_attempt

LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "0.0.0.0"}


def get_host_access_urls():
    seen = set()
    candidates = []
    port = request.environ.get("SERVER_PORT") or "5000"

    def add_candidate(ip_address: str, label: str) -> None:
        if not ip_address:
            return
        ip_address = ip_address.strip()
        if not ip_address or ip_address.startswith("127.") or ip_address == "0.0.0.0":
            return
        if ip_address in seen:
            return
        seen.add(ip_address)
        candidates.append(
            {
                "label": label,
                "ip_address": ip_address,
                "url": f"http://{ip_address}:{port}",
            }
        )

    try:
        probe_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe_socket.connect(("8.8.8.8", 80))
        add_candidate(probe_socket.getsockname()[0], "Primary outbound address")
        probe_socket.close()
    except OSError:
        pass

    try:
        for result in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM):
            add_candidate(result[4][0], "Detected host address")
    except OSError:
        pass

    return candidates


def lan_access_urls() -> list[dict]:
    """LAN addresses, for an app that runs on someone's own computer without a public URL."""
    if current_app.config["HOSTED"] or current_app.config["PUBLIC_URL"]:
        return []
    return get_host_access_urls()


def share_base_url() -> str:
    if current_app.config["PUBLIC_URL"]:
        return current_app.config["PUBLIC_URL"]
    host = request.host.rsplit(":", 1)[0] if not request.host.endswith("]") else request.host
    if host in LOCAL_HOSTS:
        # "localhost" only works on the host itself, so prefer an address others can open.
        lan = lan_access_urls()
        if lan:
            return lan[0]["url"]
    return request.host_url.rstrip("/")


def invite_url(group) -> str:
    return share_base_url() + url_for("invite_link", slug=group["slug"], invite_code=group["invite_code"])


def invite_details(group) -> dict:
    url = invite_url(group)
    return {"url": url, "qr": segno.make(url, error="m").svg_data_uri(scale=5, border=2)}


def find_invited_group(db, slug: str, invite_code: str):
    """The group behind an invite, or None. Wrong codes count towards a limit."""
    bucket = f"invite:{client_address()}"
    check_attempts(bucket, limit=30)
    group = db.execute(
        "SELECT * FROM groups_workspace WHERE slug = ? AND invite_code = ?",
        (slug, invite_code),
    ).fetchone()
    if group is None:
        record_failed_attempt(bucket)
    return group


def pending_invite_group(db):
    pending = session.get("pending_invite")
    if not pending:
        return None
    try:
        return find_invited_group(db, pending["slug"], pending["invite_code"])
    except TooManyRequests:
        return None


def join_error(db, group, user) -> str | None:
    if user["is_guest"] and not group["demo_expires_at"]:
        return tr("Demo guests can only join demo clubs.")
    if group["company_domain"] and not user["email"].endswith(f"@{group['company_domain']}"):
        return tr("Only @{domain} accounts can join this club.", domain=group["company_domain"])
    if db.execute(
        "SELECT 1 FROM memberships WHERE group_id = ? AND user_id = ? AND is_active = 1",
        (group["id"], user["id"]),
    ).fetchone():
        return tr("You are already in this club.")
    return None


def add_member(db, group_id: int, user_id: int) -> None:
    """Add someone, or bring back a member who left. Their old role is not restored."""
    db.execute(
        """
        INSERT INTO memberships (group_id, user_id, role) VALUES (?, ?, 'member')
        ON CONFLICT (group_id, user_id) DO UPDATE SET is_active = 1, is_retired = 0, role = 'member'
        WHERE is_active = 0
        """,
        (group_id, user_id),
    )
