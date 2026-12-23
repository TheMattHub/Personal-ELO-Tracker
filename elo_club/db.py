from __future__ import annotations

import base64
import json
import re
import secrets
import zlib
from datetime import datetime, timezone
from pathlib import Path

from flask import current_app, g

from .definitions import AVATAR_COLORS, RENAMED_TITLES
from .schema import ADDED_COLUMNS, DEMO_INDEX_SQL, INDEX_SQL, SCHEMA_SQL, TRACKED_TABLES
from .storage import DBConnection

SNAPSHOT_VERSION = 1
DAILY_BACKUPS_KEPT = 7
IMPORT_BACKUPS_KEPT = 3


class SnapshotError(ValueError):
    """The uploaded snapshot cannot be imported. The message is safe to show."""


def get_db() -> DBConnection:
    if "db" not in g:
        g.db = current_app.config["STORAGE"].connect()
        g.db.after_commit = _after_commit
    return g.db


def close_db(_: object | None = None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def table_columns(db: DBConnection, table_name: str) -> set[str]:
    return {row["name"] for row in db.execute(f"PRAGMA table_info({table_name})").fetchall()}


def init_db() -> None:
    db = get_db()
    db.after_commit = None
    db.executescript(SCHEMA_SQL)
    columns: dict[str, set[str]] = {}
    for table_name, column, definition in ADDED_COLUMNS:
        if table_name not in columns:
            columns[table_name] = table_columns(db, table_name)
        if column not in columns[table_name]:
            db.execute(f"ALTER TABLE {table_name} ADD COLUMN {column} {definition}")
    db.executescript(INDEX_SQL)
    if current_app.config["DEMO"]:
        db.executescript(DEMO_INDEX_SQL)
    ensure_site_admin(db)
    upgrade_old_data(db)
    db.commit()
    db.after_commit = _after_commit


def ensure_site_admin(db: DBConnection) -> None:
    """Databases from before site admins existed: promote whoever created the first group."""
    if db.execute("SELECT 1 FROM users WHERE is_site_admin = 1 LIMIT 1").fetchone():
        return
    candidate = db.execute(
        """
        SELECT u.id
        FROM users u
        LEFT JOIN groups_workspace g ON g.created_by = u.id
        WHERE u.is_placeholder = 0 AND u.is_guest = 0
        ORDER BY g.id IS NULL, g.id, u.id
        LIMIT 1
        """
    ).fetchone()
    if candidate:
        db.execute("UPDATE users SET is_site_admin = 1 WHERE id = ?", (candidate["id"],))


def upgrade_old_data(db: DBConnection) -> None:
    """Bring data from older versions up to date, at start and after an import. Safe to repeat."""
    rename_old_titles(db)
    retire_former_employees(db)
    spread_default_colors(db)


def retire_former_employees(db: DBConnection) -> None:
    """Being retired used to mark the whole account. Now it belongs to one club."""
    if not db.execute("SELECT 1 FROM users WHERE is_former_employee = 1 LIMIT 1").fetchone():
        return
    db.execute("UPDATE memberships SET is_retired = 1 WHERE user_id IN (SELECT id FROM users WHERE is_former_employee = 1)")
    db.execute(
        """
        UPDATE users
        SET is_former_employee = 0,
            selected_title = CASE WHEN selected_title = 'Former Employee' THEN NULL ELSE selected_title END,
            tagline = CASE WHEN tagline = 'Former Employee' THEN NULL ELSE tagline END,
            avatar_icon = CASE WHEN avatar_icon = 'former-employee-tombstone' THEN 'initials' ELSE avatar_icon END
        WHERE is_former_employee = 1
        """
    )


def spread_default_colors(db: DBConnection) -> None:
    """Accounts used to start with the same colour, so whole clubs looked alike. Runs once."""
    if db.execute("SELECT 1 FROM app_meta WHERE key = 'default_colors_spread'").fetchone():
        return
    for row in db.execute("SELECT id FROM users WHERE avatar_color = ?", (AVATAR_COLORS[0],)).fetchall():
        db.execute("UPDATE users SET avatar_color = ? WHERE id = ?", (starting_color(row["id"]), row["id"]))
    db.execute("INSERT INTO app_meta (key, value) VALUES ('default_colors_spread', '1')")


def create_user(db: DBConnection, name: str, email: str, password_hash: str) -> int:
    user_id = db.insert_and_get_id(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)", (name, email, password_hash)
    )
    db.execute("UPDATE users SET avatar_color = ? WHERE id = ?", (starting_color(user_id), user_id))
    return user_id


def starting_color(user_id: int) -> str:
    """A step of 3 keeps people who joined one after another apart."""
    return AVATAR_COLORS[user_id * 3 % len(AVATAR_COLORS)]


def rename_old_titles(db: DBConnection) -> None:
    worn = db.execute("SELECT DISTINCT selected_title FROM users WHERE selected_title IS NOT NULL").fetchall()
    for title in {row["selected_title"] for row in worn} & RENAMED_TITLES.keys():
        db.execute("UPDATE users SET selected_title = ? WHERE selected_title = ?", (RENAMED_TITLES[title], title))


def stored_secret(db: DBConnection, key: str) -> str:
    """A random value created on first use and kept in the database, outside exports."""
    db.execute(
        "INSERT OR IGNORE INTO instance_secrets (key, value) VALUES (?, ?)",
        (key, secrets.token_hex(32)),
    )
    db.commit()
    return db.execute("SELECT value FROM instance_secrets WHERE key = ?", (key,)).fetchone()["value"]


# --- Snapshots and backups -------------------------------------------------


def export_data_snapshot(db: DBConnection) -> dict:
    tables = {}
    for table_name in TRACKED_TABLES:
        order_by = " ORDER BY id" if "id" in table_columns(db, table_name) else ""
        tables[table_name] = [dict(row) for row in db.execute(f"SELECT * FROM {table_name}{order_by}").fetchall()]
    return {
        "version": SNAPSHOT_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "tables": tables,
    }


def _validated_tables(db: DBConnection, snapshot) -> dict[str, list[dict]]:
    tables = snapshot.get("tables") if isinstance(snapshot, dict) else None
    if not isinstance(tables, dict) or not tables.get("users"):
        raise SnapshotError("This file is not a Lunchbreak ELO export.")
    if snapshot.get("version", 1) != SNAPSHOT_VERSION:
        raise SnapshotError("This export comes from a newer version of the app.")
    validated = {}
    for table_name in TRACKED_TABLES:
        rows = tables.get(table_name, [])
        known_columns = table_columns(db, table_name)
        if not isinstance(rows, list):
            raise SnapshotError("This file is not a Lunchbreak ELO export.")
        for row in rows:
            # Column names end up in SQL, so only names from our own schema may pass.
            if not isinstance(row, dict) or not row or not set(row) <= known_columns:
                raise SnapshotError("This export contains fields the app does not know.")
            if any(isinstance(value, (list, dict)) for value in row.values()):
                raise SnapshotError("This export contains fields the app does not know.")
        validated[table_name] = rows
    return validated


def import_data_snapshot(db: DBConnection, snapshot: dict, *, keep_admin_id: int | None = None) -> int | None:
    """Replace all data with ``snapshot`` and return the importing admin's new user id.

    The admin who runs the import keeps their account and their admin rights, even
    if the snapshot does not contain them.
    """
    tables = _validated_tables(db, snapshot)
    admin = None
    if keep_admin_id is not None:
        admin = db.execute("SELECT * FROM users WHERE id = ?", (keep_admin_id,)).fetchone()
    if db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        create_backup(db, "import")
    db.defer_foreign_keys()
    for table_name in reversed(TRACKED_TABLES):
        db.execute(f"DELETE FROM {table_name}")
    for table_name in TRACKED_TABLES:
        for row in tables[table_name]:
            columns = list(row)
            db.execute(
                f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
                tuple(row[column] for column in columns),
            )
    admin_id = _restore_admin(db, admin) if admin else None
    ensure_site_admin(db)
    upgrade_old_data(db)
    db.commit()
    return admin_id


def _restore_admin(db: DBConnection, admin) -> int:
    existing = db.execute("SELECT id FROM users WHERE email = ?", (admin["email"],)).fetchone()
    if existing:
        db.execute(
            "UPDATE users SET is_site_admin = 1, is_placeholder = 0, password_hash = ? WHERE id = ?",
            (admin["password_hash"], existing["id"]),
        )
        return existing["id"]
    admin_id = create_user(db, admin["name"], admin["email"], admin["password_hash"])
    db.execute("UPDATE users SET is_site_admin = 1 WHERE id = ?", (admin_id,))
    return admin_id


def create_backup(db: DBConnection, reason: str) -> None:
    now = datetime.now(timezone.utc)
    payload = json.dumps(export_data_snapshot(db), separators=(",", ":")).encode()
    db.execute(
        "INSERT INTO backups (reason, day, created_at, payload) VALUES (?, ?, ?, ?)",
        (
            reason,
            now.strftime("%Y-%m-%d"),
            now.strftime("%Y-%m-%d %H:%M:%S"),
            base64.b64encode(zlib.compress(payload)).decode("ascii"),
        ),
    )
    keep = DAILY_BACKUPS_KEPT if reason == "daily" else IMPORT_BACKUPS_KEPT
    db.execute(
        """
        DELETE FROM backups
        WHERE reason = ? AND id NOT IN (SELECT id FROM backups WHERE reason = ? ORDER BY id DESC LIMIT ?)
        """,
        (reason, reason, keep),
    )


def list_backups(db: DBConnection):
    return db.execute("SELECT id, reason, created_at FROM backups ORDER BY id DESC").fetchall()


def read_backup(db: DBConnection, backup_id: int) -> dict | None:
    row = db.execute("SELECT payload FROM backups WHERE id = ?", (backup_id,)).fetchone()
    if row is None:
        return None
    return json.loads(zlib.decompress(base64.b64decode(row["payload"])))


def _after_commit(db: DBConnection) -> None:
    """Keep one backup per day of use, plus optional JSON files next to the app."""
    if current_app.config["DEMO"]:
        # A backup would keep what the demo promised to delete.
        return
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not db.execute("SELECT 1 FROM backups WHERE reason = 'daily' AND day = ?", (today,)).fetchone():
        create_backup(db, "daily")
        db._commit()
    if current_app.config["AUTO_SNAPSHOT_FILES"]:
        _write_snapshot_files(db)


def _write_snapshot_files(db: DBConnection) -> None:
    snapshot_dir = Path(current_app.config["SNAPSHOT_DIR"])
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    snapshot = export_data_snapshot(db)
    payload = json.dumps(snapshot, indent=2, sort_keys=True)
    stamp = re.sub(r"\D", "", snapshot["created_at"][:19])
    (snapshot_dir / "latest.json").write_text(payload, encoding="utf-8")
    (snapshot_dir / f"snapshot-{stamp[:8]}-{stamp[8:]}.json").write_text(payload, encoding="utf-8")


def init_app(app) -> None:
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command() -> None:
        init_db()
        print("Database initialized.")
