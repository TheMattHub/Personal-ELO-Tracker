from __future__ import annotations

import base64
import io

from PIL import Image, ImageOps


def normalize_uploaded_avatar(file_storage) -> tuple[str, str] | tuple[None, None]:
    if file_storage is None or not getattr(file_storage, "filename", ""):
        return None, None
    image = Image.open(file_storage.stream)
    image = ImageOps.exif_transpose(image)
    if image.mode not in {"RGB", "L"}:
        image = image.convert("RGB")
    else:
        image = image.convert("RGB")
    image = ImageOps.fit(image, (160, 160), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=72, optimize=True)
    payload = base64.b64encode(buffer.getvalue()).decode("ascii")
    return payload, "image/jpeg"
