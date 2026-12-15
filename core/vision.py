"""
vision.py
=========
Tìm ảnh mẫu trên 1 cửa sổ game: ghép Library (file theo ngôn ngữ) + matcher (nhiều tỉ lệ)
+ ScaleBook (nhớ tỉ lệ từng cửa sổ). Mọi tính năng dùng Vision, không gọi matcher trực tiếp.
"""

import logging

from core import capture, matcher, telemetry
from core.matcher import Match

log = logging.getLogger(__name__)

DEFAULT_REF_H = 991      # chiều cao client lúc chụp phần lớn ảnh mẫu đi kèm (laptop 1920x991)
LEARN_MIN = 0.75         # chỉ học tỉ lệ từ lần khớp chắc chắn (ngưỡng thấp như Step1 dễ khớp nhầm tỉ lệ)


class Vision:
    def __init__(self, library, game_lang_getter):
        self.lib = library
        self.book = matcher.ScaleBook()
        self._lang = game_lang_getter      # hàm trả về "vi"/"en" (ngôn ngữ game hiện tại)

    def images(self, feature, name, lang=None):
        """[(ảnh BGR, ref_h)] của ảnh mẫu."""
        out = []
        for f in self.lib.files(feature, name, lang or self._lang()):
            img = matcher.read_image(f.path)
            if img is not None:
                out.append((img, f.ref[1] if f.ref else None))
        return out

    def find(self, gw, screen, feature, name, thresh, lang=None, sweep="auto"):
        """
        Match tốt nhất của ảnh mẫu trên ảnh chụp `screen` của cửa sổ `gw` (kể cả dưới ngưỡng),
        None nếu không có ảnh mẫu. Khớp >= thresh -> nhớ tỉ lệ cho cửa sổ này.

        sweep="auto": cửa sổ đã biết hệ số k (đã khớp 1 ảnh bất kỳ) -> chỉ thử tỉ lệ đoán,
        ảnh không có trên màn hình thì trả lời ngay (~0.1 s). Chưa biết k -> dò quanh tỉ lệ
        đoán theo chiều cao cửa sổ (±35%); ảnh không rõ ref -> dò toàn dải.
        sweep=True: luôn dò toàn dải; False: không dò.
        """
        imgs = self.images(feature, name, lang)
        if not imgs or screen is None:
            return None
        key = f"{feature}/{name}"
        client_h = screen.shape[0]
        guesses = []
        for _img, ref_h in imgs:
            for g in self.book.guesses(gw.hwnd, key, client_h, ref_h):
                if g not in guesses:
                    guesses.append(g)
        refs = [r for _i, r in imgs if r]
        if not refs:
            # ảnh không rõ kích thước lúc chụp: coi như chụp ở cửa sổ chuẩn (đúng với đa số ảnh đi kèm)
            for g in self.book.guesses(gw.hwnd, "", client_h, DEFAULT_REF_H):
                if g not in guesses:
                    guesses.append(g)
        lo, hi = matcher.SCALE_MIN, matcher.SCALE_MAX
        if sweep == "auto":
            known = self.book.factor(gw.hwnd) is not None or self.book.has_direct(gw.hwnd, key)
            sweep = not (known and guesses)
            if sweep and refs and len(refs) == len(imgs):
                lo = min(client_h / r for r in refs) * 0.65
                hi = max(client_h / r for r in refs) * 1.35
        m = matcher.find(screen, [i for i, _ in imgs], thresh, guesses, bool(sweep), lo, hi)
        if m and m.score >= max(thresh, LEARN_MIN):
            self.book.learn(gw.hwnd, key, m.scale, client_h, imgs[m.index][1])
        telemetry.template_result(feature, name, lang or self._lang(), m.score if m else None, thresh)
        return m

    def base_scale(self, gw, client_h, ref_h=None):
        """Tỉ lệ đoán của ảnh chụp ở cửa sổ cao ref_h trên cửa sổ này (k đã học, chưa có thì 1)."""
        k = self.book.factor(gw.hwnd) or 1.0
        return k * client_h / (ref_h or DEFAULT_REF_H)

    def locate(self, gw, feature, name, thresh, lang=None):
        """Chụp cửa sổ rồi tìm; trả về (Match hoặc None, ảnh chụp)."""
        screen = capture.capture(gw)
        m = self.find(gw, screen, feature, name, thresh, lang)
        return (m if m and m.score >= thresh else None), screen

    @staticmethod
    def to_screen(gw, m: Match):
        """Tâm của Match -> tọa độ màn hình để click."""
        cx, cy = m.center
        return gw.left + cx, gw.top + cy
