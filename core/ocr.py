"""
ocr.py
======
Đọc chữ trên ảnh bằng RapidOCR (chạy offline, đi kèm app - không cần cài Tesseract).
Model nạp lần đầu dùng (~2 s), sau đó dùng lại. Chữ tiếng Việt đọc ra KHÔNG dấu.
"""

import re
import threading
import unicodedata

import cv2

_ocr = None
_lock = threading.Lock()


def read(img_bgr, max_side=1600):
    """[(chữ, (x, y) tâm, độ tin cậy)] theo thứ tự trên -> dưới, trái -> phải."""
    global _ocr
    h, w = img_bgr.shape[:2]
    f = min(1.0, max_side / max(h, w))
    small = cv2.resize(img_bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else img_bgr
    with _lock:
        if _ocr is None:
            from rapidocr_onnxruntime import RapidOCR
            # mặc định RapidOCR PHÓNG ảnh nhỏ lên cạnh ngắn 736 px (vùng 70x320 -> 7 giây);
            # chỉ thu nhỏ ảnh lớn + bỏ bước xoay chữ (chữ game luôn nằm ngang) -> nhanh gấp ~10 lần
            _ocr = RapidOCR(det_limit_type="max", det_limit_side_len=1280, use_cls=False)
        result, _ = _ocr(small)
    out = []
    for box, text, conf in result or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        out.append((text, (int(sum(xs) / 4 / f), int(sum(ys) / 4 / f)), float(conf)))
    out = [(unicodedata.normalize("NFKC", t), p, c) for t, p, c in out]   # "2／5" -> "2/5"
    out.sort(key=lambda r: (r[1][1] // 20, r[1][0]))
    return out


def norm(s):
    """Chữ thường, bỏ dấu tiếng Việt, chỉ giữ a-z0-9 và khoảng trắng."""
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", s)
