from __future__ import annotations

import socket

from flask import request, session, url_for


def pending_invite_target():
    pending = session.get("pending_invite")
    if not pending:
        return None
    return url_for("join_group", slug=pending["slug"], invite_code=pending["invite_code"])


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


def invite_urls_for_group(group_row):
    urls = []
    seen = set()
    direct_path = url_for("invite_link", slug=group_row["slug"], invite_code=group_row["invite_code"])
    manual_path = url_for("join_group", slug=group_row["slug"], invite_code=group_row["invite_code"])
    for item in get_host_access_urls():
        for label, path in [
            ("Direct invite", direct_path),
            ("Join page", manual_path),
        ]:
            full_url = f"{item['url']}{path}"
            if full_url in seen:
                continue
            seen.add(full_url)
            urls.append({"network_label": item["label"], "link_label": label, "url": full_url})
    if not urls:
        base_url = request.host_url.rstrip("/")
        urls = [
            {"network_label": "Current browser host", "link_label": "Direct invite", "url": f"{base_url}{direct_path}"},
            {"network_label": "Current browser host", "link_label": "Join page", "url": f"{base_url}{manual_path}"},
        ]
    return urls


def direct_invite_url_for_group(group_row) -> str:
    invite_urls = invite_urls_for_group(group_row)
    for item in invite_urls:
        if item["link_label"] == "Direct invite":
            return item["url"]
    return invite_urls[0]["url"]
