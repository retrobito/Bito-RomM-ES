import json
import tempfile
import unittest
from pathlib import Path

from config.settings import AppSettings, migrate, CONFIG_VERSION
from platforms.bios import plan_bios, gamecube_region
from platforms.esde_systems import ESDE_SYSTEMS, ROMM_SLUG_TO_ESDE
from platforms.profiles import default_folder, is_esde_system


class DefaultFolderTests(unittest.TestCase):
    def test_slugs_that_already_match_esde(self):
        for slug in ["ps2", "psx", "snes", "nes", "n64", "gba", "gb", "gbc", "wii",
                     "nds", "psp", "saturn", "genesis", "segacd", "arcade", "3do"]:
            self.assertEqual(default_folder(slug), slug, slug)

    def test_slugs_renamed_for_esde(self):
        expected = {
            "ngc": "gc", "dc": "dreamcast", "acpc": "amstradcpc", "appleii": "apple2",
            "jaguar": "atarijaguar", "lynx": "atarilynx", "neo-geo-pocket-color": "ngpc",
            "wonderswan-color": "wonderswancolor", "win": "windows", "sms": "mastersystem",
            "turbografx-cd": "tg-cd", "3ds": "n3ds", "neo-geo-cd": "neogeocd",
        }
        for slug, folder in expected.items():
            self.assertEqual(default_folder(slug), folder, slug)

    def test_every_mapped_folder_is_an_esde_system(self):
        for slug, folder in ROMM_SLUG_TO_ESDE.items():
            self.assertIn(folder, ESDE_SYSTEMS, slug)

    def test_unknown_platform_uses_server_folder(self):
        self.assertEqual(default_folder("my-custom", "MyCustom"), "MyCustom")
        self.assertEqual(default_folder("my-custom"), "my-custom")
        self.assertFalse(is_esde_system("my-custom"))

    def test_unknown_slug_with_esde_server_folder(self):
        self.assertEqual(default_folder("some-new-slug", "megadrive"), "megadrive")


class BiosPlanTests(unittest.TestCase):
    def test_flat_by_default(self):
        plan = plan_bios("scph5501.bin", "psx", "/b")
        self.assertEqual([d.path for d in plan.destinations], [Path("/b/scph5501.bin")])
        self.assertEqual(plan.warnings, [])

    def test_core_subfolders(self):
        self.assertEqual(plan_bios("dc_boot.bin", "dc", "/b").destinations[0].path,
                         Path("/b/dc/dc_boot.bin"))
        self.assertEqual(plan_bios("SCPH-70012.bin", "ps2", "/b").destinations[0].path,
                         Path("/b/SCPH-70012.bin"))

    def test_ps2_copies_for_pcsx2_and_armsx2(self):
        plan = plan_bios("ps2.bin", "ps2", "/b", pcsx2_bios_dir="/p", armsx2_bios_dir="/a")
        self.assertEqual([(d.path, d.label) for d in plan.destinations], [
            (Path("/b/ps2.bin"), "BIOS folder"),
            (Path("/p/ps2.bin"), "PCSX2"),
            (Path("/a/ps2.bin"), "ARMSX2"),
        ])

    def test_ps2_no_duplicate_when_both_emulators_share_a_folder(self):
        plan = plan_bios("ps2.bin", "ps2", "/b", pcsx2_bios_dir="/s", armsx2_bios_dir="/s")
        self.assertEqual([d.label for d in plan.destinations], ["BIOS folder", "PCSX2"])

    def test_arcade_bios_for_fbneo(self):
        plan = plan_bios("neogeo.zip", "arcade", "/b")
        self.assertEqual([d.path for d in plan.destinations], [Path("/b/fbneo/neogeo.zip")])

    def test_ps2_extra_copy_for_standalone_pcsx2(self):
        plan = plan_bios("SCPH-70012.bin", "ps2", "/b", pcsx2_bios_dir="/p")
        self.assertEqual([d.path for d in plan.destinations],
                         [Path("/b/SCPH-70012.bin"), Path("/p/SCPH-70012.bin")])

    def test_ps2_no_duplicate_when_pcsx2_points_at_bios_folder(self):
        plan = plan_bios("x.bin", "ps2", "/b", pcsx2_bios_dir="/b")
        self.assertEqual(len(plan.destinations), 1)

    def test_gamecube_ipl(self):
        plan = plan_bios("gc-pal-12.bin", "ngc", "/b", dolphin_user_dir="/d")
        self.assertEqual([d.path for d in plan.destinations], [
            Path("/b/dolphin-emu/Sys/GC/EUR/IPL.bin"),
            Path("/d/GC/EUR/IPL.bin"),
        ])

    def test_gamecube_without_dolphin_folder_warns(self):
        plan = plan_bios("gc-ntsc-12.bin", "ngc", "/b")
        self.assertEqual(len(plan.destinations), 1)
        self.assertTrue(plan.warnings)

    def test_gamecube_shared_files(self):
        plan = plan_bios("dsp_rom.bin", "ngc", "/b", dolphin_user_dir="/d")
        self.assertEqual(plan.destinations[1].path, Path("/d/GC/dsp_rom.bin"))

    def test_gamecube_unknown_region(self):
        plan = plan_bios("IPL.bin", "ngc", "/b", dolphin_user_dir="/d")
        self.assertEqual([d.path for d in plan.destinations], [Path("/b/IPL.bin")])
        self.assertTrue(plan.warnings)

    def test_regions(self):
        self.assertEqual(gamecube_region("gc-ntsc-12.bin"), "USA")
        self.assertEqual(gamecube_region("gc-pal-10.bin"), "EUR")
        self.assertEqual(gamecube_region("gc-ntsc-j.bin"), "JAP")
        self.assertEqual(gamecube_region("[BIOS] Nintendo GameCube IPL (Japan).bin"), "JAP")
        self.assertEqual(gamecube_region("IPL (USA).bin"), "USA")
        self.assertIsNone(gamecube_region("IPL.bin"))

    def test_no_bios_folder(self):
        plan = plan_bios("a.bin", "psx", "")
        self.assertEqual(plan.destinations, [])
        self.assertTrue(plan.warnings)


V1_CONFIG = {
    "romm": {"server_url": "https://romm.example", "api_key": "k"},
    "paths": {
        "roms_folder": "/r",
        "retroarch": {"saves": "/ra/saves", "bios": "/ra/system"},
        "dolphin": {"saves": "/home/Dolphin/GC", "bios": "/home/Dolphin/Sys"},
        "pcsx2": {"saves": "/p/memcards", "bios": "/p/bios"},
        "esde": {"media": "/m"},
    },
    "platform_mapping": {"ngc": "ngc", "snes": "snes", "ps2": "PlayStation2", "dc": "dreamcast"},
    "configured": True,
}


class MigrationTests(unittest.TestCase):
    def test_migrate_v1(self):
        data = migrate(V1_CONFIG)
        paths = data["paths"]
        self.assertEqual(data["config_version"], CONFIG_VERSION)
        self.assertEqual(paths["bios_folder"], "/ra/system")
        self.assertNotIn("bios", paths["retroarch"])
        self.assertEqual(paths["dolphin"]["user_dir"], "/home/Dolphin")
        self.assertNotIn("bios", paths["dolphin"])
        self.assertEqual(paths["pcsx2"]["bios"], "/p/bios")
        # Only real user changes survive; old slug-as-folder defaults are dropped
        self.assertEqual(data["platform_folders"], {"ps2": "PlayStation2"})
        self.assertNotIn("platform_mapping", data)

    def test_migrate_does_not_modify_input(self):
        before = json.dumps(V1_CONFIG, sort_keys=True)
        migrate(V1_CONFIG)
        self.assertEqual(json.dumps(V1_CONFIG, sort_keys=True), before)

    def test_settings_file_upgrade_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "config.json").write_text(json.dumps(V1_CONFIG))
            settings = AppSettings(config_dir=tmp, cache_dir=tmp / "cache")

            self.assertTrue((tmp / "config.v1.json").exists())
            saved = json.loads((tmp / "config.json").read_text())
            self.assertEqual(saved["config_version"], CONFIG_VERSION)
            self.assertEqual((tmp / "config.json").stat().st_mode & 0o777, 0o600)

            self.assertEqual(settings.bios_folder, "/ra/system")
            self.assertEqual(settings.get_local_platform_folder("ngc"), "gc")
            self.assertEqual(settings.get_local_platform_folder("ps2"), "PlayStation2")
            self.assertEqual(settings.get_rom_path("ngc", "Game.rvz"), Path("/r/gc/Game.rvz"))

    def test_settings_copied_from_old_app_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            old = tmp / "old"
            old.mkdir()
            (old / "config.json").write_text(json.dumps(V1_CONFIG))
            settings = AppSettings(config_dir=tmp / "new", cache_dir=tmp / "c",
                                   legacy_config_dir=old)
            self.assertEqual(settings.server_url, "https://romm.example")
            self.assertTrue((old / "config.json").exists())  # old folder left alone
            # An existing new config is never replaced
            settings.server_url = "https://other.example"
            again = AppSettings(config_dir=tmp / "new", cache_dir=tmp / "c",
                                legacy_config_dir=old)
            self.assertEqual(again.server_url, "https://other.example")

    def test_download_record_copied_from_old_app_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            old = tmp / "old_data"
            old.mkdir()
            (old / "downloads.json").write_text('{"https://romm.example": {"1": "gc/Game.rvz"}}')
            settings = AppSettings(config_dir=tmp / "cfg", cache_dir=tmp / "data" / "cache",
                                   legacy_data_dir=old)
            copied = settings.data_dir / "downloads.json"
            self.assertEqual(json.loads(copied.read_text()), {"https://romm.example": {"1": "gc/Game.rvz"}})
            self.assertTrue((old / "downloads.json").exists())  # old folder left alone
            # An existing new record is never replaced
            copied.write_text("{}")
            AppSettings(config_dir=tmp / "cfg", cache_dir=tmp / "data" / "cache",
                        legacy_data_dir=old)
            self.assertEqual(copied.read_text(), "{}")

    def test_defaults_are_not_shared(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = AppSettings(config_dir=Path(tmp) / "a", cache_dir=Path(tmp) / "ca")
            a.bios_folder = "/changed"
            b = AppSettings(config_dir=Path(tmp) / "b", cache_dir=Path(tmp) / "cb")
            self.assertEqual(b.bios_folder, "")

    def test_theme_defaults_to_auto_and_is_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            dirs = dict(config_dir=Path(tmp) / "c", cache_dir=Path(tmp) / "cc")
            settings = AppSettings(**dirs)
            self.assertEqual(settings.theme, "auto")
            settings.theme = "light"
            self.assertEqual(AppSettings(**dirs).theme, "light")
            settings.theme = "purple"
            self.assertEqual(settings.theme, "auto")



class FolderMappingTests(unittest.TestCase):
    """Status of each platform's local folder (Platform Directory Mapping)"""

    def test_esde_folder_that_exists(self):
        from platforms.profiles import EXISTS, folder_status
        status = folder_status("amstradcpc", "amstradcpc", {"amstradcpc"}, [], case_insensitive=False)
        self.assertEqual(status["kind"], EXISTS)
        self.assertEqual(status["system"], "Amstrad CPC")

    def test_esde_folder_created_on_first_download(self):
        from platforms.profiles import NEW, folder_status
        self.assertEqual(folder_status("amstradcpc", "amstradcpc", set(), [], False)["kind"], NEW)

    def test_chosen_folder_es_de_does_not_know(self):
        from platforms.profiles import NOT_ESDE, folder_status
        status = folder_status("Amstrad CPC", "amstradcpc", {"Amstrad CPC"}, [], False)
        self.assertEqual(status["kind"], NOT_ESDE)
        self.assertTrue(status["exists"])

    def test_default_without_es_de_system_is_not_a_warning(self):
        # A custom platform has no ES-DE folder; only a user's own choice warns
        from platforms.profiles import NEW, folder_status
        self.assertEqual(folder_status("mycustom", "mycustom", set(), [], False)["kind"], NEW)

    def test_shared_folder(self):
        from platforms.profiles import DUPLICATE, folder_status
        self.assertEqual(folder_status("megadrive", "megadrive", set(), ["Sega Genesis"], False)["kind"],
                         DUPLICATE)

    def test_capitals_only_matter_on_linux(self):
        from platforms.profiles import EXISTS, NOT_ESDE, folder_key, folder_status
        mac_existing = {folder_key("AmstradCPC", True)}
        self.assertEqual(folder_status("AmstradCPC", "amstradcpc", mac_existing, [], True)["kind"], EXISTS)
        self.assertEqual(folder_status("AmstradCPC", "amstradcpc", {"AmstradCPC"}, [], False)["kind"],
                         NOT_ESDE)

    def test_local_folders_lists_only_visible_folders(self):
        from platforms.profiles import local_folders
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("snes", "Amiga", ".hidden"):
                (Path(tmp) / name).mkdir()
            (Path(tmp) / "readme.txt").write_text("x")
            self.assertEqual(local_folders(tmp), ["Amiga", "snes"])
            self.assertEqual(local_folders(str(Path(tmp) / "missing")), [])


if __name__ == "__main__":
    unittest.main()


class ShortPlatformNameTests(unittest.TestCase):
    def test_long_names_are_shortened(self):
        from platforms.names import short_platform_name
        self.assertEqual(short_platform_name("Nintendo Entertainment System", "nes"), "NES")
        self.assertEqual(short_platform_name("Super Nintendo Entertainment System", "snes"), "SNES")
        self.assertEqual(short_platform_name("Sega Master System/Mark III", "sms"), "Sega Master System")
        # By name alone, when the slug isn't one we know
        self.assertEqual(short_platform_name("Super Nintendo Entertainment System", "custom"), "SNES")

    def test_names_up_to_the_limit_are_kept(self):
        from platforms.names import short_platform_name
        for name in ["Turbografx-16/PC Engine CD", "Sega Mega Drive/Genesis", "PlayStation 2"]:
            self.assertEqual(short_platform_name(name), name)

    def test_unknown_long_names_fall_back(self):
        from platforms.names import short_platform_name, MAX_LENGTH
        self.assertEqual(short_platform_name("Some Very Long Console Name/Other Name"),
                         "Some Very Long Console Name")
        self.assertEqual(short_platform_name("Long Console Name (Extra Region Note)"),
                         "Long Console Name")
        self.assertLessEqual(len(short_platform_name("A/" + "B" * 40)), MAX_LENGTH)
