from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from flask import Flask
from jinja2 import DictLoader
from werkzeug.middleware.proxy_fix import ProxyFix

from .db import get_db, init_db, stored_secret
from .db import init_app as init_db_app
from .hooks import register_hooks
from .presentation import ui_icon
from .routes import register_routes
from .services.achievements import backfill_achievements_once
from .storage import SqliteStorage

try:
    from ._bundle import TEMPLATES
except ImportError:
    TEMPLATES = None

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_local_env() -> None:
    env_path = PROJECT_ROOT / ".env"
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



def env_flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default) == "1"


def default_config(instance_path: str) -> dict:
    return {
        "SECRET_KEY": os.environ.get("SECRET_KEY") or None,
        "DATABASE": os.environ.get("DATABASE_PATH", os.path.join(instance_path, "elo-club.sqlite3")),
        # The address people use, such as https://elo.example.com. Invite links start with it.
        "PUBLIC_URL": os.environ.get("PUBLIC_URL", "").rstrip("/"),
        # True on Cloudflare: no files, no mail server, and visitors from the open internet.
        "HOSTED": False,
        # Whether people can register without an invite link.
        "OPEN_REGISTRATION": env_flag("OPEN_REGISTRATION", "1"),
        # A public demo: visitors get a sample club without signing up, and it is deleted after
        # 30 days. Never turn this on for a real club.
        "DEMO": env_flag("DEMO"),
        # When set, the first account (the site admin) can only be created with this code.
        "SETUP_CODE": os.environ.get("SETUP_CODE", ""),
        "MAX_CONTENT_LENGTH": 2 * 1024 * 1024,
        "SEND_FILE_MAX_AGE_DEFAULT": 31536000,
        "PERMANENT_SESSION_LIFETIME": timedelta(days=90),
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_HTTPONLY": True,
        "AUTO_SNAPSHOT_FILES": env_flag("AUTO_SNAPSHOT_FILES"),
        "SNAPSHOT_DIR": os.environ.get("SNAPSHOT_DIR", str(PROJECT_ROOT / "data" / "snapshots")),
        "DEFAULT_LANGUAGE": os.environ.get("DEFAULT_LANGUAGE", "en"),
        "SMTP_HOST": os.environ.get("SMTP_HOST", "").strip(),
        "SMTP_PORT": int(os.environ.get("SMTP_PORT", "587")),
        "SMTP_USERNAME": os.environ.get("SMTP_USERNAME", "").strip(),
        "SMTP_PASSWORD": os.environ.get("SMTP_PASSWORD", "").strip(),
        "SMTP_USE_TLS": env_flag("SMTP_USE_TLS", "1"),
        "MAIL_SENDER": os.environ.get("MAIL_SENDER", "").strip(),
        "MAIL_OUTBOX": os.environ.get("MAIL_OUTBOX", os.path.join(instance_path, "mail-outbox.log")),
    }


def create_app(config: dict | None = None) -> Flask:
    """Build the app. ``config`` overrides the environment; pass ``STORAGE`` to change where data lives."""
    load_local_env()
    app = Flask(__name__)
    app.config.update(default_config(app.instance_path))
    app.config.update(config or {})
    if app.config["DEMO"]:
        app.config["OPEN_REGISTRATION"] = False
    if "STORAGE" not in app.config:
        app.config["STORAGE"] = SqliteStorage(app.config["DATABASE"])
    if TEMPLATES is not None:
        app.jinja_loader = DictLoader(TEMPLATES)
    if app.config["PUBLIC_URL"].startswith("https://"):
        app.config["SESSION_COOKIE_SECURE"] = True
    if env_flag("TRUST_PROXY"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    app.jinja_env.globals["ui_icon"] = ui_icon
    init_db_app(app)
    register_hooks(app)
    register_routes(app)

    with app.app_context():
        init_db()
        if not app.config["SECRET_KEY"]:
            app.config["SECRET_KEY"] = stored_secret(get_db(), "session_key")
        backfill_achievements_once(get_db())

    return app
