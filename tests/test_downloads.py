import io
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

from api.romm_client import DownloadCancelled, RomMClient, RomMError
from config.settings import AppSettings
from detection.emulator_paths import EmulatorDetector
from utils.downloader import Downloader
from utils.files import (
    arrange_game_folder, extract_zip, flatten_single_folder, image_for_esde,
    media_stem, safe_name,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"rest"
JPEG = b"\xff\xd8\xff\xe0" + b"rest"


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def files_under(self, folder: Path):
        return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


class SafeNameTests(unittest.TestCase):
    def test_strips_folders(self):
        self.assertEqual(safe_name("../../etc/passwd"), "passwd")
        self.assertEqual(safe_name("a\\b\\c.sfc"), "c.sfc")
        self.assertEqual(safe_name("/abs/Game (USA).sfc"), "Game (USA).sfc")

    def test_rejects_empty(self):
        for bad in ("", ".", "..", "dir/", None):
            with self.assertRaises(ValueError):
                safe_name(bad)


class ImageTests(unittest.TestCase):
    def test_png_and_jpeg_pass_through(self):
        self.assertEqual(image_for_esde(PNG), (PNG, ".png"))
        self.assertEqual(image_for_esde(JPEG), (JPEG, ".jpg"))

    def test_other_formats_become_png(self):
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (4, 4), "red").save(buf, format="WEBP")
        data, ext = image_for_esde(buf.getvalue())
        self.assertEqual(ext, ".png")
        self.assertTrue(data.startswith(b"\x89PNG"))

    def test_not_an_image(self):
        self.assertIsNone(image_for_esde(b"<html>not found</html>"))


class MediaStemTests(TempDirTest):
    def test_file_drops_extension(self):
        f = self.tmp / "Super Mario World (USA).sfc"
        f.write_bytes(b"x")
        self.assertEqual(media_stem(f), "Super Mario World (USA)")

    def test_plain_folder_keeps_dots(self):
        d = self.tmp / "Dr. Mario (USA)"
        d.mkdir()
        (d / "a.bin").write_bytes(b"x")
        self.assertEqual(media_stem(d), "Dr. Mario (USA)")

    def test_directory_as_file_keeps_extension(self):
        # ES-DE only strips extensions from files, never from folders
        d = self.tmp / "Game (USA).m3u"
        d.mkdir()
        (d / "Game (USA).m3u").write_text("x")
        self.assertEqual(media_stem(d), "Game (USA).m3u")


class ArrangeFolderTests(TempDirTest):
    PSX = {".cue", ".bin", ".chd", ".m3u"}

    def make(self, *names):
        for n in names:
            (self.tmp / n).write_bytes(b"x")

    def test_multi_disc_gets_playlist(self):
        self.make("G (Disc 10).cue", "G (Disc 10).bin", "G (Disc 2).cue", "G (Disc 2).bin")
        self.assertEqual(arrange_game_folder(self.tmp, "G", self.PSX), "G.m3u")
        self.assertEqual((self.tmp / "G.m3u").read_text(),
                         "G (Disc 2).cue\nG (Disc 10).cue\n")

    def test_existing_playlist_is_used(self):
        self.make("Other.m3u", "a.chd", "b.chd")
        self.assertEqual(arrange_game_folder(self.tmp, "G", self.PSX), "Other.m3u")
        self.assertFalse((self.tmp / "G.m3u").exists())

    def test_single_disc(self):
        self.make("G (USA).cue", "G (USA) (Track 1).bin", "G (USA) (Track 2).bin")
        self.assertEqual(arrange_game_folder(self.tmp, "G", self.PSX), "G (USA).cue")

    def test_no_playlist_when_system_cant_use_one(self):
        self.make("a.iso", "b.iso")
        self.assertEqual(arrange_game_folder(self.tmp, "G", {".iso"}), "G")
        self.assertFalse((self.tmp / "G.m3u").exists())

    def test_nothing_to_launch(self):
        self.make("GAME.EXE", "DATA.DAT")
        self.assertEqual(arrange_game_folder(self.tmp, "G", {".exe", ".m3u"}), "G")


class ZipTests(TempDirTest):
    def test_rejects_paths_outside_target(self):
        z = self.tmp / "evil.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("../escape.txt", "x")
        with self.assertRaises(ValueError):
            extract_zip(z, self.tmp / "out")
        self.assertFalse((self.tmp / "escape.txt").exists())

    def test_flatten_single_folder(self):
        out = self.tmp / "out"
        (out / "Game").mkdir(parents=True)
        (out / "Game" / "a.cue").write_text("x")
        flatten_single_folder(out)
        self.assertEqual(self.files_under(out), ["a.cue"])


class FakeResponse:
    def __init__(self, chunks, length=None, status=200):
        self.chunks = chunks
        self.status_code = status
        self.headers = {} if length is None else {"content-length": str(length)}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size):
        yield from self.chunks


class FakeSession:
    def __init__(self, response):
        self.response = response
        self.headers = {}

    def get(self, *a, **kw):
        return self.response


class ClientDownloadTests(TempDirTest):
    def client(self, response):
        c = RomMClient("https://romm.example", "k")
        c.session = FakeSession(response)
        return c

    def test_complete_download(self):
        dest = self.tmp / "g.sfc"
        self.client(FakeResponse([b"ab", b"cd"], length=4))._download("u", dest)
        self.assertEqual(dest.read_bytes(), b"abcd")
        self.assertEqual(self.files_under(self.tmp), ["g.sfc"])

    def test_short_download_leaves_nothing(self):
        dest = self.tmp / "g.sfc"
        with self.assertRaises(RomMError):
            self.client(FakeResponse([b"ab"], length=4))._download("u", dest)
        self.assertEqual(self.files_under(self.tmp), [])

    def test_cancel_leaves_nothing(self):
        dest = self.tmp / "g.sfc"
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(DownloadCancelled):
            self.client(FakeResponse([b"ab"]))._download("u", dest, cancel=cancel)
        self.assertEqual(self.files_under(self.tmp), [])

    def test_get_roms_pages(self):
        c = RomMClient("https://romm.example", "k")
        calls = []

        def fake_request(method, endpoint, params=None, **kw):
            calls.append(params["offset"])
            items = [{"id": i} for i in range(params["offset"], min(params["offset"] + 2, 5))]
            return {"items": items, "total": 5}

        c._request = fake_request
        import api.romm_client as rc
        old, rc.PAGE_SIZE = rc.PAGE_SIZE, 2
        try:
            roms = c.get_roms(platform_id=1)
        finally:
            rc.PAGE_SIZE = old
        self.assertEqual([r["id"] for r in roms], [0, 1, 2, 3, 4])
        self.assertEqual(calls, [0, 2, 4])


class FakeClient(RomMClient):
    def __init__(self, payload: bytes, cover: bytes = PNG):
        super().__init__("https://romm.example", "k")
        self.payload = payload
        self.cover = cover

    def download_rom(self, rom, destination, progress_callback=None, cancel=None,
                     stage_callback=None):
        if stage_callback:
            stage_callback("Finishing")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(self.payload)
        return destination

    def get_rom_cover(self, rom):
        return self.cover


def zip_bytes(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


class DownloaderTests(TempDirTest):
    def setUp(self):
        super().setUp()
        self.roms = self.tmp / "roms"
        self.media = self.tmp / "media"
        self.roms.mkdir()
        self.media.mkdir()
        self.settings = AppSettings(config_dir=self.tmp / "cfg", cache_dir=self.tmp / "data" / "cache")
        self.settings.roms_folder = str(self.roms)
        self.settings.esde_media_path = str(self.media)

    def test_single_file_rom_and_cover(self):
        rom = {"id": 1, "fs_name": "Super Mario World (USA).sfc", "name": "Super Mario World",
               "platform_slug": "snes"}
        d = Downloader(FakeClient(b"rom", cover=JPEG), self.settings)
        result = d.download_rom(rom)
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.path, self.roms / "snes" / "Super Mario World (USA).sfc")
        self.assertTrue(d.is_rom_downloaded(rom))

        (self.media / "snes" / "covers").mkdir(parents=True)
        stale = self.media / "snes" / "covers" / "Super Mario World (USA).png"
        stale.write_bytes(PNG)
        cover = d.download_cover(rom, result.path)
        self.assertTrue(cover.success, cover.error)
        self.assertEqual(self.files_under(self.media / "snes" / "covers"),
                         ["Super Mario World (USA).jpg"])

    def test_multi_disc_rom(self):
        rom = {"id": 2, "fs_name": "Game (USA)", "platform_slug": "psx",
               "has_multiple_files": True}
        payload = zip_bytes({"Game (USA)/Game (USA) (Disc 1).chd": "1",
                             "Game (USA)/Game (USA) (Disc 2).chd": "2"})
        d = Downloader(FakeClient(payload), self.settings)
        stages, progress = [], []
        result = d.download_rom(rom, progress_callback=lambda a, b: progress.append((a, b)),
                                stage_callback=stages.append)
        self.assertTrue(result.success, result.error)
        self.assertEqual(stages, ["Downloading", "Finishing", "Unpacking", "Finishing"])
        self.assertEqual(progress[-1], (2, 2))  # unpacking reached 100%
        self.assertEqual(self.files_under(self.roms / "psx"), [
            "Game (USA).m3u",
            "Game (USA).m3u/Game (USA) (Disc 1).chd",
            "Game (USA).m3u/Game (USA) (Disc 2).chd",
            "Game (USA).m3u/Game (USA).m3u",
        ])
        self.assertEqual(d.local_entry(rom), self.roms / "psx" / "Game (USA).m3u")

        d.download_cover(rom)
        self.assertTrue((self.media / "psx" / "covers" / "Game (USA).m3u.png").exists())

    def test_cancel_while_unpacking_leaves_nothing(self):
        rom = {"id": 5, "fs_name": "Game", "platform_slug": "psx", "has_multiple_files": True}
        payload = zip_bytes({"a.chd": "1", "b.chd": "2"})
        cancel = threading.Event()

        def on_stage(name):
            if name == "Unpacking":
                cancel.set()

        result = Downloader(FakeClient(payload), self.settings).download_rom(
            rom, cancel=cancel, stage_callback=on_stage)
        self.assertTrue(result.cancelled)
        self.assertEqual(self.files_under(self.roms / "psx"), [])

    def test_cover_creates_missing_media_folder(self):
        rom = {"id": 6, "fs_name": "g.sfc", "platform_slug": "snes"}
        self.settings.esde_media_path = str(self.tmp / "new_media")
        d = Downloader(FakeClient(b"x"), self.settings)
        result = d.download_rom(rom)
        cover = d.download_cover(rom, result.path)
        self.assertTrue(cover.success, cover.error)
        self.assertTrue((self.tmp / "new_media" / "snes" / "covers" / "g.png").exists())

    def test_cover_refuses_when_drive_missing(self):
        rom = {"id": 7, "fs_name": "g.sfc", "platform_slug": "snes"}
        self.settings.esde_media_path = str(self.tmp / "Drive" / "ES-DE" / "media")
        d = Downloader(FakeClient(b"x"), self.settings)
        cover = d.download_cover(rom, d.download_rom(rom).path)
        self.assertFalse(cover.success)
        self.assertIn("isn't available", cover.error)
        self.assertFalse((self.tmp / "Drive").exists())

    def test_bios_copy_skipped_when_emulator_folder_missing(self):
        class BiosClient(FakeClient):
            def download_firmware(self, firmware, destination, progress=None, cancel=None):
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(b"bios")
                return destination

        self.settings.bios_folder = str(self.tmp / "bios")
        (self.tmp / "bios").mkdir()
        self.settings.pcsx2_bios_dir = str(self.tmp / "OldDrive" / "bios")
        d = Downloader(BiosClient(b""), self.settings)
        result = d.download_bios({"id": 1, "file_name": "ps2.bin", "file_size_bytes": 4}, "ps2")
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.extra_paths, [])
        self.assertTrue(any("PCSX2" in w for w in result.warnings))
        self.assertFalse((self.tmp / "OldDrive").exists())
        self.assertEqual(d.bios_status({"id": 1, "file_name": "ps2.bin", "file_size_bytes": 4},
                                       "ps2"), "partial")

    def test_unsafe_name_stays_inside(self):
        rom = {"id": 3, "fs_name": "../../evil.sfc", "platform_slug": "snes"}
        result = Downloader(FakeClient(b"x"), self.settings).download_rom(rom)
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.path, self.roms / "snes" / "evil.sfc")

    def test_missing_roms_folder_creates_nothing(self):
        missing = self.tmp / "Volumes" / "Drive" / "roms"
        self.settings.roms_folder = str(missing)
        rom = {"id": 4, "fs_name": "g.sfc", "platform_slug": "snes"}
        result = Downloader(FakeClient(b"x"), self.settings).download_rom(rom)
        self.assertFalse(result.success)
        self.assertIn("isn't available", result.error)
        self.assertFalse((self.tmp / "Volumes").exists())


class DetectionTests(TempDirTest):
    def test_esde_settings_without_root_element(self):
        settings = self.tmp / "ES-DE" / "settings"
        settings.mkdir(parents=True)
        (self.tmp / "Games").mkdir()
        (settings / "es_settings.xml").write_text(
            '<?xml version="1.0"?>\n'
            '<bool name="Something" value="true" />\n'
            f'<string name="ROMDirectory" value="{self.tmp / "Games"}" />\n'
            '<string name="MediaDirectory" value="" />\n'
        )
        esde = EmulatorDetector(home=self.tmp).detect_esde()
        self.assertTrue(esde["detected"])
        self.assertEqual(esde["roms"], str((self.tmp / "Games").resolve()))
        self.assertTrue(esde["roms_available"])
        self.assertEqual(esde["media"], str((self.tmp / "ES-DE").resolve() / "downloaded_media"))

    def test_esde_folder_behind_symlink_shows_real_location(self):
        drive = self.tmp / "Drive" / "ES-DE"
        (drive / "settings").mkdir(parents=True)
        (drive / "settings" / "es_settings.xml").write_text("")
        (self.tmp / "ES-DE").symlink_to(drive)
        esde = EmulatorDetector(home=self.tmp).detect_esde()
        real = drive.resolve()
        self.assertEqual(esde["media"], str(real / "downloaded_media"))
        self.assertEqual(esde["gamelists"], str(real / "gamelists"))

    def test_esde_default_rom_folder(self):
        (self.tmp / "ES-DE" / "settings").mkdir(parents=True)
        (self.tmp / "ES-DE" / "settings" / "es_settings.xml").write_text("")
        esde = EmulatorDetector(home=self.tmp).detect_esde()
        self.assertEqual(esde["roms"], str(self.tmp / "ROMs"))
        self.assertFalse(esde["roms_available"])

    def test_retroarch_config_subfolder(self):
        ra = self.tmp / "Library" / "Application Support" / "RetroArch"
        (ra / "config").mkdir(parents=True)
        (ra / "saves").mkdir()
        (ra / "config" / "retroarch.cfg").write_text(
            f'system_directory = "{self.tmp / "bios"}"\n'
            'savefile_directory = "default"\n'
        )
        result = EmulatorDetector(home=self.tmp).detect_retroarch()
        self.assertTrue(result["detected"])
        self.assertEqual(result["bios"], str((self.tmp / "bios").resolve()))
        self.assertEqual(result["saves"], str(ra.resolve() / "saves"))

    def test_pcsx2_bios_folder(self):
        pcsx2 = self.tmp / "Library" / "Application Support" / "PCSX2"
        (pcsx2 / "inis").mkdir(parents=True)
        (pcsx2 / "inis" / "PCSX2.ini").write_text("[Folders]\nBios = bios\nMemoryCards = memcards\n")
        result = EmulatorDetector(home=self.tmp).detect_pcsx2()
        self.assertEqual(result["bios"], str((pcsx2 / "bios").resolve()))


if __name__ == "__main__":
    unittest.main()
