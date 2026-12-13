"""
dpi.py
======
Import ĐẦU TIÊN (trước tkinter/pyautogui): mọi tọa độ là pixel thật trên mọi màn hình,
kể cả màn hình 125%/150% hay 2 màn hình khác DPI.
"""

import ctypes

try:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
