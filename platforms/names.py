"""
Short platform names for the library list and the platform heading.

RomM's platform names come from IGDB and some are long ("Super Nintendo
Entertainment System"). Names up to the length of "Turbografx-16/PC Engine CD"
are shown as they are; longer ones get the name people actually use.
"""

from typing import Optional

# Names longer than this are shortened
MAX_LENGTH = len("Turbografx-16/PC Engine CD")

# RomM slug -> short name
SHORT_NAMES_BY_SLUG = {
    "nes": "NES",
    "snes": "SNES",
    "sms": "Sega Master System",
    "fds": "Famicom Disk System",
    "3do": "3DO",
    "epoch-super-cassette-vision": "Super Cassette Vision",
    "supervision": "Watara Supervision",
    "vmu": "VMU",
    "leapster-explorer-slash-leadpad-explorer": "Leapster Explorer",
    "tomy-tutor": "Tomy Tutor",
}

# Lowercased full name -> short name, for servers whose slugs differ
SHORT_NAMES_BY_NAME = {
    "nintendo entertainment system": "NES",
    "super nintendo entertainment system": "SNES",
    "sega master system/mark iii": "Sega Master System",
    "family computer disk system": "Famicom Disk System",
    "3do interactive multiplayer": "3DO",
    "epoch super cassette vision": "Super Cassette Vision",
    "watara/quickshot supervision": "Watara Supervision",
    "visual memory unit / visual memory system": "VMU",
    "leapster explorer/leadpad explorer": "Leapster Explorer",
    "tomy tutor / pyuta / grandstand tutor": "Tomy Tutor",
}


def short_platform_name(name: str, slug: Optional[str] = None) -> str:
    """The name to show for a platform: the full name if it's short enough, else a shorter one"""
    name = (name or "").strip()
    if len(name) <= MAX_LENGTH:
        return name
    if slug and slug in SHORT_NAMES_BY_SLUG:
        return SHORT_NAMES_BY_SLUG[slug]
    if name.casefold() in SHORT_NAMES_BY_NAME:
        return SHORT_NAMES_BY_NAME[name.casefold()]
    # Unknown long name: drop a "(…)" note, then keep the first of "A/B" names.
    short = name
    if "(" in short and short.rstrip().endswith(")"):
        short = short[:short.index("(")].strip() or short
    if len(short) > MAX_LENGTH and "/" in short:
        short = short.split("/")[0].strip() or short
    return short
