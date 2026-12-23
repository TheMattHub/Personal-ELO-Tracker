from __future__ import annotations

import os
import secrets
from pathlib import Path

from flask import Flask

from .db import get_db, init_app as init_db_app, init_db
from .hooks import register_hooks
from .presentation import ui_icon
from .routes import register_routes
from .services.achievements import backfill_achievements_once


def load_local_env() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)



def create_app(test_config: dict | None = None) -> Flask:
    load_local_env()
    app = Flask(__name__, instance_relative_config=True)
    secret_key = os.environ.get("SECRET_KEY")
    if not secret_key:
        # No shared, publicly-known default: a static fallback here would let anyone who
        # reads this open-source repo forge session cookies for any install that forgot to
        # set SECRET_KEY. A random per-process key keeps `python app.py` working out of the
        # box; set SECRET_KEY in .env for sessions that survive a restart.
        secret_key = secrets.token_hex(32)
        if not (test_config or {}).get("TESTING"):
            app.logger.warning(
                "SECRET_KEY is not set in the environment; using a temporary random key for this run. "
                "Set SECRET_KEY in .env so logins survive a restart."
            )
    app.config.from_mapping(
        SECRET_KEY=secret_key,
        DATABASE=os.environ.get("DATABASE_PATH", os.path.join(app.instance_path, "elo-club.sqlite3")),
        AUTO_SNAPSHOT_TO_REPO=os.environ.get("AUTO_SNAPSHOT_TO_REPO", "0") == "1",
        AUTO_GIT_COMMIT=os.environ.get("AUTO_GIT_COMMIT", "0") == "1",
        SNAPSHOT_DIR=os.environ.get("SNAPSHOT_DIR", os.path.join(os.path.dirname(app.root_path), "data", "snapshots")),
        DEFAULT_LANGUAGE=os.environ.get("DEFAULT_LANGUAGE", "en"),
        SMTP_HOST=os.environ.get("SMTP_HOST", "").strip(),
        SMTP_PORT=int(os.environ.get("SMTP_PORT", "587")),
        SMTP_USERNAME=os.environ.get("SMTP_USERNAME", "").strip(),
        SMTP_PASSWORD=os.environ.get("SMTP_PASSWORD", "").strip(),
        SMTP_USE_TLS=os.environ.get("SMTP_USE_TLS", "1") == "1",
        MAIL_SENDER=os.environ.get("MAIL_SENDER", "").strip(),
        MAIL_OUTBOX=os.environ.get("MAIL_OUTBOX", os.path.join(app.instance_path, "mail-outbox.log")),
    )

    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    init_db_app(app)
    app.jinja_env.globals["ui_icon"] = ui_icon
    register_hooks(app)
    register_routes(app)

    with app.app_context():
        init_db()
        backfill_achievements_once(get_db())

    return app
