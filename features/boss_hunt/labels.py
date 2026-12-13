"""
labels.py
=========
Kiểm tra boss còn ở tọa độ: tìm NHÃN tên boss (vòng số level + tên) quanh giữa màn hình.

Mỗi cửa sổ game zoom bản đồ khác nhau -> nhãn to nhỏ khác nhau: dò tỉ lệ quanh tỉ lệ giao
diện của cửa sổ (x0.70 - x1.30), làm mờ nhẹ cả 2 ảnh trước khi so (chữ vẽ ở zoom khác không
giống hệt ảnh thu nhỏ: không mờ 0.82, mờ -> 0.96; nhãn sai vẫn <= 0.74).
Rồi so RIÊNG vòng số level (nhãn cùng tên khác level khớp cả nhãn ~0.9 nhưng vòng số chỉ
0.3-0.55), và so với ảnh nhãn các level khác cùng loại (Golem 3 và 5 khớp chéo 0.80-0.82).
"""

from collections import namedtuple
from functools import lru_cache

import cv2
import numpy as np

from core.matcher import gray, scale_image

LabelMatch = namedtuple("LabelMatch", "ok score badge scale loc tpl rival")

_registry = {}       # id ảnh -> ảnh xám (để lru_cache nhận khóa nhỏ)


def _key(img):
    k = id(img)
    _registry[k] = img
    return k


@lru_cache(maxsize=512)
def _scaled(k, s):
    return scale_image(gray(_registry[k]), s)


def _frange(lo, hi, step):
    n = max(0, int(round((hi - lo) / step)))
    return [round(lo + i * step, 4) for i in range(n + 1)]


def match_multiscale(g, tpl_img, lo, hi, coarse=0.02, fine=0.0025, blur=1.0):
    """(độ khớp, góc trên-trái, tỉ lệ, ảnh mẫu xám ở tỉ lệ đó) tốt nhất trong dải lo..hi."""
    gb = cv2.GaussianBlur(g, (0, 0), blur) if blur else g
    k = _key(tpl_img)

    def at(s):
        t = _scaled(k, s)
        if t.shape[0] > gb.shape[0] or t.shape[1] > gb.shape[1] or min(t.shape) < 6:
            return (0.0, None, s, None)
        tb = cv2.GaussianBlur(t, (0, 0), blur) if blur else t
        _, v, _, loc = cv2.minMaxLoc(cv2.matchTemplate(gb, tb, cv2.TM_CCOEFF_NORMED))
        return (float(v), loc, s, t)

    best = max((at(s) for s in _frange(lo, hi, coarse)), key=lambda r: r[0])
    s0 = best[2]
    around = _frange(max(lo, s0 - coarse), min(hi, s0 + coarse), fine)
    return max([best] + [at(s) for s in around], key=lambda r: r[0])


def badge_score(g, tpl, loc, pad=3):
    """Độ khớp riêng vòng số level (phần đầu bên trái nhãn) tại chỗ nhãn vừa tìm thấy."""
    h = tpl.shape[0]
    bw = min(h + 4, tpl.shape[1])
    x, y = loc
    patch = g[max(0, y - pad):y + h + pad, max(0, x - pad):x + bw + pad]
    if patch.shape[0] < h or patch.shape[1] < bw:
        return 0.0
    return float(cv2.matchTemplate(patch, tpl[:, :bw], cv2.TM_CCOEFF_NORMED).max())


def match_label(g, label_img, lo, hi, siblings=(), label_conf=0.60, level_conf=0.60, rival_margin=0.10):
    """
    Tìm nhãn trong ảnh xám g: (1) cả nhãn >= label_conf, (2) vòng số >= level_conf,
    (3) không ảnh nhãn level khác (siblings: [(tên, ảnh)]) nào khớp vòng số hơn rival_margin.
    """
    score, loc, scale, tpl = match_multiscale(g, label_img, lo, hi)
    if tpl is None:
        return LabelMatch(False, 0.0, 0.0, scale, None, None, None)
    badge = badge_score(g, tpl, loc)
    if score < label_conf or badge < level_conf:
        return LabelMatch(False, score, badge, scale, loc, tpl, None)
    h, w = tpl.shape
    x0, y0 = max(0, loc[0] - w // 2), max(0, loc[1] - h)
    patch = g[y0:loc[1] + 2 * h, x0:loc[0] + w + w // 2]
    for name, img in siblings:
        _s, s_loc, _sc, s_tpl = match_multiscale(patch, img, lo, hi)
        if s_tpl is None:
            continue
        s_badge = badge_score(patch, s_tpl, s_loc)
        if s_badge > badge + rival_margin:
            return LabelMatch(False, score, badge, scale, loc, tpl, (name, s_badge))
    return LabelMatch(True, score, badge, scale, loc, tpl, None)


def center_crop(img, w, h):
    """Vùng (w x h) giữa ảnh -> (ảnh cắt, x0, y0)."""
    H, W = img.shape[:2]
    w, h = min(W, int(w)), min(H, int(h))
    x0, y0 = (W - w) // 2, (H - h) // 2
    return img[y0:y0 + h, x0:x0 + w], x0, y0


def synthetic_ok():
    """Tự kiểm tra nhanh (selftest): nhãn giả dán vào nhiễu ở tỉ lệ 0.9 phải tìm ra."""
    rng = np.random.default_rng(1)
    lbl = np.zeros((30, 120, 3), np.uint8)
    cv2.circle(lbl, (15, 15), 13, (40, 200, 240), -1)
    cv2.putText(lbl, "7", (8, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    cv2.putText(lbl, "Golem", (34, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    bg = rng.integers(0, 255, (300, 500, 3), np.uint8)
    small = scale_image(lbl, 0.9)
    bg[140:140 + small.shape[0], 200:200 + small.shape[1]] = small
    m = match_label(gray(bg), lbl, 0.7, 1.3)
    return m.ok and abs(m.scale - 0.9) < 0.03
