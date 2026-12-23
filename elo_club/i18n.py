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

# Short month names, January first
MONTHS = {
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
    "it": "gen feb mar apr mag giu lug ago set ott nov dic".split(),
    "fr": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split(),
    "es": "ene feb mar abr may jun jul ago sept oct nov dic".split(),
}


def translate_text(lang: str, key: str, **kwargs) -> str:
    text = CATALOGUES.get(lang, {}).get(key, key)
    return text.format(**kwargs) if kwargs else text
