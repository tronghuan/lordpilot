"""
common.py
=========
Session = 1 cửa sổ game cho các tính năng đơn giản (Viking, Quà VIP, Rally, Chào Mỹ Nhân):
chụp ảnh (PrintWindow), tìm ảnh mẫu qua Vision (mọi tỉ lệ, ngôn ngữ game), click / phím / kéo
bằng chuột thật, nghỉ có kiểm tra cờ dừng của Job (F12 / nút Dừng).
"""

import datetime as dt
import logging
import os
import time

from core import capture, input as inp, matcher, paths, rescue, windows
from core.i18n import L


class Stopped(Exception):
    """Người dùng dừng việc đang chạy."""


class WindowGone(Exception):
    """Cửa sổ game đã đóng."""


class Tagged(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        return f"[{self.extra}] {msg}", kwargs


def game_label(gw):
    """Tên hiển thị của 1 cửa sổ game: user Windows chạy nó."""
    return gw.user or windows.current_user()


class Session:
    def __init__(self, ctx, feature, gw, job=None, log=None, thresh=0.85):
        self.ctx = ctx
        self.vision = ctx.vision
        self.feature = feature
        self.gw = gw
        self.job = job
        self.thresh = thresh                # ngưỡng mặc định
        self.log = Tagged(log or logging.getLogger(feature), game_label(gw))

    # ------------------------------------------------------------------ dừng / chờ
    def check(self):
        if self.job is not None and self.job.stopped:
            raise Stopped()

    def sleep(self, seconds):
        if self.job is not None:
            if self.job.wait(seconds):
                raise Stopped()
        else:
            time.sleep(seconds)

    # ------------------------------------------------------------------ cửa sổ / ảnh
    def refresh(self):
        gw = windows.refresh(self.gw)
        if gw is None:
            raise WindowGone()
        if gw.minimized:
            gw = windows.restore(gw)
        self.gw = gw
        return gw

    def shot(self):
        self.check()
        self.refresh()
        img = capture.capture(self.gw)
        if img is None:
            windows.activate(self.gw)
            time.sleep(0.3)
            img = capture.capture(self.gw)
        if img is None:
            raise WindowGone()
        return img

    @property
    def scale(self):
        """Tỉ lệ giao diện so với cửa sổ chuẩn (cao 991 px)."""
        return self.vision.base_scale(self.gw, self.gw.height)

    def has(self, name):
        return bool(self.vision.images(self.feature, name))

    def match(self, name, thresh=None, screen=None):
        """(Match đạt ngưỡng hoặc None, độ khớp tốt nhất, ảnh chụp)."""
        thresh = self.thresh if thresh is None else thresh
        screen = self.shot() if screen is None else screen
        m = self.vision.find(self.gw, screen, self.feature, name, thresh)
        best = m.score if m else 0.0
        return (m if m and m.score >= thresh else None), best, screen

    def find(self, name, thresh=None, attempts=1, delay=0.8, screen=None, what=None, quiet=True):
        """Tọa độ MÀN HÌNH của ảnh mẫu, None nếu không thấy (thử `attempts` lần)."""
        thresh = self.thresh if thresh is None else thresh
        best = 0.0
        for i in range(attempts):
            m, score, _ = self.match(name, thresh, screen if i == 0 else None)
            best = max(best, score)
            if m:
                return self.vision.to_screen(self.gw, m)
            if i + 1 < attempts:
                self.sleep(delay)
        # không khớp ở tỉ lệ đã học -> dò lại tỉ lệ / đọc chữ + màu nút (core/rescue.py, tối đa 1 lần / 2 phút)
        pos, _m = rescue.find(self.vision, self.gw, self.shot, self.feature, name, thresh, self.log)
        if pos:
            return self.to_screen(pos)
        if not quiet:
            self.log.warning(L(f"Không thấy {what or name} (khớp cao nhất {best:.2f}, cần {thresh}).",
                               f"{what or name} not found (best {best:.2f}, need {thresh})."))
        return None

    def find_all(self, name, thresh=None, screen=None):
        """Mọi chỗ khớp của ảnh mẫu (Match, tọa độ trong ảnh chụp), trên -> dưới."""
        thresh = self.thresh if thresh is None else thresh
        screen = self.shot() if screen is None else screen
        m = self.vision.find(self.gw, screen, self.feature, name, thresh)
        if m is None or m.score < thresh:
            return []
        imgs = [img for img, _ref in self.vision.images(self.feature, name)]
        return matcher.find_all(screen, imgs, thresh, m.scale)

    def to_screen(self, pos):
        """Tọa độ trong ảnh chụp -> tọa độ màn hình."""
        return self.gw.left + int(pos[0]), self.gw.top + int(pos[1])

    # ------------------------------------------------------------------ thao tác
    def click(self, pos, what, wait=0.8):
        self.check()
        self.log.info(f"  click -> {what} {pos}")
        inp.click(self.gw, pos[0], pos[1])
        self.sleep(wait)

    def press(self, key, why="", wait=0.8):
        self.check()
        self.log.info(L("  phím ", "  key ") + key.upper() + (f" - {why}" if why else ""))
        inp.press(self.gw, key)
        self.sleep(wait)

    def drag(self, frac_from, frac_to):
        """Kéo chuột giữa 2 điểm tính theo tỉ lệ (0..1) của vùng client."""
        self.check()
        g = self.gw
        a = (int(g.left + frac_from[0] * g.width), int(g.top + frac_from[1] * g.height))
        b = (int(g.left + frac_to[0] * g.width), int(g.top + frac_to[1] * g.height))
        inp.drag(g, a, b)

    def save_debug(self, name, screen=None):
        """Lưu ảnh chụp vào DATA/screenshots để xem lại khi lỗi."""
        try:
            img = screen if screen is not None else self.shot()
            path = capture.save_shot(img, f"{self.feature}_{game_label(self.gw)}_{name}")
            self.log.info(L("  Đã lưu ảnh chụp: ", "  Screenshot saved: ") + path)
            return path
        except (Stopped, WindowGone):
            raise
        except Exception as e:
            self.log.warning(f"save_debug: {e}")
            return None


def history_dir(feature):
    d = os.path.join(paths.DATA_DIR, feature, "history")
    os.makedirs(d, exist_ok=True)
    return d


def today():
    return dt.date.today().isoformat()
