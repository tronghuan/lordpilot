"""
input.py
========
Điều khiển chuột / bàn phím thật cho cửa sổ game (không cần pyautogui).

Game đọc vị trí chuột thật, nên mọi click: đưa cửa sổ lên trước -> đặt con trỏ ->
nhấn/nhả chuột (SendInput). Cửa sổ không lên trước được (Windows chặn) -> gửi click
bằng window message tới đúng cửa sổ (vẫn ăn với game).
Tọa độ là tọa độ màn hình THẬT (app bật per-monitor DPI v2 ở core/dpi.py).
"""

import logging
import time

import win32api
import win32con
import win32gui

from core import windows

log = logging.getLogger(__name__)

KEY_CODES = {"esc": win32con.VK_ESCAPE, "enter": win32con.VK_RETURN, "tab": win32con.VK_TAB,
             "backspace": win32con.VK_BACK, "space": win32con.VK_SPACE, "delete": win32con.VK_DELETE}
CLICK_HOLD = 0.06


def _vk(key):
    key = key.lower()
    if key in KEY_CODES:
        return KEY_CODES[key]
    if len(key) == 1 and key.isalnum():
        return ord(key.upper())
    if key.startswith("f") and key[1:].isdigit():
        return getattr(win32con, f"VK_F{int(key[1:])}")
    raise ValueError(f"phím không hỗ trợ: {key}")


def inside(gw, x, y):
    return gw.left <= x < gw.left + gw.width and gw.top <= y < gw.top + gw.height


def move(x, y):
    win32api.SetCursorPos((int(x), int(y)))


def _post_click(gw, x, y):
    cx, cy = int(x - gw.left), int(y - gw.top)
    lp = (cy & 0xFFFF) << 16 | (cx & 0xFFFF)
    win32gui.PostMessage(gw.hwnd, win32con.WM_MOUSEMOVE, 0, lp)
    time.sleep(0.03)
    win32gui.PostMessage(gw.hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, lp)
    time.sleep(CLICK_HOLD)
    win32gui.PostMessage(gw.hwnd, win32con.WM_LBUTTONUP, 0, lp)


def click(gw, x, y, move_time=0.15):
    """Click trái tại (x, y) màn hình, chỉ khi điểm nằm trong cửa sổ game. True nếu đã click."""
    if not inside(gw, x, y):
        log.warning(f"Điểm click ({x}, {y}) nằm ngoài cửa sổ game -> bỏ qua.")
        return False
    windows.activate(gw)
    # rê chuột tới (game Unity cần thấy chuột di chuyển trước khi nhấn)
    sx, sy = win32api.GetCursorPos()
    steps = max(1, int(move_time / 0.02))
    for i in range(1, steps + 1):
        move(sx + (x - sx) * i / steps, sy + (y - sy) * i / steps)
        time.sleep(0.02)
    time.sleep(0.1)
    if win32gui.GetForegroundWindow() == gw.hwnd:
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(CLICK_HOLD)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    else:
        _post_click(gw, x, y)
    return True


def press(gw, key):
    """Nhấn 1 phím (vd 'esc', 'm') trên cửa sổ game."""
    windows.activate(gw)
    vk = _vk(key)
    win32api.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP, 0)


def type_text(gw, text, interval=0.05):
    """Gõ chữ số / chữ cái không dấu (đủ cho ô tọa độ)."""
    windows.activate(gw)
    for ch in str(text):
        vk = _vk(ch)
        win32api.keybd_event(vk, 0, 0, 0)
        time.sleep(0.02)
        win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP, 0)
        time.sleep(interval)


def drag(gw, start, end, seconds=0.5, hold=0.3):
    """Kéo chuột trái từ start tới end (tọa độ màn hình) - cuộn danh sách trong game."""
    windows.activate(gw)
    move(*start)
    time.sleep(0.1)
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    steps = max(1, int(seconds / 0.02))
    for i in range(1, steps + 1):
        move(start[0] + (end[0] - start[0]) * i / steps, start[1] + (end[1] - start[1]) * i / steps)
        time.sleep(0.02)
    time.sleep(hold)                 # giữ lại cho danh sách không trôi theo quán tính
    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


BUTTONS = {"left": (win32con.MOUSEEVENTF_LEFTDOWN, win32con.MOUSEEVENTF_LEFTUP),
           "right": (win32con.MOUSEEVENTF_RIGHTDOWN, win32con.MOUSEEVENTF_RIGHTUP),
           "middle": (win32con.MOUSEEVENTF_MIDDLEDOWN, win32con.MOUSEEVENTF_MIDDLEUP)}


def click_screen(x, y, button="left", hold=CLICK_HOLD):
    """Click tại tọa độ màn hình (không gắn cửa sổ nào) - Click Maker chế độ "màn hình"."""
    down, up = BUTTONS.get(button, BUTTONS["left"])
    move(x, y)
    time.sleep(0.03)
    win32api.mouse_event(down, 0, 0, 0, 0)
    time.sleep(hold)
    win32api.mouse_event(up, 0, 0, 0, 0)


def cursor():
    return win32api.GetCursorPos()
