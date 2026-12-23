"""Run the app on a throwaway database filled with the fictional demo club.

Everyone's password is "demo1234". Changes are lost when the server stops.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from elo_club import create_app  # noqa: E402
from elo_club.db import get_db, import_data_snapshot  # noqa: E402
from elo_club.services.achievements import backfill_achievements_once  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5000)
    port = parser.parse_args().port
    snapshot = json.loads((ROOT / "demo-data" / "sample-snapshot.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="elo-demo-") as folder:
        app = create_app(
            {
                "DATABASE": f"{folder}/demo.sqlite3",
                "MAIL_OUTBOX": f"{folder}/outbox.log",
                "SMTP_HOST": "",
                "AUTO_SNAPSHOT_FILES": False,
                "TEMPLATES_AUTO_RELOAD": True,
            }
        )
        with app.app_context():
            db = get_db()
            import_data_snapshot(db, snapshot)
            backfill_achievements_once(db)
            db.execute("UPDATE users SET password_hash = ?", (generate_password_hash("demo1234"),))
            db.execute("UPDATE users SET is_site_admin = 1 WHERE id = 1")
            db.commit()
            emails = [row["email"] for row in db.execute("SELECT email FROM users ORDER BY id").fetchall()]
        print(f"Sign in at http://127.0.0.1:{port}/login with password demo1234 as one of: {', '.join(emails)}")
        app.run(host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
