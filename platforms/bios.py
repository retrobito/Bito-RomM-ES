"""
Where BIOS files go.

The user picks one BIOS folder. It is laid out like RetroArch's system folder
(mostly flat, with the subfolders some cores require), so RetroArch can point
straight at it. Standalone emulators are handled as follows:

  PCSX2   PS2 BIOS goes in the BIOS folder itself; point PCSX2's and ARMSX2's
  ARMSX2  BIOS folder at it. If either must use a different folder, set it
          in the app and the files are copied there as well.
  Dolphin The GameCube IPL must be at <Dolphin user folder>/GC/<region>/IPL.bin,
          which can't be moved, so it is copied there when the Dolphin user
          folder is known. RetroArch's Dolphin core gets its own copy under
          <bios>/dolphin-emu/Sys/GC/.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from i18n import tr

# Subfolder inside the BIOS folder, keyed by RomM slug. Platforms not listed
# go in the BIOS folder itself.
BIOS_SUBFOLDERS = {
    "dc": "dc",                       # Flycast
    "pc-9800-series": "np2kai",       # Neko Project II Kai
    "sharp-x68000": "keropi",         # PX68k
    "neo-geo-cd": "neocd",            # NeoCD
    "arcade": "fbneo",                # FinalBurn Neo (neogeo.zip, pgm.zip, ...)
}

GAMECUBE_SLUG = "ngc"
DOLPHIN_CORE_SYS = "dolphin-emu/Sys"

# GameCube files that are not IPLs and go directly in GC/
_GC_SHARED_FILES = {"dsp_coef.bin", "dsp_rom.bin", "font_western.bin", "font_japanese.bin"}


@dataclass(frozen=True)
class BiosDestination:
    path: Path
    label: str  # shown to the user, e.g. "BIOS folder"
    # The folder the user chose that this path is inside. It must already
    # exist before anything is written (it may be on an unplugged drive).
    root: Path


@dataclass
class BiosPlan:
    destinations: List[BiosDestination] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def gamecube_region(file_name: str) -> Optional[str]:
    """Guess the Dolphin region folder (USA, EUR, JAP) from a GameCube IPL file name."""
    name = file_name.lower()
    tokens = set(re.split(r"[^a-z0-9]+", name))
    if tokens & {"jap", "jpn", "japan", "j"} or "ntsc-j" in name or "ntscj" in name:
        return "JAP"
    if tokens & {"eur", "europe", "pal", "e"}:
        return "EUR"
    if tokens & {"usa", "us", "u", "ntsc", "ntscu"} or "ntsc-u" in name:
        return "USA"
    return None


def _gamecube_relative(file_name: str) -> Optional[Path]:
    """Path under a Dolphin 'GC' folder, or None if the IPL region is unknown."""
    if file_name.lower() in _GC_SHARED_FILES:
        return Path("GC") / file_name
    region = gamecube_region(file_name)
    if region is None:
        return None
    return Path("GC") / region / "IPL.bin"


def plan_bios(file_name: str, platform_slug: str, bios_folder: str,
              dolphin_user_dir: str = "", pcsx2_bios_dir: str = "",
              armsx2_bios_dir: str = "") -> BiosPlan:
    """Work out every place a firmware file should be written."""
    plan = BiosPlan()
    if not bios_folder:
        plan.warnings.append(tr("No BIOS folder is set. Choose one in Settings."))
        return plan
    root = Path(bios_folder)

    if platform_slug == GAMECUBE_SLUG:
        rel = _gamecube_relative(file_name)
        if rel is None:
            plan.destinations.append(BiosDestination(root / file_name, tr("BIOS folder"), root))
            plan.warnings.append(tr(
                "Couldn't tell the region of {file}. It was saved to the BIOS folder; "
                "copy it to Dolphin's GC/<USA|EUR|JAP>/IPL.bin yourself.", file=file_name))
            return plan
        plan.destinations.append(
            BiosDestination(root / DOLPHIN_CORE_SYS / rel, tr("RetroArch Dolphin core"), root)
        )
        if dolphin_user_dir:
            plan.destinations.append(BiosDestination(Path(dolphin_user_dir) / rel, "Dolphin",
                                                     Path(dolphin_user_dir)))
        else:
            plan.warnings.append(tr(
                "Dolphin's user folder isn't set, so the GameCube BIOS was only "
                "saved for RetroArch. Set it in Settings to use standalone Dolphin."))
        return plan

    subfolder = BIOS_SUBFOLDERS.get(platform_slug, "")
    main = (root / subfolder / file_name) if subfolder else (root / file_name)
    plan.destinations.append(BiosDestination(main, tr("BIOS folder"), root))

    if platform_slug == "ps2":
        # Standalone PS2 emulators each read their own BIOS folder
        used = {main.parent.resolve()}
        for folder, label in ((pcsx2_bios_dir, "PCSX2"), (armsx2_bios_dir, "ARMSX2")):
            if not folder:
                continue
            extra = Path(folder) / file_name
            if extra.parent.resolve() not in used:
                used.add(extra.parent.resolve())
                plan.destinations.append(BiosDestination(extra, label, Path(folder)))

    return plan
