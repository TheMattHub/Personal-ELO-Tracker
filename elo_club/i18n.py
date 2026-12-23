"""Interface translations.

Text is only translated where the code or a template asks for it with ``t("...")``
or ``tr("...")``, so names, bios and notes typed by people are never altered. The
English text is the key; the other languages live in ``elo_club/locales``.
"""

from __future__ import annotations

from .locales import CATALOGUES

SUPPORTED_LANGUAGES = {
    "en": "English",
    "it": "Italiano",
    "fr": "Français",
    "es": "Español",
}


def translate_text(lang: str, key: str, **kwargs) -> str:
    text = CATALOGUES.get(lang, {}).get(key, key)
    return text.format(**kwargs) if kwargs else text
