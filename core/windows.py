"""
windows.py
==========
Tìm cửa sổ game đang mở (của MỌI user Windows), đưa cửa sổ lên trước, mở game.

Nhiều tài khoản = nhiều evony.exe, mỗi cái chạy dưới 1 user Windows khác nhau.
psutil không đọc được chủ tiến trình của user khác -> dùng WTS API.

Tọa độ là tọa độ màn hình ảo: màn hình chính bắt đầu ở (0, 0), màn hình nằm bên
trái có X âm. Vùng client = nội dung game (không gồm thanh tiêu đề).
"""

import ctypes
import logging
import os
import subprocess
import time
from dataclasses import dataclass

import win32api
import win32con
import win32gui
import win32process
import win32security
import win32ts

log = logging.getLogger(__name__)

GAME_PROCESS = "evony.exe"
on_window_ready = None      # fn(gw) khi wait_window_of_user thấy cửa sổ đã ổn định (core/layout: phóng to)


@dataclass
class GameProcess:
    pid: int
    user: str          # tên user Windows chạy game ("" nếu không đọc được)


@dataclass
class GameWindow:
    hwnd: int
    pid: int
    user: str
    title: str
    left: int
    top: int
    width: int
    height: int
    monitor: str       # tên thiết bị màn hình, vd \\.\DISPLAY1
    dpi_scale: float   # 1.0 = 100%, 1.25 = 125%...
    minimized: bool = False

    @property
    def region(self):
        return (self.left, self.top, self.width, self.height)

    @property
    def size(self):
        return (self.width, self.height)


def current_user():
    return win32api.GetUserName()


def game_processes(process_name=GAME_PROCESS):
    out = []
    name = process_name.lower()
    for _session, pid, pname, sid in win32ts.WTSEnumerateProcesses(win32ts.WTS_CURRENT_SERVER_HANDLE, 1, 0):
        if (pname or "").lower() != name:
            continue
        try:
            user = win32security.LookupAccountSid(None, sid)[0] if sid else ""
        except win32security.error:
            user = ""
        out.append(GameProcess(pid, user))
    return out


def _dpi_scale(hwnd):
    try:
        return ctypes.windll.user32.GetDpiForWindow(hwnd) / 96.0
    except Exception:
        return 1.0


def window_info(hwnd, pid=0, user=""):
    """GameWindow theo trạng thái hiện tại của hwnd, None nếu cửa sổ đã đóng."""
    if not win32gui.IsWindow(hwnd):
        return None
    minimized = bool(win32gui.IsIconic(hwnd))
    _, _, w, h = win32gui.GetClientRect(hwnd)
    left, top = win32gui.ClientToScreen(hwnd, (0, 0))
    try:
        mon = win32api.GetMonitorInfo(win32api.MonitorFromWindow(hwnd, win32con.MONITOR_DEFAULTTONEAREST))["Device"]
    except Exception:
        mon = ""
    if not pid:
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    return GameWindow(hwnd, pid, user, win32gui.GetWindowText(hwnd), left, top, w, h, mon,
                      _dpi_scale(hwnd), minimized)


def find_windows(process_name=GAME_PROCESS):
    """Mỗi tiến trình game -> 1 cửa sổ chính (cửa sổ lớn nhất), sắp theo user."""
    procs = {p.pid: p for p in game_processes(process_name)}
    if not procs:
        return []
    best = {}

    def _cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowText(hwnd):
            return
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        if pid not in procs:
            return
        l, t, r, b = win32gui.GetWindowPlacement(hwnd)[4]   # đúng cả khi đang thu nhỏ
        area = (r - l) * (b - t)
        if area > best.get(pid, (0, 0))[0]:
            best[pid] = (area, hwnd)

    win32gui.EnumWindows(_cb, None)
    out = []
    for pid, (_, hwnd) in best.items():
        info = window_info(hwnd, pid, procs[pid].user)
        if info:
            out.append(info)
    return sorted(out, key=lambda w: (w.user.lower(), w.pid))


def find_window_of_user(user, process_name=GAME_PROCESS):
    user = (user or current_user()).lower()
    for w in find_windows(process_name):
        if w.user.lower() == user:
            return w
    return None


def refresh(gw):
    """Đọc lại vị trí/kích thước (người dùng có thể đã kéo cửa sổ)."""
    return window_info(gw.hwnd, gw.pid, gw.user)


def restore(gw):
    if win32gui.IsIconic(gw.hwnd):
        win32gui.ShowWindow(gw.hwnd, win32con.SW_RESTORE)
        time.sleep(0.5)
    return refresh(gw)


def activate(gw):
    """
    Đưa cửa sổ game lên trước để nhận click chuột thật.
    Windows chặn SetForegroundWindow từ tiến trình nền -> nhấn Alt giả để mở khóa.
    """
    hwnd = gw.hwnd
    if win32gui.GetForegroundWindow() == hwnd and not win32gui.IsIconic(hwnd):
        return True
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
        win32gui.SetForegroundWindow(hwnd)
        win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
        win32gui.BringWindowToTop(hwnd)
        time.sleep(0.25)
        return True
    except Exception as e:
        log.warning(f"Không đưa được cửa sổ game lên trước: {e}")
        return False


def launch_for_current_user(install):
    """Mở game cho user Windows hiện tại. Ưu tiên launcher (tự cập nhật game)."""
    exe = install.launcher or install.exe
    try:
        subprocess.Popen([exe], cwd=os.path.dirname(exe), close_fds=True)
    except OSError as e:
        if getattr(e, "winerror", 0) != 740:     # 740 = cần quyền admin -> để Windows hỏi UAC
            raise
        os.startfile(exe)
    return exe


def terminate(pid):
    """Buộc tắt tiến trình (được cả game của user Windows khác). True nếu đã tắt."""
    PROCESS_TERMINATE, SYNCHRONIZE = 0x0001, 0x00100000
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, False, int(pid))
    if not h:
        return False
    try:
        ok = bool(k32.TerminateProcess(h, 0))
        k32.WaitForSingleObject(h, 5000)
        return ok
    finally:
        k32.CloseHandle(h)


def close_game(gw, timeout=10):
    """Đóng game lịch sự (WM_CLOSE), quá timeout giây vẫn chạy thì buộc tắt."""
    try:
        win32gui.PostMessage(gw.hwnd, win32con.WM_CLOSE, 0, 0)
    except Exception:
        pass
    end = time.time() + timeout
    while time.time() < end:
        if not any(p.pid == gw.pid for p in game_processes()):
            return True
        time.sleep(0.5)
    return terminate(gw.pid)


def wait_window_of_user(user, timeout=120, settle=5, stop=None):
    """
    Chờ cửa sổ game của user hiện ra và giữ nguyên kích thước `settle` giây (đã qua màn chờ).
    stop: hàm trả True để dừng sớm. Trả về GameWindow hoặc None.
    """
    end = time.time() + timeout
    last, since = None, 0.0
    while time.time() < end and not (stop and stop()):
        gw = find_window_of_user(user)
        if gw is not None and gw.width > 0:
            if gw.size != last:
                last, since = gw.size, time.time()
            elif time.time() - since >= settle:
                if on_window_ready is not None:
                    try:
                        on_window_ready(gw)
                    except Exception:
                        pass
                    gw = refresh(gw) or gw
                return gw
        time.sleep(1)
    return None
