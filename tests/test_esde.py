import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from config.settings import AppSettings
from tests.test_downloads import PNG, FakeClient
from utils.downloader import Downloader
from utils.esde import game_details, media_sources, update_gamelist

# Shaped like RomM 5.4's GET /api/roms/{id}
ROM = {
    "id": 319,
    "name": "Asteroids",
    "summary": "Shoot the rocks.\r\n\r\nDon't get hit.",
    "metadatum": {
        "genres": ["Shooter"],
        "companies": ["Atari", "Atari"],
        "developers": [],
        "publishers": [],
        "player_count": "1-2",
        "first_release_date": 378604800000,  # milliseconds
        "average_rating": 65.785,
    },
    "merged_screenshots": ["/assets/romm/resources/roms/5/319/screenshots/0.jpg"],
    "ss_metadata": {
        "box3d_path": "roms/5/319/box3d/box3d.png",
        "logo_path": None,
        "marquee_path": "roms/5/319/marquee/marquee.png",
        "video_path": None,
        "box3d_url": "https://screenscraper.example/never-use-this",
    },
    "has_manual": False,
    "path_manual": "/assets/romm/resources/roms/5/319/manual/319.pdf",
}


class GameDetailsTests(unittest.TestCase):
    def test_fields(self):
        self.assertEqual(game_details(ROM), {
            "name": "Asteroids",
            "desc": "Shoot the rocks.\n\nDon't get hit.",
            "rating": "0.7",                 # 65.785 / 100, rounded up to 0.1
            "releasedate": "19811231T000000",
            "developer": "Atari",            # companies, de-duplicated
            "genre": "Shooter",
            "players": "1-2",
        })

    def test_seconds_and_missing_values(self):
        details = game_details({"name": "X", "metadatum": {"first_release_date": 378604800,
                                                            "average_rating": 0}})
        self.assertEqual(details, {"name": "X", "releasedate": "19811231T000000"})

    def test_strips_characters_xml_cannot_hold(self):
        self.assertEqual(game_details({"name": "A\x00B\x1fC"})["name"], "ABC")


class MediaSourcesTests(unittest.TestCase):
    def test_uses_romm_copies_only(self):
        self.assertEqual(media_sources(ROM), {
            "screenshots": "/assets/romm/resources/roms/5/319/screenshots/0.jpg",
            "3dboxes": "/assets/romm/resources/roms/5/319/box3d/box3d.png",
            "marquees": "/assets/romm/resources/roms/5/319/marquee/marquee.png",
        })

    def test_logo_preferred_for_marquee_and_manual_when_present(self):
        rom = {**ROM, "has_manual": True,
               "ss_metadata": {**ROM["ss_metadata"], "logo_path": "roms/5/319/logo/logo.png"}}
        sources = media_sources(rom)
        self.assertEqual(sources["marquees"], "/assets/romm/resources/roms/5/319/logo/logo.png")
        self.assertEqual(sources["manuals"], "/assets/romm/resources/roms/5/319/manual/319.pdf")


EXISTING = """<?xml version="1.0"?>
<alternativeEmulator>
\t<label>Stella</label>
</alternativeEmulator>
<gameList>
\t<game>
\t\t<path>./Other.a26</path>
\t\t<name>Other</name>
\t</game>
\t<game>
\t\t<path>./Asteroids (USA).a26</path>
\t\t<name>Old name</name>
\t\t<playcount>4</playcount>
\t\t<favorite>true</favorite>
\t</game>
</gameList>
"""


class GamelistTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "atari2600" / "gamelist.xml"

    def tearDown(self):
        self._tmp.cleanup()

    def parse(self):
        text = self.path.read_text().split("?>", 1)[1]
        return ET.fromstring(f"<root>{text}</root>")

    def test_new_file(self):
        update_gamelist(self.path, "Night Trap (USA).m3u", {"name": "Night Trap", "desc": "A & B"})
        game = self.parse().find("gameList/game")
        self.assertEqual(game.findtext("path"), "./Night Trap (USA).m3u")
        self.assertEqual(game.findtext("name"), "Night Trap")
        self.assertEqual(game.findtext("desc"), "A & B")
        self.assertTrue(self.path.read_text().startswith('<?xml version="1.0"?>\n'))

    def test_updates_entry_and_keeps_everything_else(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text(EXISTING)
        update_gamelist(self.path, "Asteroids (USA).a26", {"name": "Asteroids", "players": "1-2"})

        root = self.parse()
        self.assertEqual(root.findtext("alternativeEmulator/label"), "Stella")
        games = root.findall("gameList/game")
        self.assertEqual(len(games), 2)
        self.assertEqual(games[0].findtext("name"), "Other")
        asteroids = games[1]
        self.assertEqual(asteroids.findtext("name"), "Asteroids")
        self.assertEqual(asteroids.findtext("players"), "1-2")
        self.assertEqual(asteroids.findtext("playcount"), "4")
        self.assertEqual(asteroids.findtext("favorite"), "true")
        self.assertEqual(self.path.with_name("gamelist.xml.bak").read_text(), EXISTING)


class DetailsClient(FakeClient):
    def get_rom(self, rom_id):
        return ROM

    def get_asset(self, path):
        return PNG


class DownloadExtrasTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        (tmp / "roms").mkdir()
        (tmp / "ES-DE").mkdir()
        self.tmp = tmp
        self.settings = AppSettings(config_dir=tmp / "cfg", cache_dir=tmp / "data" / "cache")
        self.settings.roms_folder = str(tmp / "roms")
        self.settings.esde_media_path = str(tmp / "ES-DE" / "downloaded_media")
        self.settings.esde_gamelists_path = str(tmp / "ES-DE" / "gamelists")

    def tearDown(self):
        self._tmp.cleanup()

    def test_artwork_and_details(self):
        rom = {"id": 319, "fs_name": "Asteroids (USA).a26", "platform_slug": "atari2600"}
        d = Downloader(DetailsClient(b"rom"), self.settings)
        entry = d.download_rom(rom).path
        stages = []
        result = d.download_extras(rom, entry, stage_callback=stages.append)

        self.assertTrue(result.success, result.error)
        self.assertEqual(result.saved, ["covers", "screenshots", "marquees (logos)",
                                        "3D boxes", "game details"])
        media = self.tmp / "ES-DE" / "downloaded_media" / "atari2600"
        for kind in ("covers", "screenshots", "marquees", "3dboxes"):
            self.assertTrue((media / kind / "Asteroids (USA).png").exists(), kind)
        gamelist = self.tmp / "ES-DE" / "gamelists" / "atari2600" / "gamelist.xml"
        self.assertIn("<name>Asteroids</name>", gamelist.read_text())
        self.assertIn("Saving screenshots", stages)

    def test_only_chosen_media_types(self):
        self.settings.esde_media_types = ["covers"]
        rom = {"id": 319, "fs_name": "Asteroids (USA).a26", "platform_slug": "atari2600"}
        d = Downloader(DetailsClient(b"rom"), self.settings)
        result = d.download_extras(rom, d.download_rom(rom).path)
        self.assertEqual(result.saved, ["covers", "game details"])

    def test_no_gamelists_folder_is_a_warning(self):
        self.settings.esde_gamelists_path = ""
        rom = {"id": 319, "fs_name": "Asteroids (USA).a26", "platform_slug": "atari2600"}
        d = Downloader(DetailsClient(b"rom"), self.settings)
        result = d.download_extras(rom, d.download_rom(rom).path)
        self.assertTrue(result.success)
        self.assertTrue(any("Game details weren't saved" in w for w in result.warnings))


if __name__ == "__main__":
    unittest.main()
