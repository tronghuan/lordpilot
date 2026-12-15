"""
layout.py - đồng bộ kích thước cửa sổ game: ghi lại các màn hình lúc mở app, phóng to (maximize) mọi
cửa sổ evony.exe trên màn hình nó đang đứng
  - lúc mở app, trước khi mỗi bot chạy (jobs.before_run), cửa sổ game mới mở (watch() mỗi vài giây,
    mỗi cửa sổ 1 lần - người dùng thu nhỏ lại thì thôi, tới lần chạy bot sau mới phóng to lại)
  - cửa sổ chờ bằng windows.wait_window_of_user (Quà VIP) cũng được phóng to khi hiện ra.
Tắt ở Cài đặt (game.auto_maximize).
"""

import ctypes
import logging
import threading
import time

import win32api
import win32con
import win32gui

from core import jobs, windows
from core.i18n import L

log = logging.getLogger(__name__)
SETTLE = 1.5            # chờ game vẽ lại giao diện sau khi đổi kích thước

_ctx = None
_seen = set()
_lock = threading.Lock()
_next_watch = 0.0


def enabled():
    return _ctx is None or _ctx.settings["game"].get("auto_maximize", True)


def monitors():
    """[{x, y, w, h, work: (w, h), scale %, primary}] các màn hình đang cắm."""
    out = []
    for hmon, _dc, _rect in win32api.EnumDisplayMonitors():
        info = win32api.GetMonitorInfo(hmon)
        l, t, r, b = info["Monitor"]
        wl, wt, wr, wb = info["Work"]
        dx, dy = ctypes.c_uint(), ctypes.c_uint()
        try:
            ctypes.windll.shcore.GetDpiForMonitor(int(hmon), 0, ctypes.byref(dx), ctypes.byref(dy))
            scale = round(dx.value / 96 * 100)
        except Exception:
            scale = 0
        out.append({"x": l, "y": t, "w": r - l, "h": b - t, "work": (wr - wl, wb - wt), "scale": scale,
                    "primary": bool(info.get("Flags", 0) & 1)})
    out.sort(key=lambda m: (not m["primary"], m["x"], m["y"]))
    return out


def describe():
    """Mô tả các màn hình (1 dòng / màn hình)."""
    lines = []
    for i, m in enumerate(monitors(), 1):
        lines.append(f"{i}) {m['w']}x{m['h']} {m['scale']}%" + (L(" (chính)", " (primary)") if m["primary"] else ""))
    return lines


def is_zoomed(hwnd):
    """Cửa sổ đang phóng to? (pywin32 không có win32gui.IsZoomed -> gọi thẳng user32)."""
    return bool(ctypes.windll.user32.IsZoomed(hwnd))


def maximize(gw):
    """Phóng to 1 cửa sổ game (đang thu nhỏ -> mở lại rồi phóng to). True nếu có đổi."""
    hwnd = gw.hwnd
    if not win32gui.IsWindow(hwnd):
        return False
    if is_zoomed(hwnd) and not win32gui.IsIconic(hwnd):
        return False
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    except Exception as e:
        log.warning(L(f"Không phóng to được cửa sổ game của {gw.user or '?'}: {e}",
                      f"Could not maximize {gw.user or '?'}'s game window: {e}"))
        return False
    return True


def maximize_all(reason=""):
    """Phóng to mọi cửa sổ game; có đổi -> chờ game vẽ lại. Trả về số cửa sổ đã phóng to."""
    if not enabled():
        return 0
    with _lock:
        changed = []
        for gw in windows.find_windows():
            _seen.add(gw.hwnd)
            before = (gw.width, gw.height)
            if maximize(gw):
                changed.append((gw, before))
        if changed:
            time.sleep(SETTLE)
            for gw, before in changed:
                now = windows.refresh(gw)
                size = f"{now.width}x{now.height}" if now else "?"
                log.info(L(f"Phóng to cửa sổ game {gw.user or '?'}: {before[0]}x{before[1]} -> {size}",
                           f"Maximized {gw.user or '?'}'s game window: {before[0]}x{before[1]} -> {size}")
                         + (f" ({reason})" if reason else ""))
        return len(changed)


def watch():
    """Gọi định kỳ từ UI: cửa sổ game mới (chưa thấy bao giờ) -> phóng to 1 lần."""
    global _next_watch
    if not enabled() or time.time() < _next_watch:
        return
    _next_watch = time.time() + 5
    try:
        new = [gw for gw in windows.find_windows() if gw.hwnd not in _seen and gw.width > 0]
    except Exception:
        return
    if new and not _lock.locked():
        threading.Thread(target=lambda: _maximize_new(new), daemon=True).start()


def _maximize_new(new):
    with _lock:
        for gw in new:
            _seen.add(gw.hwnd)
            if maximize(gw):
                log.info(L(f"Cửa sổ game mới của {gw.user or '?'} -> phóng to.", f"New game window of {gw.user or '?'} -> maximized."))


def _before_run(job):
    if job.name in jobs.MOUSE_JOBS or job.name == "bubble":
        maximize_all(L("trước khi chạy ", "before running ") + job.name)


def install(ctx, startup=True):
    """Gắn vào app: ghi màn hình, phóng to lúc mở (luồng nền), trước mỗi bot, khi cửa sổ game hiện ra."""
    global _ctx
    _ctx = ctx
    if _before_run not in jobs.before_run:
        jobs.before_run.append(_before_run)
    windows.on_window_ready = lambda gw: maximize(gw) and time.sleep(SETTLE) if enabled() else None
    if startup:
        def work():
            try:
                log.info(L("Màn hình: ", "Monitors: ") + "; ".join(describe()))
                for gw in windows.find_windows():
                    log.info(L(f"Cửa sổ game {gw.user or '?'}: {gw.width}x{gw.height}",
                               f"Game window {gw.user or '?'}: {gw.width}x{gw.height}")
                             + (L(" (đã phóng to)", " (maximized)") if is_zoomed(gw.hwnd) else ""))
                maximize_all(L("mở app", "app start"))
            except Exception:
                log.exception("layout")
        threading.Thread(target=work, daemon=True).start()
