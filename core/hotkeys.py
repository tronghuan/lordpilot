"""
hotkeys.py
==========
Phím tắt toàn cục (bấm khi đang ở trong game): đọc trạng thái phím bằng GetAsyncKeyState,
không cần quyền admin, không chặn phím của game.
"""

import threading
import time

import win32api
import win32con

KEYS = {f"F{i}": getattr(win32con, f"VK_F{i}") for i in range(1, 13)}
KEYS.update({"Pause": win32con.VK_PAUSE, "ScrollLock": win32con.VK_SCROLL, "End": win32con.VK_END})
KEY_NAMES = list(KEYS)


class HotkeyWatcher:
    """Gọi callback(tên phím) khi 1 phím trong `keys` được nhấn. Chạy luồng nền."""

    def __init__(self, callback):
        self.callback = callback
        self.keys = []
        self._stop = threading.Event()
        self._thread = None

    def set_keys(self, keys):
        self.keys = [k for k in keys if k in KEYS]

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="hotkeys")
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        down = set()
        for k in KEYS:
            win32api.GetAsyncKeyState(KEYS[k])     # xoá trạng thái "đã nhấn" cũ
        while not self._stop.is_set():
            for k in list(self.keys):
                pressed = bool(win32api.GetAsyncKeyState(KEYS[k]) & 0x8000)
                if pressed and k not in down:
                    down.add(k)
                    try:
                        self.callback(k)
                    except Exception:
                        pass
                elif not pressed:
                    down.discard(k)
            time.sleep(0.03)
