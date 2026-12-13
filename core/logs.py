"""
logs.py
=======
Ghi log ra DATA/logs/lordpilot.log (xoay vòng 5 file x 2 MB) và đẩy từng dòng lên UI.
"""

import logging
import logging.handlers
import os
import queue
import sys
import threading

from core import paths

ui_queue = queue.Queue(maxsize=5000)     # (levelno, dòng đã định dạng) cho tab Nhật ký


class _QueueHandler(logging.Handler):
    def emit(self, record):
        try:
            ui_queue.put_nowait((record.levelno, self.format(record)))
        except queue.Full:
            pass


def setup():
    paths.ensure_dirs()
    root = logging.getLogger()
    if getattr(root, "_lordpilot", False):
        return
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.handlers.RotatingFileHandler(os.path.join(paths.LOG_DIR, "lordpilot.log"),
                                              maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    qh = _QueueHandler()
    qh.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))
    root.addHandler(qh)
    if sys.stderr is not None:
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
    root._lordpilot = True

    def _thread_exc(args):
        logging.getLogger("thread").error("Lỗi luồng nền", exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    threading.excepthook = _thread_exc


_collectors = {}


def collect(logger_name, maxlen=800):
    """deque (levelno, dòng) các log của 1 tính năng - cho khung log trên trang tính năng đó."""
    import collections
    if logger_name not in _collectors:
        dq = collections.deque(maxlen=maxlen)

        class _H(logging.Handler):
            def emit(self, record):
                dq.append((record.levelno, self.format(record)))

        h = _H()
        h.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))
        logging.getLogger(logger_name).addHandler(h)
        _collectors[logger_name] = dq
    return _collectors[logger_name]
