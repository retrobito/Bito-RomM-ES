"""
The app's languages: English and (Mexican) Spanish.

Text is written in English in the code and looked up in a translation table
when it's shown:

    tr("Couldn't load the games: {error}", error=error)
    ntr("{n} game", "{n} games", count)

Text defined before the language is known (e.g. in module-level tables) is
marked with N_() and passed through tr() where it's shown.

The language is chosen once, at startup (see main.py); changing it in
Settings takes effect after a restart. Until set_language() is called the
app is in English, which is what the tests use.
"""

from typing import Dict, Iterable

from i18n import es

# Setting value -> name shown in Settings. Each language is named in itself,
# so it can be found whatever language the app is in.
AUTO = "auto"
LANGUAGE_NAMES = {"en": "English", "es": "Español"}
SETTINGS = (AUTO, *LANGUAGE_NAMES)

_TABLES: Dict[str, Dict[str, str]] = {"es": es.TEXT}
_current = "en"


def N_(text: str) -> str:
    """Mark text for translation without translating it yet"""
    return text


def resolve(setting: str, preferred: Iterable[str]) -> str:
    """
    The language to use: the setting itself, or for "auto" the first of the
    system's preferred languages (e.g. "es-MX", "en-AU") the app has, else English.
    """
    if setting in LANGUAGE_NAMES:
        return setting
    for tag in preferred:
        code = tag.replace("_", "-").split("-")[0].lower()
        if code in LANGUAGE_NAMES:
            return code
    return "en"


def set_language(code: str) -> None:
    global _current
    _current = code if code in LANGUAGE_NAMES else "en"


def language() -> str:
    """The language the app is shown in: "en" or "es" """
    return _current


def tr(text: str, **values) -> str:
    """text in the current language, with {name} placeholders filled from values"""
    table = _TABLES.get(_current)
    if table is not None:
        text = table.get(text, text)
    return text.format(**values) if values else text


def ntr(singular: str, plural: str, n: int, **values) -> str:
    """tr() for text with a count: singular when n is 1, else plural. {n} is the count."""
    return tr(singular if n == 1 else plural, n=n, **values)


def lower_first(text: str) -> str:
    """
    text with a capitalised first word in lower case, for use mid-sentence:
    "Covers" -> "covers", "Carpeta de BIOS" -> "carpeta de BIOS". Words
    in capitals ("ROMs folder", "BIOS", "3D boxes") are left alone.
    """
    if len(text) > 1 and text[0].isupper() and text[1].islower():
        return text[0].lower() + text[1:]
    return text


def system_languages() -> list:
    """The system's preferred languages, most preferred first (e.g. ["es-MX", "en"])"""
    from PyQt6.QtCore import QLocale
    return list(QLocale.system().uiLanguages())
