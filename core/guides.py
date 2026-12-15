"""
guides.py - nội dung hướng dẫn người dùng (từng tính năng): chữ VI/EN + ảnh minh hoạ.

Bản đi kèm app: assets/guides/guides.json + assets/guides/img/*.png (dùng khi không có mạng).
Bản mới hơn sửa được KHÔNG cần build: tools/publish.py --config-only ghi vào cấu hình từ xa ĐÃ KÝ
  "guides": {"version", "url", "sha256"}
-> app tải guides.json, so SHA-256 (không ai tráo được nội dung), lưu DATA/guides/guides.json.
Ảnh: tên file trong guides.json; tìm trong assets/guides/img, rồi DATA/guides/img, không có thì tải
<base_url>img/<tên> (https, chỉ nhận ảnh thường). Đổi ảnh thì đặt tên mới.

guides.json:
  {"version": N, "base_url": "https://.../assets/guides/",
   "features": {"<id>": {"title", "minutes", "video", "intro", "prep": [..], "steps": [{"text", "image"}],
                          "faq": [{"q", "a"}]}}}     (chữ = chuỗi hoặc {"vi", "en"})
"""

import hashlib
import io
import json
import logging
import os
import re
import threading

import requests

from core import paths
from core.i18n import get_language
from core.remote import safe_url, text  # noqa: F401  (UI dùng guides.text / guides.safe_url)
from version import APP_NAME, VERSION

log = logging.getLogger(__name__)
BUNDLED_DIR = os.path.join(paths.BUNDLE_DIR, "assets", "guides")
CACHE_DIR = os.path.join(paths.DATA_DIR, "guides")
UA = {"User-Agent": f"{APP_NAME}/{VERSION}"}
_lock = threading.Lock()
_data = None


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def data():
    """Nội dung hướng dẫn mới nhất đang có (bản tải về nếu mới hơn bản đi kèm)."""
    global _data
    with _lock:
        if _data is None:
            bundled = _read(os.path.join(BUNDLED_DIR, "guides.json")) or {"version": 0, "features": {}}
            cached = _read(os.path.join(CACHE_DIR, "guides.json"))
            _data = cached if cached and cached.get("version", 0) > bundled.get("version", 0) else bundled
        return _data


def feature(fid):
    """Hướng dẫn của 1 tính năng (dict) hoặc None."""
    return (data().get("features") or {}).get(fid)


def refresh(info):
    """info = mục "guides" của cấu hình từ xa đã ký. Tải bản mới hơn (đúng SHA-256). True nếu đổi."""
    global _data
    if not isinstance(info, dict):
        return False
    url, sha, ver = safe_url(info.get("url")), str(info.get("sha256", "")).lower(), info.get("version", 0)
    if not url or not sha or ver <= data().get("version", 0):
        return False
    try:
        r = requests.get(url, headers=UA, timeout=15, params={"v": ver})
        r.raise_for_status()
        if hashlib.sha256(r.content).hexdigest() != sha:
            log.warning("guides.json sai SHA-256 - bỏ qua")
            return False
        doc = json.loads(r.content.decode("utf-8"))
    except Exception as e:
        log.debug(f"guides: {e}")
        return False
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(os.path.join(CACHE_DIR, "guides.json"), "wb") as f:
        f.write(r.content)
    with _lock:
        _data = doc
    log.info(f"Đã tải hướng dẫn bản {ver}.")
    return True


def image_path(name):
    """Đường dẫn file ảnh minh hoạ (tải về nếu cần), None nếu không có. Giao diện tiếng Anh: ưu tiên <tên>_en.png."""
    if not name or not re.fullmatch(r"[\w.-]+\.(png|jpg|jpeg|gif|webp)", name, re.I):
        return None
    stem, ext = os.path.splitext(name)
    lang = get_language()
    names = ([f"{stem}_{lang}{ext}"] if lang != "vi" else []) + [name]
    for n in names:
        for d in (os.path.join(BUNDLED_DIR, "img"), os.path.join(CACHE_DIR, "img")):
            p = os.path.join(d, n)
            if os.path.isfile(p):
                return p
    base = safe_url(data().get("base_url"))
    if not base:
        return None
    try:
        r = requests.get(base.rstrip("/") + "/img/" + name, headers=UA, timeout=15)
        r.raise_for_status()
        if len(r.content) > 5 * 2**20:
            return None
        from PIL import Image
        with Image.open(io.BytesIO(r.content)) as im:
            im.verify()
        os.makedirs(os.path.join(CACHE_DIR, "img"), exist_ok=True)
        p = os.path.join(CACHE_DIR, "img", name)
        with open(p, "wb") as f:
            f.write(r.content)
        return p
    except Exception as e:
        log.debug(f"guide image {name}: {e}")
        return None
