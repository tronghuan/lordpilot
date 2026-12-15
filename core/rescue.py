"""
rescue.py - tìm lại 1 nút khi ảnh mẫu không khớp ở tỉ lệ đã học (màn hình khác, DPI khác, máy người khác).
Dùng chung mọi tính năng (features/common.Session.find, Săn boss, Chợ đen, Quay tướng). Thử theo tầng:
  1a. quét dày quanh tỉ lệ đoán THẲNG theo chiều cao cửa sổ (bỏ qua hệ số đã học - có thể học sai;
      vd ảnh có số thay đổi như thanh tọa độ làm bước dò thô ở nửa độ phân giải bị lạc);
  1b. dò mọi tỉ lệ;
  2.  đọc chữ trên nút + màu nền quanh chữ giống ảnh mẫu. Chữ lấy từ WORDS hoặc tự đọc từ chính ảnh
      mẫu (chỉ ảnh dạng nút: 1 dòng chữ). Nhiều chỗ cùng chữ -> chọn chỗ màu giống ảnh mẫu nhất.
Thấy ở tầng 1 -> nhớ tỉ lệ mới cho cửa sổ (lần sau tìm nhanh như cũ).
Mỗi (cửa sổ, ảnh) tối đa 1 lần / EVERY giây: nút thật sự không có trên màn hình thì khỏi dò hoài.
"""

import logging
import re
import threading
import time

import cv2
import numpy as np

from core import matcher, ocr
from core.i18n import L
from core.vision import DEFAULT_REF_H, LEARN_MIN

log = logging.getLogger(__name__)
EVERY = 120
COLOR_MAX = 30.0            # khoảng cách màu Lab trung bình tối đa giữa ảnh mẫu và vùng nút tìm bằng chữ
MIN_WORD = 4                # chữ tự đọc từ ảnh mẫu: ít nhất bấy nhiêu chữ cái

# chữ trên nút khai báo tay (đã bỏ dấu, bỏ cách) - khi chữ tự đọc từ ảnh mẫu thiếu / dính icon
WORDS = {
    ("boss_hunt", "Step5"): ("tienhanh", "go"),
    ("boss_hunt", "Step11"): ("hanhquan", "march"),
    ("boss_hunt", "Step12"): ("xacnhan", "confirm"),
    ("rallies", "Hanhquan"): ("hanhquan", "march"),
    ("viking", "HanhQuan"): ("hanhquan", "march"),
}
# không tìm bằng chữ: cùng chữ với nút khác ngay trên màn hình đó (dễ bấm nhầm)
NO_TEXT = {("boss_hunt", "Step7"), ("boss_hunt", "Step8"), ("boss_hunt", "Step1"), ("boss_hunt", "Step2"),
           ("boss_hunt", "Step3"), ("boss_hunt", "Step4"),
           ("greet", "step2")}           # greet/step2 chứa tên nhân vật (khác nhau mỗi tài khoản)

_last = {}
_words = {}
_lock = threading.Lock()


def _due(key):
    with _lock:
        if time.time() - _last.get(key, 0.0) < EVERY:
            return False
        _last[key] = time.time()
        return True


def _done(key):
    with _lock:
        _last.pop(key, None)


def _letters(text):
    return re.sub(r"[^a-z]", "", ocr.norm(text))


def template_words(vision, feature, name):
    """[(chữ, độ lệch tâm chữ so với tâm ảnh (px ảnh mẫu), ảnh mẫu, ref_h)] của các ảnh mẫu dạng nút."""
    if (feature, name) in NO_TEXT:
        return []
    imgs = vision.images(feature, name)
    key = (feature, name, tuple(id(i) for i, _r in imgs))
    if key in _words:
        return _words[key]
    out = []
    manual = WORDS.get((feature, name))
    for img, ref in imgs:
        h, w = img.shape[:2]
        try:
            rows = ocr.read(cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))
        except Exception:
            rows = []
        rows = [(_letters(t), (x / 2 - w / 2, y / 2 - h / 2)) for t, (x, y), _c in rows if _letters(t)]
        if manual:
            hit = next((off for t, off in rows if any(m.startswith(t) or t in m for m in manual)), (0.0, 0.0))
            out += [(m, hit, img, ref) for m in manual]
            continue
        lines = {round(off[1] / max(8, h / 6)) for _t, off in rows}
        if len(lines) != 1:                     # không chữ, hoặc nhiều dòng (bảng / popup) -> không dùng
            continue
        text = "".join(t for t, _o in sorted(rows, key=lambda r: r[1][0]))
        if len(text) >= MIN_WORD:
            off = (sum(o[0] for _t, o in rows) / len(rows), sum(o[1] for _t, o in rows) / len(rows))
            out.append((text, off, img, ref))
    _words[key] = out
    return out


def _lab_mean(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2LAB).reshape(-1, 3).mean(axis=0)


def color_gap(screen, center, tpl, scale):
    """Khoảng cách màu Lab trung bình giữa ảnh mẫu và vùng cùng cỡ quanh `center` trên ảnh chụp."""
    th, tw = int(tpl.shape[0] * scale), int(tpl.shape[1] * scale)
    x0, y0 = int(center[0] - tw / 2), int(center[1] - th / 2)
    H, W = screen.shape[:2]
    patch = screen[max(0, y0):min(H, y0 + th), max(0, x0):min(W, x0 + tw)]
    if patch.size == 0 or th < 4 or tw < 4:
        return 999.0
    return float(np.linalg.norm(_lab_mean(patch) - _lab_mean(tpl)))


def find(vision, gw, screen, feature, name, thresh, log_=None, area=None, text=True):
    """
    Tìm lại ảnh mẫu theo tầng (`screen` = ảnh chụp, hoặc hàm chụp). Trả về (tọa độ TRONG ẢNH CHỤP (x, y), Match hoặc None) hoặc (None, None).
    area = (y0, y1, x0, x1) theo tỉ lệ cửa sổ: vùng đọc chữ (mặc định cả màn hình).
    """
    lg = log_ or log
    key = (gw.hwnd, feature, name, gw.width, gw.height)
    imgs = vision.images(feature, name)
    if not imgs or not _due(key):
        return None, None
    if callable(screen):                         # chỉ chụp khi thật sự dò lại
        screen = screen()
    if screen is None:
        return None, None
    H, W = screen.shape[:2]
    what = f"{feature}/{name}"

    # 1a. tỉ lệ đoán theo chiều cao cửa sổ
    m = None
    for i, (img, ref) in enumerate(imgs):
        e = H / (ref or DEFAULT_REF_H)
        cand = matcher.find(screen, [img], thresh, [round(e * (1 + d / 100), 3) for d in range(-12, 13, 3)], False)
        if cand and (m is None or cand.score > m.score):
            m = matcher.Match(cand.score, cand.x, cand.y, cand.w, cand.h, cand.scale, i)
    if m and m.score >= max(thresh, LEARN_MIN):
        vision.book.learn(gw.hwnd, what, m.scale, H, imgs[m.index][1])
    elif not m or m.score < thresh:
        # 1b. mọi tỉ lệ
        sweep = vision.find(gw, screen, feature, name, thresh, sweep=True)
        if sweep and (m is None or sweep.score > m.score):
            m = sweep
    if m and m.score >= thresh:
        _done(key)
        lg.info(L(f"Thấy {name} khi dò lại tỉ lệ (khớp {m.score:.2f} ở tỉ lệ {m.scale:.2f}, "
                  f"đoán theo cửa sổ {H / (imgs[m.index][1] or DEFAULT_REF_H):.2f}) -> nhớ tỉ lệ mới.",
                  f"{name} found by re-scanning scales ({m.score:.2f} at scale {m.scale:.2f}, "
                  f"window suggests {H / (imgs[m.index][1] or DEFAULT_REF_H):.2f}) -> new scale remembered."))
        return m.center, m
    best = m.score if m else 0.0
    if not text:
        return None, None

    # 2. chữ trên nút + màu nền
    words = template_words(vision, feature, name)
    if not words:
        return None, None
    y0, y1, x0, x1 = area or (0.0, 1.0, 0.0, 1.0)
    y0, y1, x0, x1 = int(y0 * H), int(y1 * H), int(x0 * W), int(x1 * W)
    try:
        rows = ocr.read(screen[y0:y1, x0:x1])
    except Exception:
        rows = []
    cands = []
    for raw, (x, y), _c in rows:
        t = _letters(raw)
        if not t:
            continue
        for word, off, img, ref in words:
            if not (t == word or (len(word) >= 6 and word in t) or (len(t) >= 6 and t in word and len(t) >= 0.7 * len(word))):
                continue
            sc = H / (ref or DEFAULT_REF_H)
            center = (x0 + x - off[0] * sc, y0 + y - off[1] * sc)
            gap = color_gap(screen, center, img, sc)
            cands.append((gap, center, raw))
    if not cands:
        return None, None
    gap, center, raw = min(cands, key=lambda c: c[0])
    if gap > COLOR_MAX:
        lg.info(L(f'Thấy chữ "{raw}" của {name} nhưng màu quanh chữ khác ảnh mẫu ({gap:.0f} > {COLOR_MAX:.0f}) -> bỏ qua.',
                  f'Text "{raw}" of {name} found but the colour around it differs from the template ({gap:.0f} > {COLOR_MAX:.0f}) -> ignored.'))
        return None, None
    _done(key)
    lg.info(L(f'Thấy {name} bằng chữ "{raw}" + màu nền (lệch màu {gap:.0f}; ảnh mẫu chỉ khớp {best:.2f}).',
              f'{name} found by its text "{raw}" + background colour (colour gap {gap:.0f}; image only {best:.2f}).'))
    return (int(center[0]), int(center[1])), None
