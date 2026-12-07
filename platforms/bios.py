"""
Where BIOS files go.

The user picks one BIOS folder. It is laid out like RetroArch's system folder
(mostly flat, with the subfolders some cores require), so RetroArch can point
straight at it. Standalone emulators are handled as follows:

  PCSX2   PS2 BIOS goes to <bios>/pcsx2/bios, which is where RetroArch's PS2
          core looks. Point PCSX2's BIOS folder there, or set a separate
          PCSX2 BIOS folder in the app and files are copied there as well.
  Dolphin The GameCube IPL must be at <Dolphin user folder>/GC/<region>/IPL.bin,
          which can't be moved, so it is copied there when the Dolphin user
          folder is known. RetroArch's Dolphin core gets its own copy under
          <bios>/dolphin-emu/Sys/GC/.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

# Subfolder inside the BIOS folder, keyed by RomM slug. Platforms not listed
# go in the BIOS folder itself.
BIOS_SUBFOLDERS = {
    "dc": "dc",                       # Flycast
    "ps2": "pcsx2/bios",              # LRPS2 / PCSX2
    "pc-9800-series": "np2kai",       # Neko Project II Kai
    "sharp-x68000": "keropi",         # PX68k
    "neo-geo-cd": "neocd",            # NeoCD
}

GAMECUBE_SLUG = "ngc"
DOLPHIN_CORE_SYS = "dolphin-emu/Sys"

# GameCube files that are not IPLs and go directly in GC/
_GC_SHARED_FILES = {"dsp_coef.bin", "dsp_rom.bin", "font_western.bin", "font_japanese.bin"}


@dataclass(frozen=True)
class BiosDestination:
    path: Path
    label: str  # shown to the user, e.g. "BIOS folder"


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
              dolphin_user_dir: str = "", pcsx2_bios_dir: str = "") -> BiosPlan:
    """Work out every place a firmware file should be written."""
    plan = BiosPlan()
    if not bios_folder:
        plan.warnings.append("No BIOS folder is set. Choose one in Settings.")
        return plan
    root = Path(bios_folder)

    if platform_slug == GAMECUBE_SLUG:
        rel = _gamecube_relative(file_name)
        if rel is None:
            plan.destinations.append(BiosDestination(root / file_name, "BIOS folder"))
            plan.warnings.append(
                f"Couldn't tell the region of {file_name}. It was saved to the BIOS folder; "
                "copy it to Dolphin's GC/<USA|EUR|JAP>/IPL.bin yourself."
            )
            return plan
        plan.destinations.append(
            BiosDestination(root / DOLPHIN_CORE_SYS / rel, "RetroArch Dolphin core")
        )
        if dolphin_user_dir:
            plan.destinations.append(BiosDestination(Path(dolphin_user_dir) / rel, "Dolphin"))
        else:
            plan.warnings.append(
                "Dolphin's user folder isn't set, so the GameCube BIOS was only "
                "saved for RetroArch. Set it in Settings to use standalone Dolphin."
            )
        return plan

    subfolder = BIOS_SUBFOLDERS.get(platform_slug, "")
    main = (root / subfolder / file_name) if subfolder else (root / file_name)
    plan.destinations.append(BiosDestination(main, "BIOS folder"))

    if platform_slug == "ps2" and pcsx2_bios_dir:
        extra = Path(pcsx2_bios_dir) / file_name
        if extra.parent.resolve() != main.parent.resolve():
            plan.destinations.append(BiosDestination(extra, "PCSX2"))

    return plan
