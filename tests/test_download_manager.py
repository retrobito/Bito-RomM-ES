import os
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication

from ui.download_manager import (
    BIOS, CANCELLED, DONE, EXTRAS, FAILED, QUEUED, ROM, SKIPPED, DownloadManager,
)
from utils.downloader import DownloadResult

app = QApplication.instance() or QApplication([])


class FakeDownloader:
    def __init__(self, have=(), fail=()):
        self.have, self.fail = set(have), set(fail)
        self.running = self.most_at_once = 0
        self.calls = []

    def is_rom_downloaded(self, rom):
        return rom["id"] in self.have

    def download_rom(self, rom, progress, cancel, stage):
        self.calls.append(("rom", rom["id"]))
        self.running += 1
        self.most_at_once = max(self.most_at_once, self.running)
        stage("Downloading")
        time.sleep(0.02)
        progress(1, 2)
        progress(2, 2)
        self.running -= 1
        if rom["id"] in self.fail:
            return DownloadResult(success=False, error="boom")
        self.have.add(rom["id"])
        return DownloadResult(success=True, path=Path("/roms/snes") / f"{rom['id']}.sfc")

    def download_extras(self, rom, entry, cancel, stage):
        self.calls.append(("extras", rom["id"]))
        return DownloadResult(success=True, saved=["covers", "game details"])

    def download_bios(self, firmware, slug, progress, cancel):
        self.calls.append(("bios", firmware["id"], slug))
        return DownloadResult(success=True, path=Path("/bios/x"), extra_paths=[Path("/y")])


def rom(i):
    return {"id": i, "name": f"Game {i}", "fs_name": f"{i}.sfc", "platform_slug": "snes"}


def run_until_idle(manager, timeout_ms=5000):
    if not manager.has_active():
        return
    loop = QEventLoop()
    manager.queue_finished.connect(loop.quit)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    manager.queue_finished.disconnect(loop.quit)


class DownloadManagerTests(unittest.TestCase):
    def test_runs_one_at_a_time_and_reports_results(self):
        d = FakeDownloader(fail={2})
        m = DownloadManager(d)
        downloaded = []
        m.rom_downloaded.connect(downloaded.append)
        self.assertEqual(m.enqueue_roms([rom(1), rom(2), rom(3)]), 3)
        run_until_idle(m)

        self.assertEqual([j.status for j in m.jobs], [DONE, FAILED, DONE])
        self.assertEqual(m.jobs[1].message, "boom")
        self.assertEqual(downloaded, [1, 3])
        self.assertEqual(d.most_at_once, 1)
        self.assertEqual(m.jobs[0].message, "Downloaded with covers, game details")

    def test_no_duplicates_while_queued(self):
        m = DownloadManager(FakeDownloader())
        self.assertEqual(m.enqueue_roms([rom(1), rom(1)]), 1)
        self.assertEqual(m.enqueue_roms([rom(1)]), 0)
        run_until_idle(m)
        self.assertEqual(m.enqueue_roms([rom(1)]), 1)  # finished, so it can be queued again

    def test_already_downloaded_is_skipped(self):
        d = FakeDownloader(have={1})
        m = DownloadManager(d)
        m.enqueue_roms([rom(1)])
        run_until_idle(m)
        self.assertEqual(m.jobs[0].status, SKIPPED)
        self.assertEqual(d.calls, [])

    def test_cancel_queued_job(self):
        d = FakeDownloader()
        m = DownloadManager(d)
        m.enqueue_roms([rom(1), rom(2)])
        m.cancel(m.jobs[1])  # still waiting behind job 1
        self.assertEqual(m.jobs[1].status, CANCELLED)
        run_until_idle(m)
        self.assertEqual(d.calls, [("rom", 1), ("extras", 1)])

    def test_retry_failed(self):
        d = FakeDownloader(fail={1})
        m = DownloadManager(d)
        m.enqueue_roms([rom(1)])
        run_until_idle(m)
        d.fail.clear()
        self.assertEqual(m.retry_failed(), 1)
        run_until_idle(m)
        self.assertEqual([j.status for j in m.jobs], [DONE])

    def test_artwork_only_and_bios(self):
        d = FakeDownloader(have={1})
        m = DownloadManager(d)
        bios_done = []
        m.bios_finished.connect(lambda: bios_done.append(True))
        m.enqueue_roms([rom(1)], artwork_only=True)
        m.enqueue_bios([({"id": 9, "file_name": "scph5501.bin"}, "psx", "PlayStation")])
        run_until_idle(m)
        self.assertEqual([j.kind for j in m.jobs], [EXTRAS, BIOS])
        self.assertEqual([j.status for j in m.jobs], [DONE, DONE])
        self.assertEqual(d.calls, [("extras", 1), ("bios", 9, "psx")])
        self.assertEqual(m.jobs[1].message, "Saved to 2 places")
        self.assertEqual(bios_done, [True])

    def test_clear_finished_keeps_unfinished_jobs(self):
        m = DownloadManager(FakeDownloader())
        m.enqueue_roms([rom(1)])
        run_until_idle(m)
        m.enqueue_roms([rom(2), rom(3)])  # 2 starts at once, 3 waits
        m.clear_finished()
        self.assertEqual([(j.rom_id, j.status) for j in m.jobs],
                         [(2, "running"), (3, QUEUED)])
        run_until_idle(m)

    def test_jobs_keep_their_destination(self):
        mac, card = FakeDownloader(), FakeDownloader()
        card.target_id, card.target_name = "card-1", "Handheld"
        m = DownloadManager(mac)
        m.enqueue_roms([rom(1), rom(2)])
        m.set_downloader(card)  # the user switches to the SD card
        # The same game can go to both places
        self.assertEqual(m.enqueue_roms([rom(1)]), 1)
        self.assertEqual(m.active_rom_ids(), {1})
        self.assertTrue(m.has_active_for("local") and m.has_active_for("card-1"))
        downloaded = []
        m.rom_downloaded.connect(downloaded.append)
        run_until_idle(m)
        self.assertEqual(mac.calls, [("rom", 1), ("extras", 1), ("rom", 2), ("extras", 2)])
        self.assertEqual(card.calls, [("rom", 1), ("extras", 1)])
        self.assertEqual([j.target_name for j in m.jobs], ["", "", "Handheld"])
        self.assertEqual(downloaded, [1])  # only the card's counts as downloaded here
        self.assertEqual(m.last_job_for_rom(2), None)

    def test_retry_uses_the_jobs_destination(self):
        mac, card = FakeDownloader(), FakeDownloader(fail={1})
        card.target_id = "card-1"
        m = DownloadManager(card)
        m.enqueue_roms([rom(1)])
        run_until_idle(m)
        m.set_downloader(mac)
        card.fail.clear()
        self.assertEqual(m.retry_failed(), 1)
        run_until_idle(m)
        self.assertEqual(card.calls[-2:], [("rom", 1), ("extras", 1)])
        self.assertEqual(mac.calls, [])


if __name__ == "__main__":
    unittest.main()
