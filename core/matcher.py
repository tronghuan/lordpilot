"""
matcher.py
==========
Tìm ảnh mẫu trên ảnh chụp game, ở MỌI tỉ lệ giao diện.

Giao diện game phóng to/thu nhỏ theo kích thước cửa sổ (đo được: chiều cao client
991 -> 1369 thì nút to ~1.38 lần). Ảnh mẫu chụp ở cửa sổ cao ref_h thì trên cửa sổ
cao H nên khớp ở tỉ lệ ≈ k * H / ref_h, k ≈ 1 (k học được cho từng cửa sổ, xem ScaleBook).

Thứ tự thử: tỉ lệ đã học cho ảnh này -> tỉ lệ đoán từ k -> dò toàn dải 0.35-2.0
(thô ở 1/2 kích thước ảnh xám, rồi tinh chỉnh từng 1% quanh chỗ tốt nhất).
"""

import logging
import os
import threading
from dataclasses import dataclass

import cv2
import numpy as np

log = logging.getLogger(__name__)

SCALE_MIN, SCALE_MAX = 0.35, 2.0

_img_cache = {}
_cache_lock = threading.Lock()


def read_image(path):
    """Ảnh BGR (cache theo thời điểm sửa file); đọc được đường dẫn có dấu. None nếu lỗi."""
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    with _cache_lock:
        hit = _img_cache.get(path)
        if hit and hit[0] == mtime:
            return hit[1]
    try:
        img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        img = None
    with _cache_lock:
        _img_cache[path] = (mtime, img)
    return img


def write_image(path, img):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise OSError("encode png lỗi")
    buf.tofile(path)


def scale_image(img, s):
    if abs(s - 1.0) < 1e-3:
        return img
    interp = cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC
    return cv2.resize(img, (max(1, round(img.shape[1] * s)), max(1, round(img.shape[0] * s))),
                      interpolation=interp)


def gray(img):
    return img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def match_at(screen, tpl):
    """(độ khớp, (x, y) góc trên-trái). Ảnh mẫu to hơn ảnh chụp -> 0."""
    if tpl is None or tpl.shape[0] > screen.shape[0] or tpl.shape[1] > screen.shape[1] or min(tpl.shape[:2]) < 4:
        return 0.0, None
    _, val, _, loc = cv2.minMaxLoc(cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED))
    return float(val), loc


@dataclass
class Match:
    score: float
    x: int            # góc trên-trái trong ảnh chụp
    y: int
    w: int
    h: int
    scale: float
    index: int = 0    # ảnh thứ mấy trong danh sách ảnh mẫu

    @property
    def center(self):
        return (self.x + self.w // 2, self.y + self.h // 2)


def _best_at(screen, bases, s):
    best = None
    for i, b in enumerate(bases):
        t = scale_image(b, s)
        val, loc = match_at(screen, t)
        if loc is not None and (best is None or val > best.score):
            best = Match(val, loc[0], loc[1], t.shape[1], t.shape[0], s, i)
    return best


def _sweep(screen, bases, lo=SCALE_MIN, hi=SCALE_MAX):
    """Dò toàn dải tỉ lệ: thô (1/2 kích thước, xám, bước 5%) rồi mịn (bước 1%) quanh chỗ tốt nhất."""
    small = gray(cv2.resize(screen, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
    coarse = (0.0, None, None)
    s = lo
    while s <= hi + 1e-6:
        for b in bases:
            t = scale_image(gray(b), s * 0.5)
            val, loc = match_at(small, t)
            if loc is not None and val > coarse[0]:
                coarse = (val, round(s, 2), loc)
        s += 0.05
    if coarse[1] is None:
        return None
    _, s0, (lx, ly) = coarse
    bh = max(b.shape[0] for b in bases) * (s0 + 0.06)
    bw = max(b.shape[1] for b in bases) * (s0 + 0.06)
    x0, y0 = max(0, int(lx * 2 - 0.3 * bw - 12)), max(0, int(ly * 2 - 0.3 * bh - 12))
    area = screen[y0:int(ly * 2 + 1.3 * bh + 12), x0:int(lx * 2 + 1.3 * bw + 12)]
    best = None
    for i in range(-5, 6):
        sc = round(s0 + i * 0.01, 3)
        if not lo - 0.05 <= sc <= hi + 0.05:
            continue
        m = _best_at(area, bases, sc)
        if m and (best is None or m.score > best.score):
            best = Match(m.score, x0 + m.x, y0 + m.y, m.w, m.h, m.scale, m.index)
    full = _best_at(screen, bases, best.scale) if best else None   # phòng vùng cắt trượt
    if full and (best is None or full.score > best.score):
        best = full
    return best


def _rescore_color(screen, bases, m, pad=4):
    """Độ khớp ẢNH MÀU tại chỗ m (tìm trên ảnh xám) - phân biệt nút xanh/xám cùng hình."""
    t = scale_image(bases[m.index], m.scale)
    x0, y0 = max(0, m.x - pad), max(0, m.y - pad)
    patch = screen[y0:m.y + m.h + pad, x0:m.x + m.w + pad]
    val, loc = match_at(patch, t)
    if loc is None:
        return m
    return Match(val, x0 + loc[0], y0 + loc[1], t.shape[1], t.shape[0], m.scale, m.index)


def find(screen, bases, thresh, scales=(), sweep=True, lo=SCALE_MIN, hi=SCALE_MAX):
    """
    Tìm 1 trong các ảnh `bases` (cùng 1 thứ, vd nhiều ảnh chụp của 1 nút) trên `screen`.
    `scales`: các tỉ lệ nên thử trước (đã học / đoán). Không khớp -> dò dải lo..hi nếu sweep.
    Trả về Match tốt nhất (có thể dưới ngưỡng) hoặc None.
    """
    bases = [b for b in bases if b is not None]
    if not bases or screen is None:
        return None
    best = None
    tried = []
    if scales:
        # tìm nhanh trên ảnh xám ở các tỉ lệ đoán, rồi chấm lại bằng ảnh màu tại chỗ tốt nhất
        sg = gray(screen)
        bg = [gray(b) for b in bases]
        for s in scales:
            for d in (0.0, -0.01, 0.01):
                sc = round(s + d, 3)
                if any(abs(sc - t) < 0.005 for t in tried) or not SCALE_MIN - 0.05 <= sc <= SCALE_MAX + 0.05:
                    continue
                tried.append(sc)
                m = _best_at(sg, bg, sc)
                if m and (best is None or m.score > best.score):
                    best = m
            if best and best.score >= thresh + 0.03:
                break
        if best:
            best = _rescore_color(screen, bases, best)
            if best.score >= thresh:
                return best
    if sweep:
        m = _sweep(screen, bases, max(SCALE_MIN, lo), min(SCALE_MAX, hi))
        if m and (best is None or m.score > best.score):
            best = m
    return best


def find_all(screen, bases, thresh, scale):
    """Mọi chỗ khớp >= thresh ở tỉ lệ `scale` (gộp chỗ trùng), trái -> phải, trên -> dưới."""
    found = []
    for i, b in enumerate(bases):
        t = scale_image(b, scale)
        if t.shape[0] > screen.shape[0] or t.shape[1] > screen.shape[1]:
            continue
        res = cv2.matchTemplate(screen, t, cv2.TM_CCOEFF_NORMED)
        h, w = t.shape[:2]
        while True:
            _, val, _, (x, y) = cv2.minMaxLoc(res)
            if val < thresh:
                break
            if all(abs(x - m.x) > w // 2 or abs(y - m.y) > h // 2 for m in found):
                found.append(Match(float(val), x, y, w, h, scale, i))
            res[max(0, y - h // 2):y + h // 2 + 1, max(0, x - w // 2):x + w // 2 + 1] = -1
    return sorted(found, key=lambda m: (m.y, m.x))


class ScaleBook:
    """
    Nhớ hệ số k của từng cửa sổ game (tỉ lệ thật = k * chiều cao client / ref_h của ảnh).
    Một ảnh khớp là biết k -> mọi ảnh khác trên cửa sổ đó đoán đúng tỉ lệ ngay, khỏi dò.
    Ảnh không biết ref_h -> nhớ riêng tỉ lệ của ảnh đó trên cửa sổ đó.
    """

    def __init__(self):
        self._k = {}          # hwnd -> [k gần đây]
        self._direct = {}     # (hwnd, key) -> tỉ lệ
        self._lock = threading.Lock()

    def guesses(self, hwnd, key, client_h, ref_h):
        out = []
        with self._lock:
            if (hwnd, key) in self._direct:
                out.append(self._direct[(hwnd, key)])
            if ref_h and client_h:
                ks = self._k.get(hwnd)
                base = client_h / ref_h
                if ks:
                    out.append(round(base * float(np.median(ks)), 3))
                out.append(round(base, 3))
        return out

    def learn(self, hwnd, key, scale, client_h, ref_h):
        with self._lock:
            self._direct[(hwnd, key)] = scale
            if ref_h and client_h:
                ks = self._k.setdefault(hwnd, [])
                ks.append(scale * ref_h / client_h)
                del ks[:-9]

    def has_direct(self, hwnd, key):
        with self._lock:
            return (hwnd, key) in self._direct

    def factor(self, hwnd):
        with self._lock:
            ks = self._k.get(hwnd)
            return float(np.median(ks)) if ks else None

    def forget(self, hwnd):
        with self._lock:
            self._k.pop(hwnd, None)
            for k in [k for k in self._direct if k[0] == hwnd]:
                del self._direct[k]
