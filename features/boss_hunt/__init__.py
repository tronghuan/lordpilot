"""
Săn boss. Store / Engine giữ ở đây (không nằm trong trang UI) để bot vẫn chạy khi người dùng
chuyển trang hoặc đổi ngôn ngữ (cửa sổ dựng lại).
"""

import collections
import logging

from core import jobs

JOB_NAME = "boss_hunt"
LOG_LINES = collections.deque(maxlen=800)     # (levelno, dòng) log của bot cho tab Chạy
_store = None
current = None              # Engine đang chạy (để UI đọc trạng thái)


class _Collect(logging.Handler):
    def emit(self, record):
        LOG_LINES.append((record.levelno, self.format(record)))


_handler = _Collect()
_handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))
logging.getLogger("boss_hunt").addHandler(_handler)


def get_store(ctx):
    global _store
    if _store is None:
        from features.boss_hunt.store import Store
        _store = Store(ctx)
    return _store


def running():
    return bool(jobs.running(JOB_NAME))


def start(ctx):
    """Chạy bot ở luồng nền. Trả về Job, hoặc None nếu đang chạy rồi."""
    global current
    if running():
        return None
    from features.boss_hunt.engine import Engine
    current = Engine(ctx, get_store(ctx))
    return jobs.start(JOB_NAME, current.run)


def stop():
    for j in jobs.running(JOB_NAME):
        j.stop()
