"""
Keep background QThreads alive until they finish.

If the last Python reference to a running QThread goes away (e.g. a variable
is reassigned when the user clicks again), Qt aborts the whole app with
"QThread: Destroyed while thread is still running". Starting threads through
start() holds a reference until the thread has really finished.

Threads started this way must not define their own signal called `finished`,
which would hide QThread.finished.
"""

import time
from typing import Set

from PyQt6.QtCore import QThread

_running: Set[QThread] = set()


def start(thread: QThread) -> QThread:
    _running.add(thread)

    def _done():
        thread.wait()  # finished is emitted just before run() fully returns
        _running.discard(thread)

    thread.finished.connect(_done)
    thread.start()
    return thread


def wait_all(timeout_ms: int = 5000) -> None:
    """Give running threads up to timeout_ms in total to finish (call before quitting)"""
    deadline = time.monotonic() + timeout_ms / 1000
    for thread in list(_running):
        remaining = int((deadline - time.monotonic()) * 1000)
        if remaining <= 0:
            break
        thread.wait(remaining)
