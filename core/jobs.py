"""
jobs.py
=======
Việc đang chạy của các tính năng (bot săn boss, mở game hàng loạt...).
Phím dừng khẩn cấp và nút Thoát gọi stop_all(); mỗi tính năng tự kiểm tra cờ dừng.
"""

import logging
import threading
import time

log = logging.getLogger(__name__)


class Job:
    """1 việc chạy ở luồng nền. Hàm chạy nhận chính Job để kiểm tra .stopped / chờ .wait()."""

    def __init__(self, name, fn):
        self.name = name
        self._fn = fn
        self._stop = threading.Event()
        self.thread = None
        self.error = None
        self.started = time.time()

    @property
    def stopped(self):
        return self._stop.is_set()

    @property
    def alive(self):
        return self.thread is not None and self.thread.is_alive()

    def wait(self, seconds):
        """Ngủ tối đa `seconds`; True nếu bị yêu cầu dừng."""
        return self._stop.wait(seconds)

    def stop(self):
        self._stop.set()

    def _run(self):
        try:
            for fn in list(before_run):
                try:
                    fn(self)
                except Exception:
                    log.exception(f"before_run {self.name}")
            self._fn(self)
        except Exception as e:
            self.error = e
            log.exception(f"{self.name} lỗi")
        finally:
            _remove(self)
            _emit("end", self)


# các việc dùng chuột / bàn phím thật -> không chạy 2 việc cùng lúc
MOUSE_JOBS = {"boss_hunt", "viking", "daily_vip", "rallies", "greet", "tavern", "black_market", "clicker"}

_jobs = []
_lock = threading.Lock()
listeners = []          # fn(event "start" / "end", job) - báo cáo Telegram (core/report.py)
before_run = []         # fn(job) chạy trong luồng của việc, trước hàm chính (core/layout.py: phóng to cửa sổ game)


def _emit(event, job):
    for fn in list(listeners):
        try:
            fn(event, job)
        except Exception:
            log.exception(f"listener {event} {job.name}")


def start(name, fn):
    job = Job(name, fn)
    with _lock:
        _jobs.append(job)
    _emit("start", job)
    job.thread = threading.Thread(target=job._run, daemon=True, name=name)
    job.thread.start()
    return job


def _remove(job):
    with _lock:
        if job in _jobs:
            _jobs.remove(job)


def running(name=None):
    with _lock:
        return [j for j in _jobs if name is None or j.name == name]


def stop_all():
    with _lock:
        jobs = list(_jobs)
    for j in jobs:
        j.stop()
    return len(jobs)


def mouse_conflict(name):
    """Tên việc dùng chuột khác đang chạy (None nếu không có)."""
    for j in running():
        if j.name != name and j.name in MOUSE_JOBS:
            return j.name
    return None
