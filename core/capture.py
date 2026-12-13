"""
capture.py
==========
Chụp nội dung cửa sổ game (vùng client) thành ảnh BGR.

1. PrintWindow(PW_RENDERFULLCONTENT): chụp được cả khi cửa sổ bị che, không cần focus.
2. Ảnh đen/trống (vài máy, game đang thu nhỏ...) -> chụp màn hình thật tại vị trí cửa sổ.
"""

import ctypes
import datetime as dt
import logging
import os

import cv2
import numpy as np
import win32gui
import win32ui
from PIL import ImageGrab

from core import paths

log = logging.getLogger(__name__)

PW_CLIENTONLY = 0x1
PW_RENDERFULLCONTENT = 0x2


def _print_window(hwnd, w, h):
    hdc = win32gui.GetWindowDC(hwnd)
    src = win32ui.CreateDCFromHandle(hdc)
    mem = src.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    try:
        bmp.CreateCompatibleBitmap(src, w, h)
        mem.SelectObject(bmp)
        ok = ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), PW_CLIENTONLY | PW_RENDERFULLCONTENT)
        if not ok:
            return None
        raw = bmp.GetBitmapBits(True)
        img = np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 4)
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    finally:
        win32gui.DeleteObject(bmp.GetHandle())
        mem.DeleteDC()
        src.DeleteDC()
        win32gui.ReleaseDC(hwnd, hdc)


def is_blank(img):
    return img is None or img.size == 0 or float(img.std()) < 3.0


def grab_screen(region):
    x, y, w, h = region
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


def capture(gw, allow_screen=True):
    """Ảnh client của cửa sổ game, None nếu không chụp được."""
    if gw.width <= 0 or gw.height <= 0:
        return None
    img = None
    try:
        img = _print_window(gw.hwnd, gw.width, gw.height)
    except Exception as e:
        log.debug(f"PrintWindow lỗi: {e}")
    if is_blank(img) and allow_screen and not gw.minimized:
        try:
            img = grab_screen(gw.region)
        except Exception as e:
            log.warning(f"Chụp màn hình lỗi: {e}")
            img = None
    return None if is_blank(img) else img


def save_shot(img, name):
    paths.ensure_dirs()
    path = os.path.join(paths.SHOT_DIR, f"{dt.datetime.now():%Y%m%d_%H%M%S}_{name}.png")
    cv2.imencode(".png", img)[1].tofile(path)
    return path
