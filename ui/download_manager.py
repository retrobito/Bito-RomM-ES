"""
Download queue: games, artwork/details updates, and BIOS files.

Jobs run one at a time in a background thread, so a big "download all"
doesn't overload the server or a slow external drive. Every part of the UI
(detail panel, downloads panel, game grid, BIOS screen) watches the same
manager, so they all agree on what's queued and what's running.

Each job keeps the destination it was queued for (this computer, or an SD
card): switching destination doesn't move jobs already in the queue. The
lookups the UI uses (active_rom_ids, active_job_for_rom, ...) are about the
current destination, the manager's downloader.
"""

import itertools
import threading
import time
from typing import Dict, Iterable, List, Optional

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from utils.downloader import Downloader
from i18n import tr
from ui import threads

QUEUED, RUNNING, DONE, FAILED, CANCELLED, SKIPPED = (
    "queued", "running", "done", "failed", "cancelled", "skipped")
FINISHED = {DONE, FAILED, CANCELLED, SKIPPED}

ROM, EXTRAS, BIOS = "rom", "extras", "bios"

# Progress updates are passed on at most this often (seconds)
PROGRESS_INTERVAL = 0.1

_ids = itertools.count(1)


class Job:
    """One thing to download. Only the manager changes it."""

    def __init__(self, kind: str, item: dict, title: str, platform: str,
                 platform_slug: str = "", downloader: Optional[Downloader] = None):
        self.id = next(_ids)
        self.downloader = downloader  # where it goes, and the RomM connection
        self.target_id = getattr(downloader, "target_id", "local")
        self.target_name = getattr(downloader, "target_name", "")
        self.kind = kind
        self.item = item              # RomM ROM or firmware dict
        self.title = title
        self.platform = platform      # shown to the user
        self.platform_slug = platform_slug  # BIOS jobs: where the file goes
        self.status = QUEUED
        self.stage = ""               # e.g. "Downloading", "Unpacking" (English; see STAGE_TEXT)
        self.done = 0
        self.total = 0
        self.message = ""             # result or error
        self.warning = ""
        self.size = int(item.get("fs_size_bytes") or item.get("file_size_bytes") or 0)
        self.cancel_event = threading.Event()

    @property
    def rom_id(self) -> Optional[int]:
        return self.item.get("id") if self.kind in (ROM, EXTRAS) else None

    @property
    def finished(self) -> bool:
        return self.status in FINISHED

    @property
    def percent(self) -> Optional[int]:
        return int(self.done * 100 / self.total) if self.total else None


class JobThread(QThread):
    progress = pyqtSignal(int, int)
    stage = pyqtSignal(str)
    result = pyqtSignal(str, str, str)  # status, message, warning

    def __init__(self, job: Job):
        super().__init__()
        self.downloader = job.downloader
        self.job = job

    def run(self):
        try:
            self.result.emit(*self._run())
        except Exception as e:  # never leave a job stuck as "running"
            self.result.emit(FAILED, tr("Unexpected error: {error}", error=e), "")

    def _run(self):
        job, d = self.job, self.downloader
        cancel = job.cancel_event
        on_progress = lambda a, b: self.progress.emit(a, b)

        if job.kind == BIOS:
            r = d.download_bios(job.item, job.platform_slug, on_progress, cancel)
            if r.cancelled:
                return CANCELLED, tr("Cancelled"), ""
            if not r.success:
                return FAILED, r.error or tr("Download failed"), ""
            copies = len(r.extra_paths) + 1
            message = (tr("Saved to {n} places", n=copies) if copies > 1
                       else tr("Saved to the BIOS folder"))
            return DONE, message, " ".join(r.warnings)

        entry = None
        if job.kind == ROM:
            if d.is_rom_downloaded(job.item):
                return SKIPPED, tr("Already downloaded"), ""
            r = d.download_rom(job.item, on_progress, cancel, self.stage.emit)
            if r.cancelled:
                return CANCELLED, tr("Cancelled"), ""
            if not r.success:
                return FAILED, r.error or tr("Download failed"), ""
            entry = r.path
            if not getattr(d, "saves_extras", True):
                return DONE, tr("Downloaded"), ""

        extras = d.download_extras(job.item, entry, cancel, self.stage.emit)
        if extras.cancelled:
            # The game itself is kept; only the artwork step was stopped
            return (DONE, tr("Downloaded; artwork cancelled"), "") if job.kind == ROM \
                else (CANCELLED, tr("Cancelled"), "")
        warnings = list(extras.warnings)
        if not extras.success:
            if job.kind == EXTRAS:
                return FAILED, extras.error or tr("Couldn't update"), ""
            warnings.insert(0, extras.error or tr("Artwork and details weren't saved"))
        saved = ", ".join(extras.saved)
        if job.kind == ROM:
            message = (tr("Downloaded with {what}", what=saved) if saved
                       else tr("Downloaded without artwork"))
        else:
            message = tr("Saved {what}", what=saved) if saved else tr("Nothing was saved")
        return DONE, message, " ".join(warnings)


class DownloadManager(QObject):
    jobs_added = pyqtSignal(list)       # [Job], one signal per batch
    job_changed = pyqtSignal(object)    # Job (status, stage, or progress)
    jobs_removed = pyqtSignal(list)     # [job id]
    rom_downloaded = pyqtSignal(int)    # rom id, downloaded to the current destination
    bios_finished = pyqtSignal()
    queue_finished = pyqtSignal()       # nothing left to run

    def __init__(self, downloader: Downloader):
        super().__init__()
        self.downloader = downloader
        self.jobs: List[Job] = []
        self._current: Optional[Job] = None
        self._last_progress = 0.0

    def set_downloader(self, downloader: Downloader):
        """
        Download to another destination, or use a new RomM connection (after
        Settings). Jobs already queued keep their destination, with the new connection.
        """
        self.downloader = downloader
        client = getattr(downloader, "client", None)
        for job in self.jobs:
            if job.status != QUEUED or job.downloader is None:
                continue
            if job.target_id == self.target_id:
                job.downloader = downloader
            elif client is not None and hasattr(job.downloader, "with_client"):
                job.downloader = job.downloader.with_client(client)

    @property
    def target_id(self) -> str:
        """The current destination: where new downloads go"""
        return getattr(self.downloader, "target_id", "local")

    def is_current(self, job: Job) -> bool:
        """The job is for the current destination"""
        return job.target_id == self.target_id

    def has_active_for(self, target_id: str) -> bool:
        """Jobs for a destination are queued or running"""
        return any(not j.finished and j.target_id == target_id for j in self.jobs)

    # Adding

    def _active_for(self, kind_group: str, key) -> Optional[Job]:
        for job in self.jobs:
            if job.finished or not self.is_current(job):
                continue
            if kind_group == "rom" and job.rom_id == key:
                return job
            if kind_group == "bios" and job.kind == BIOS and job.item.get("id") == key:
                return job
        return None

    def enqueue_roms(self, roms: Iterable[dict], artwork_only: bool = False,
                     downloader: Optional[Downloader] = None) -> int:
        """
        Queue games (or artwork/details updates) for the current destination,
        or downloader's. Returns how many were added.
        """
        d = downloader or self.downloader
        target = getattr(d, "target_id", "local")
        active = {j.rom_id for j in self.jobs
                  if not j.finished and j.rom_id is not None and j.target_id == target}
        added = []
        for rom in roms:
            if rom.get("id") in active:
                continue  # already queued or running
            active.add(rom.get("id"))
            added.append(Job(EXTRAS if artwork_only else ROM, rom,
                             rom.get("name") or rom.get("fs_name") or tr("Unknown"),
                             rom.get("platform_display_name") or rom.get("platform_slug") or "",
                             downloader=d))
        return self._add(added)

    def enqueue_bios(self, items: Iterable[tuple], downloader: Optional[Downloader] = None) -> int:
        """Queue BIOS files: (firmware, platform slug, platform name) tuples"""
        d = downloader or self.downloader
        target = getattr(d, "target_id", "local")
        active = {j.item.get("id") for j in self.jobs
                  if not j.finished and j.kind == BIOS and j.target_id == target}
        added = []
        for firmware, slug, platform_name in items:
            if firmware.get("id") in active:
                continue
            active.add(firmware.get("id"))
            added.append(Job(BIOS, firmware, firmware.get("file_name") or "BIOS",
                             platform_name, platform_slug=slug, downloader=d))
        return self._add(added)

    def _add(self, jobs: List[Job]) -> int:
        if jobs:
            self.jobs.extend(jobs)
            self.jobs_added.emit(jobs)
            self._start_next()
        return len(jobs)

    # Controlling

    def cancel(self, job: Job):
        if job.status == QUEUED:
            self._finish(job, CANCELLED, tr("Cancelled"), "")
        elif job.status == RUNNING:
            job.cancel_event.set()
            job.stage = "Cancelling"
            self.job_changed.emit(job)

    def cancel_all(self):
        for job in list(self.jobs):
            self.cancel(job)

    def retry_failed(self) -> int:
        """Queue failed and cancelled jobs again, each for the destination it had"""
        failed = [j for j in self.jobs if j.status in (FAILED, CANCELLED)]
        self.remove([j.id for j in failed])
        added = 0
        for target in dict.fromkeys(j.target_id for j in failed):
            jobs = [j for j in failed if j.target_id == target]
            d = jobs[0].downloader
            client = getattr(self.downloader, "client", None)
            if d is not None and client is not None and hasattr(d, "with_client"):
                d = d.with_client(client)
            roms = [j.item for j in jobs if j.kind == ROM]
            updates = [j.item for j in jobs if j.kind == EXTRAS]
            bios = [(j.item, j.platform_slug, j.platform) for j in jobs if j.kind == BIOS]
            added += (self.enqueue_roms(roms, downloader=d) +
                      self.enqueue_roms(updates, artwork_only=True, downloader=d) +
                      self.enqueue_bios(bios, downloader=d))
        return added

    def clear_finished(self):
        self.remove([j.id for j in self.jobs if j.finished])

    def remove(self, job_ids: List[int]):
        ids = {i for i in job_ids if any(j.id == i and j.finished for j in self.jobs)}
        if ids:
            self.jobs = [j for j in self.jobs if j.id not in ids]
            self.jobs_removed.emit(sorted(ids))

    # Looking up

    def active_rom_ids(self) -> set:
        """ROM ids with a job for the current destination that's queued or running"""
        return {j.rom_id for j in self.jobs
                if not j.finished and j.rom_id is not None and self.is_current(j)}

    def active_job_for_rom(self, rom_id) -> Optional[Job]:
        return self._active_for("rom", rom_id)

    def last_job_for_rom(self, rom_id) -> Optional[Job]:
        """The latest job for this game and the current destination"""
        for job in reversed(self.jobs):
            if job.rom_id == rom_id and self.is_current(job):
                return job
        return None

    def queue_position(self, job: Job) -> int:
        """1 for the next job to run"""
        waiting = [j for j in self.jobs if j.status == QUEUED]
        return waiting.index(job) + 1 if job in waiting else 0

    def has_active(self) -> bool:
        return any(not j.finished for j in self.jobs)

    def counts(self) -> Dict[str, int]:
        result = {s: 0 for s in (QUEUED, RUNNING, DONE, FAILED, CANCELLED, SKIPPED)}
        for job in self.jobs:
            result[job.status] += 1
        return result

    # Running

    def _start_next(self):
        if self._current is not None:
            return
        job = next((j for j in self.jobs if j.status == QUEUED), None)
        if job is None:
            self.queue_finished.emit()
            return
        self._current = job
        job.status = RUNNING
        job.stage = "Starting"
        self.job_changed.emit(job)

        if job.downloader is None:
            job.downloader = self.downloader
        thread = JobThread(job)
        thread.progress.connect(lambda a, b, job=job: self._on_progress(job, a, b))
        thread.stage.connect(lambda s, job=job: self._on_stage(job, s))
        thread.result.connect(lambda st, msg, warn, job=job: self._on_result(job, st, msg, warn))
        threads.start(thread)

    def _on_progress(self, job: Job, done: int, total: int):
        job.done, job.total = done, total
        now = time.monotonic()
        if now - self._last_progress >= PROGRESS_INTERVAL or (total and done >= total):
            self._last_progress = now
            self.job_changed.emit(job)

    def _on_stage(self, job: Job, stage: str):
        if job.cancel_event.is_set():
            return
        job.stage = stage
        job.done = job.total = 0
        self.job_changed.emit(job)

    def _on_result(self, job: Job, status: str, message: str, warning: str):
        self._current = None
        self._finish(job, status, message, warning)
        self._start_next()

    def _finish(self, job: Job, status: str, message: str, warning: str):
        job.status, job.message, job.warning = status, message, warning
        job.stage = ""
        self.job_changed.emit(job)
        if status == DONE and job.kind == ROM and self.is_current(job):
            self.rom_downloaded.emit(job.rom_id)
        if job.kind == BIOS:
            self.bios_finished.emit()

    def shutdown(self, timeout_ms: int = 5000):
        """Cancel everything (used when the app quits)"""
        self.cancel_all()
        threads.wait_all(timeout_ms)
