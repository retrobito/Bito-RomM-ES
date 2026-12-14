"""
SD cards and external drives: saving them, downloading to them without
touching the computer's own folders, and cleaning macOS's files off them.

Cards are faked with temporary folders; is_mounted is patched so a folder
counts as a connected card.
"""

import os
import unittest
import zipfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from config.cards import (
    CardTarget, clean_relative, find_volume, new_card, relative_to_card,
)
from config.settings import LOCAL, AppSettings
from utils import diskarb, volumes
from utils.downloader import Downloader
from utils.files import extract_zip, is_macos_junk
from utils.volumes import APPLEDOUBLE_MAGIC, Volume, clean_volume, remove_appledouble
from tests.test_downloads import JPEG, FakeClient, TempDirTest, zip_bytes

APPLEDOUBLE = APPLEDOUBLE_MAGIC + b"\x00\x02" + b"\x00" * 26


def appledouble_for(path: Path) -> Path:
    """Make the ._ file macOS would make for path"""
    companion = path.parent / ("._" + path.name)
    companion.write_bytes(APPLEDOUBLE)
    return companion


class MacLikeClient(FakeClient):
    """Writes ._ files next to what it saves, like macOS does on FAT/exFAT cards"""

    def download_rom(self, rom, destination, progress_callback=None, cancel=None,
                     stage_callback=None):
        result = super().download_rom(rom, destination, progress_callback, cancel, stage_callback)
        appledouble_for(destination)
        appledouble_for(destination.parent)
        return result

    def download_firmware(self, firmware, destination, progress_callback=None, cancel=None):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"bios")
        appledouble_for(destination)
        return destination

    def get_rom(self, rom_id):
        return {}


class CardSettingsTests(TempDirTest):
    def setUp(self):
        super().setUp()
        self.settings = AppSettings(config_dir=self.tmp / "cfg", cache_dir=self.tmp / "data" / "cache")
        self.settings.roms_folder = "/Mac/roms"
        self.settings.bios_folder = "/Mac/bios"

    def card(self, card_id="card-1", **extra):
        card = {"id": card_id, "name": "Handheld", "volume_uuid": "U1", "volume_name": "SD",
                "roms_folder": "roms", "bios_folder": "bios"}
        card.update(extra)
        return card

    def test_cards_are_saved_and_remembered(self):
        self.settings.save_card(self.card())
        again = AppSettings(config_dir=self.tmp / "cfg", cache_dir=self.tmp / "data" / "cache")
        self.assertEqual([c["name"] for c in again.cards], ["Handheld"])
        self.settings.save_card(self.card(name="Renamed"))
        self.assertEqual([c["name"] for c in self.settings.cards], ["Renamed"])

    def test_cards_dont_change_the_local_folders(self):
        self.settings.save_card(self.card(roms_folder="games"))
        self.settings.destination = "card-1"
        self.assertEqual(self.settings.roms_folder, "/Mac/roms")
        self.assertEqual(self.settings.bios_folder, "/Mac/bios")
        self.assertEqual(self.settings.platform_folders, {})

    def test_destination(self):
        self.assertEqual(self.settings.destination, LOCAL)
        self.settings.destination = "card-unknown"
        self.assertEqual(self.settings.destination, LOCAL)
        self.settings.save_card(self.card())
        self.settings.destination = "card-1"
        self.assertEqual(self.settings.destination, "card-1")

    def test_forgetting_the_current_card_goes_back_to_local(self):
        self.settings.save_card(self.card())
        self.settings.destination = "card-1"
        records = self.settings.card_data_dir("card-1")
        records.mkdir(parents=True)
        (records / "downloads.json").write_text("{}")
        self.settings.forget_card("card-1")
        self.assertEqual(self.settings.cards, [])
        self.assertEqual(self.settings.destination, LOCAL)
        self.assertFalse(records.exists())


class CardHelperTests(TempDirTest):
    def test_clean_relative(self):
        self.assertEqual(clean_relative(" roms/ "), "roms")
        self.assertEqual(clean_relative("/ES-DE/gamelists"), "ES-DE/gamelists")
        self.assertEqual(clean_relative("./roms/./gb"), "roms/gb")
        self.assertEqual(clean_relative("../outside"), "")
        self.assertEqual(clean_relative(""), "")

    def test_relative_to_card(self):
        (self.tmp / "card" / "roms").mkdir(parents=True)
        self.assertEqual(relative_to_card(str(self.tmp / "card" / "roms"), self.tmp / "card"), "roms")
        self.assertEqual(relative_to_card(str(self.tmp / "card"), self.tmp / "card"), "")
        self.assertIsNone(relative_to_card(str(self.tmp), self.tmp / "card"))

    def test_new_card_uses_existing_folders(self):
        mount = self.tmp / "SD"
        (mount / "ROMs").mkdir(parents=True)
        (mount / "BIOS").mkdir()
        (mount / "ES-DE" / "gamelists").mkdir(parents=True)
        card = new_card("card-1", Volume(mount=mount, name="SD", uuid="U1"))
        self.assertEqual((card["roms_folder"], card["bios_folder"]), ("ROMs", "BIOS"))
        self.assertEqual(card["gamelists_folder"], "ES-DE/gamelists")
        self.assertEqual(card["media_folder"], "")
        empty = new_card("card-2", Volume(mount=self.tmp / "Empty", name="E"))
        self.assertEqual((empty["roms_folder"], empty["bios_folder"]), ("roms", "bios"))

    def test_find_volume(self):
        a = Volume(mount=Path("/Volumes/A"), name="A", uuid="U1")
        b = Volume(mount=Path("/Volumes/B"), name="Same", uuid="")
        renamed = {"volume_uuid": "U1", "volume_name": "Old name"}
        self.assertIs(find_volume(renamed, [b, a]), a)
        other = {"volume_uuid": "U9", "volume_name": "A"}
        self.assertIsNone(find_volume(other, [a]))
        by_name = {"volume_uuid": "", "volume_name": "Same"}
        self.assertIs(find_volume(by_name, [a, b]), b)


class CardDownloadTests(TempDirTest):
    """Downloads to a card go to the card, and nothing goes to the computer's folders"""

    def setUp(self):
        super().setUp()
        patcher = mock.patch("config.cards.is_mounted", lambda path: Path(path).is_dir())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.settings = AppSettings(config_dir=self.tmp / "cfg", cache_dir=self.tmp / "data" / "cache")
        self.mac_roms = self.tmp / "mac_roms"
        self.mac_roms.mkdir()
        self.settings.roms_folder = str(self.mac_roms)
        self.mount = self.tmp / "SD"
        self.mount.mkdir()

    def target(self, **extra) -> CardTarget:
        card = {"id": "card-1", "name": "Handheld", "roms_folder": "roms",
                "bios_folder": "bios", "media_folder": "", "gamelists_folder": "",
                "platform_folders": {"snes": "SFC"}}
        card.update(extra)
        return CardTarget(card, self.mount, self.settings.card_data_dir("card-1"))

    def test_rom_goes_to_the_card_without_macos_files(self):
        rom = {"id": 1, "fs_name": "Game.sfc", "platform_slug": "snes"}
        card = Downloader(MacLikeClient(b"rom"), self.target())
        result = card.download_rom(rom)
        self.assertTrue(result.success, result.error)
        # The card's own folder name for SNES, inside its ROMs folder
        self.assertEqual(result.path, self.mount / "roms" / "SFC" / "Game.sfc")
        self.assertEqual(self.files_under(self.mount),
                         ["roms", "roms/SFC", "roms/SFC/Game.sfc"])
        self.assertTrue(card.is_rom_downloaded(rom))
        # The computer's folders and records are untouched
        self.assertEqual(self.files_under(self.mac_roms), [])
        self.assertFalse(Downloader(FakeClient(b""), self.settings).is_rom_downloaded(rom))

    def test_card_without_esde_folders_skips_artwork(self):
        d = Downloader(MacLikeClient(b"rom", cover=JPEG), self.target())
        self.assertFalse(d.saves_extras)
        rom = {"id": 1, "fs_name": "Game.sfc", "platform_slug": "snes"}
        entry = d.download_rom(rom).path
        result = d.download_extras(rom, entry)
        self.assertTrue(result.success)
        self.assertEqual((result.saved, result.warnings), ([], []))

    def test_card_with_esde_folders(self):
        target = self.target(media_folder="ES-DE/downloaded_media",
                             gamelists_folder="ES-DE/gamelists", media_types=["covers"])
        d = Downloader(MacLikeClient(b"rom", cover=JPEG), target)
        self.assertTrue(d.saves_extras)
        rom = {"id": 1, "fs_name": "Game.sfc", "platform_slug": "snes", "name": "Game"}
        entry = d.download_rom(rom).path
        result = d.download_extras(rom, entry)
        self.assertEqual(result.warnings, [])
        files = self.files_under(self.mount / "ES-DE")
        self.assertIn("downloaded_media/SFC/covers/Game.jpg", files)
        self.assertIn("gamelists/SFC/gamelist.xml", files)

    def test_gamecube_bios_also_goes_where_standalone_dolphin_looks(self):
        d = Downloader(MacLikeClient(b""), self.target())
        result = d.download_bios({"file_name": "IPL (USA).bin", "file_size_bytes": 4}, "ngc")
        self.assertTrue(result.success, result.error)
        files = self.files_under(self.mount / "bios")
        self.assertIn("dolphin-emu/Sys/GC/USA/IPL.bin", files)
        self.assertIn("GC/USA/IPL.bin", files)
        self.assertFalse([f for f in files if Path(f).name.startswith("._")])

    def test_disconnected_card(self):
        target = CardTarget({"id": "card-1", "name": "Handheld", "roms_folder": "roms",
                             "bios_folder": "bios"}, None, self.tmp / "records")
        d = Downloader(FakeClient(b"rom"), target)
        self.assertIn("isn't connected", d.folder_problem("roms"))
        result = d.download_rom({"id": 1, "fs_name": "Game.sfc", "platform_slug": "snes"})
        self.assertFalse(result.success)
        self.assertIn("isn't connected", result.error)
        self.assertFalse((self.tmp / "roms").exists())

    def test_folder_problem_doesnt_create_anything(self):
        d = Downloader(FakeClient(b""), self.target())
        self.assertIsNone(d.folder_problem("roms"))
        self.assertEqual(self.files_under(self.mount), [])

    def test_multi_file_zip_from_a_mac(self):
        rom = {"id": 2, "fs_name": "Game (USA)", "platform_slug": "psx",
               "has_multiple_files": True}
        payload = zip_bytes({"Game (USA)/Game (USA) (Disc 1).chd": "1",
                             "Game (USA)/Game (USA) (Disc 2).chd": "2",
                             "Game (USA)/.DS_Store": "x",
                             "__MACOSX/Game (USA)/._Game (USA) (Disc 1).chd": "x"})
        result = Downloader(FakeClient(payload), self.target()).download_rom(rom)
        self.assertTrue(result.success, result.error)
        self.assertEqual(self.files_under(self.mount / "roms" / "psx"),
                         ["Game (USA).m3u", "Game (USA).m3u/Game (USA) (Disc 1).chd",
                          "Game (USA).m3u/Game (USA) (Disc 2).chd",
                          "Game (USA).m3u/Game (USA).m3u"])


class CleanTests(TempDirTest):
    def test_remove_appledouble_only_touches_macos_files(self):
        root = self.tmp / "SD"
        game = root / "roms" / "gb" / "Game.gb"
        game.parent.mkdir(parents=True)
        game.write_bytes(b"x")
        made = [appledouble_for(game), appledouble_for(game.parent), appledouble_for(root / "roms")]
        lookalike = game.parent / "._not from macOS"
        lookalike.write_bytes(b"a real file")
        self.assertEqual(remove_appledouble([game], root), 3)
        self.assertFalse(any(p.exists() for p in made))
        self.assertTrue(lookalike.exists() and game.exists())

    def test_clean_volume(self):
        root = self.tmp / "SD"
        keep = [root / "roms" / "snes" / "Game.sfc", root / "bios" / "scph1001.bin",
                root / "roms" / "._lookalike"]
        for path in keep:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"keep")
        junk = [root / ".metadata_never_index", root / ".fseventsd" / "fseventsd-uuid", root / ".Spotlight-V100" / "store.db",
                root / ".Trashes" / "501" / "old.sfc", root / ".DS_Store",
                root / "roms" / ".DS_Store", root / "roms" / "x" / "__MACOSX" / "._y"]
        for path in junk:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"junk")
        appledouble_for(root / "roms" / "snes" / "Game.sfc")
        result = clean_volume(root)
        self.assertEqual(result.failed, [])
        self.assertEqual(result.removed, 8)  # 3 root folders, an old marker, 2 .DS_Store,
        # __MACOSX, 1 ._ file
        self.assertTrue(all(p.exists() for p in keep))
        self.assertEqual(sorted(p.name for p in root.iterdir()),
                         ["bios", "roms"])
        self.assertFalse((root / "roms" / "snes" / "._Game.sfc").exists())

    def test_clean_volume_keeps_protected_spotlight_folder(self):
        root = self.tmp / "SD"
        (root / ".Spotlight-V100").mkdir(parents=True)
        (root / ".DS_Store").write_bytes(b"junk")
        real_rmtree = volumes.shutil.rmtree

        def rmtree(path, *args, **kwargs):
            if Path(path).name == ".Spotlight-V100":
                raise PermissionError(1, "Operation not permitted", str(path))
            return real_rmtree(path, *args, **kwargs)

        with mock.patch.object(volumes.shutil, "rmtree", rmtree):
            result = clean_volume(root)
        self.assertEqual(result.failed, [])  # not something the user can fix
        self.assertTrue(result.spotlight_kept)
        self.assertEqual(result.removed, 1)

    def test_eject_falls_back_to_unmount(self):
        calls, steps = [], []

        def run(command, timeout):
            calls.append(command[:2])
            if command[0] == "diskutil":
                return False, "diskutil didn't finish in 20 seconds"
            return True, ""

        with mock.patch.object(volumes, "_run", run), \
                mock.patch.object(diskarb, "eject", return_value=(False, "it's stuck")), \
                mock.patch.object(volumes, "IS_MAC", True), \
                mock.patch.object(volumes.sys, "platform", "darwin"), \
                mock.patch.object(volumes, "is_mounted", return_value=True):
            ok, message = volumes.eject(Path("/Volumes/SD"), steps.append)
        self.assertTrue(ok)
        self.assertEqual(message, "")
        self.assertEqual(steps, ["unmounting"])
        self.assertEqual(calls[-1], ["umount", "/Volumes/SD"])

    def test_eject_forces_a_busy_unmount(self):
        def run(command, timeout):
            return command[:2] == ["umount", "-f"], "Resource busy"

        with mock.patch.object(volumes, "_run", run), \
                mock.patch.object(diskarb, "eject", side_effect=diskarb.Unavailable("x")), \
                mock.patch.object(volumes, "IS_MAC", True), \
                mock.patch.object(volumes.sys, "platform", "darwin"), \
                mock.patch.object(volumes, "is_mounted", return_value=True):
            self.assertEqual(volumes.eject(Path("/Volumes/SD")), (True, ""))

    def test_eject_uses_disk_arbitration_first(self):
        calls = []

        def run(command, timeout):
            calls.append(command[0])
            return True, ""

        with mock.patch.object(volumes, "_run", run), \
                mock.patch.object(diskarb, "eject", return_value=(True, "")) as da, \
                mock.patch.object(volumes, "IS_MAC", True), \
                mock.patch.object(volumes.sys, "platform", "darwin"):
            self.assertEqual(volumes.eject(Path("/Volumes/SD")), (True, ""))
        da.assert_called_once()
        self.assertEqual(calls, ["sync"])  # no diskutil or umount

    def test_eject_reports_why_macos_refused(self):
        def run(command, timeout):
            return False, "umount: unmount(/Volumes/SD): Operation not permitted"

        with mock.patch.object(volumes, "_run", run), \
                mock.patch.object(diskarb, "eject", return_value=(False, "an app is using it")), \
                mock.patch.object(volumes, "IS_MAC", True), \
                mock.patch.object(volumes.sys, "platform", "darwin"), \
                mock.patch.object(volumes, "is_mounted", return_value=True):
            self.assertEqual(volumes.eject(Path("/Volumes/SD")), (False, "an app is using it"))

    def test_found_folder(self):
        from platforms.profiles import found_folder
        existing = ["megadrive", "SNES", "dc"]
        self.assertEqual(found_folder("genesis", "megadrive", existing, set()), "megadrive")
        self.assertIsNone(found_folder("snes", "snes", existing, set()))  # ES-DE folder is there
        self.assertEqual(found_folder("dc", "dreamcast", existing, set()), "dc")
        self.assertIsNone(found_folder("dc", "dreamcast", existing, {"dc"}))  # another platform's
        self.assertIsNone(found_folder("gba", "gba", existing, set()))

    def test_stop_spotlight_only_when_needed(self):
        root = self.tmp / "SD"
        (root / ".Spotlight-V100").mkdir(parents=True)
        calls = []

        def run(command, timeout):
            calls.append(command[1])
            if command[1] == "-i":
                appledouble_for(root / ".Spotlight-V100")  # what macOS does on FAT
            return True, "Indexing enabled." if command[1] == "-s" else ""

        with mock.patch.object(volumes, "_run", run), mock.patch.object(volumes, "IS_MAC", True):
            self.assertTrue(volumes.stop_spotlight(root))
        self.assertEqual(calls, ["-s", "-i"])
        self.assertEqual(sorted(p.name for p in root.iterdir()), [".Spotlight-V100"])

        calls.clear()
        with mock.patch.object(volumes, "_run", lambda c, t: (calls.append(c[1]) or True,
                                                              "Indexing disabled.")), \
                mock.patch.object(volumes, "IS_MAC", True):
            self.assertTrue(volumes.stop_spotlight(root))
        self.assertEqual(calls, ["-s"])  # already off: the card isn't touched

    def test_zip_junk(self):
        self.assertTrue(is_macos_junk("__MACOSX/Game/._a.bin"))
        self.assertTrue(is_macos_junk("Game/.DS_Store"))
        self.assertFalse(is_macos_junk("Game/Game (Disc 1).chd"))
        archive = self.tmp / "a.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("a.bin", "1")
            zf.writestr("__MACOSX/._a.bin", "x")
        extract_zip(archive, self.tmp / "out", skip_macos_junk=True)
        self.assertEqual(self.files_under(self.tmp / "out"), ["a.bin"])

    def test_list_volumes_skips_the_system_disk(self):
        with mock.patch.object(volumes, "_mount_points", lambda: []):
            self.assertEqual(volumes.list_volumes(), [])
        self.assertFalse(volumes.is_mounted(Path("/")))


if __name__ == "__main__":
    unittest.main()
