"""Uploaded profile pictures.

The player crops the picture in the browser, which also shrinks it (``static/profile.js``), so the
server only checks the result. That keeps an image library out of the server.
"""

from __future__ import annotations

import base64
import hashlib

MAX_AVATAR_BYTES = 300 * 1024


def _image_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def read_uploaded_avatar(file_storage) -> tuple[str, str, str] | None:
    """Return ``(base64 data, content type, version)``, or None when no file was chosen."""
    if file_storage is None or not file_storage.filename:
        return None
    data = file_storage.stream.read(MAX_AVATAR_BYTES + 1)
    image_type = _image_type(data)
    if image_type is None:
        raise ValueError("Choose a JPEG, PNG or WebP picture.")
    if len(data) > MAX_AVATAR_BYTES:
        raise ValueError("That picture is too large. Try a smaller one.")
    return base64.b64encode(data).decode("ascii"), image_type, hashlib.sha256(data).hexdigest()[:12]
