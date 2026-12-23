"""Prepare cloudflare/app and cloudflare/front for wrangler.

A Python Worker only ships ``.py`` files, so templates are packed into a module.
Static files go to the front Worker, which serves them without starting Python.
"""

from __future__ import annotations

import runpy
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "elo_club"
STATIC_ROOT = PACKAGE / "static"
# Loaded by path: importing the package would need Flask, which a build machine may not have.
file_version = runpy.run_path(str(PACKAGE / "assets.py"))["file_version"]

APP_TARGET = ROOT / "cloudflare" / "app" / "src" / "elo_club"
FRONT_TARGET = ROOT / "cloudflare" / "front" / "public"

HEADERS = """/static/*
  Cache-Control: public, max-age=31536000, immutable
  X-Content-Type-Options: nosniff
"""


def main() -> None:
    for target in (APP_TARGET, FRONT_TARGET):
        shutil.rmtree(target, ignore_errors=True)
    for source in PACKAGE.rglob("*.py"):
        if source.name == "_bundle.py":
            continue
        target = APP_TARGET / source.relative_to(PACKAGE)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    template_root = PACKAGE / "templates"
    templates = {
        path.relative_to(template_root).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(template_root.rglob("*.html"))
    }
    versions = {
        path.relative_to(STATIC_ROOT).as_posix(): file_version(path)
        for path in sorted(STATIC_ROOT.rglob("*"))
        if path.is_file()
    }
    (APP_TARGET / "_bundle.py").write_text(
        f"TEMPLATES = {templates!r}\n\nSTATIC_VERSIONS = {versions!r}\n", encoding="utf-8"
    )

    shutil.copytree(STATIC_ROOT, FRONT_TARGET / "static")
    (FRONT_TARGET / "_headers").write_text(HEADERS, encoding="utf-8")
    print(f"Packed {len(templates)} templates and {len(versions)} static files.")


if __name__ == "__main__":
    main()
