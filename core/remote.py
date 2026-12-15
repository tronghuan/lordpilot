"""
remote.py - cấu hình từ xa của LordPilot: thông báo / bắt buộc cập nhật, khoá khẩn cấp.

File từ xa remote_config.signed.json = {"payload": {...}, "sig": "<base64 Ed25519>"}, chữ ký tính trên
canonical(payload) bằng khoá DÙNG CHUNG với Quay Tướng (bí mật ở %USERPROFILE%\\.quaytuong, ký bằng
tools/publish.py). Sai chữ ký -> bỏ qua. File chỉ chứa DỮ LIỆU (phiên bản, link, chữ) - không chạy lệnh gì.

payload:
  "update": {"latest_version", "min_version" (cũ hơn bản này = BẮT BUỘC cập nhật), "notes" {vi, en},
             "package_url", "package_sha256", "package_size", "download_url", "guide_url"}
  "kill_switch": {"enabled", "message" {vi, en}, "min_version"?, "max_version"?}
  "links": [{"id", "icon", "text" {vi, en}, "url"}]          nút cố định (vd nhóm Zalo) trên thanh đầu + Trang chủ
  "popups": [{"id", "show": "once"|"always", "start", "end", "min_version", "max_version",
              "title", "text", "image", "button": {"text", "url"}}]   thông báo khi mở app / khi cấu hình đổi
"""

import base64
import json
import logging
import os
import threading
import time

import requests

from core import paths
from core.i18n import get_language
from version import APP_NAME, VERSION

log = logging.getLogger(__name__)

REPO = "tronghuan/lordpilot"
CONFIG_URLS = [
    f"https://raw.githubusercontent.com/{REPO}/main/remote_config.signed.json",
    f"https://cdn.jsdelivr.net/gh/{REPO}@main/remote_config.signed.json",      # dự phòng khi GitHub raw bị chặn
]
PUBLIC_KEY = "D80oSGyjNGEi4Jl+Ul75S0HbW0LAVgPfa7sEvL2+OPY="      # chung khoá với Quay Tướng
REFRESH = 30 * 60
CACHE_FILE = os.path.join(paths.DATA_DIR, "remote_cache.json")
UA = {"User-Agent": f"{APP_NAME}/{VERSION}"}


def urls():
    test = os.environ.get("LORDPILOT_CONFIG_URL")          # thử cập nhật với server cục bộ
    return [test] if test else CONFIG_URLS


def canonical(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def verify(doc, public_key_b64=PUBLIC_KEY):
    """payload nếu chữ ký đúng, ngược lại None."""
    if not public_key_b64 or not isinstance(doc, dict) or "payload" not in doc or "sig" not in doc:
        return None
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64))
        key.verify(base64.b64decode(doc["sig"]), canonical(doc["payload"]))
        return doc["payload"]
    except Exception:
        return None


def text(value, default=""):
    """Chữ theo ngôn ngữ: nhận chuỗi hoặc {"vi": ..., "en": ...}."""
    if isinstance(value, dict):
        return value.get(get_language()) or value.get("vi") or value.get("en") or default
    return value if isinstance(value, str) else default


def version_tuple(v):
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return (0,)


def newer(a, b):
    """a mới hơn b?"""
    return version_tuple(a) > version_tuple(b)


def in_window(item, now=None):
    """Mục có hiệu lực theo start/end ('YYYY-MM-DD[THH:MM]', giờ máy) và min/max_version?"""
    now = now or time.strftime("%Y-%m-%dT%H:%M")
    if item.get("start") and now < str(item["start"]):
        return False
    if item.get("end") and now > str(item["end"]) + ("T23:59" if len(str(item["end"])) == 10 else ""):
        return False
    if item.get("min_version") and newer(item["min_version"], VERSION):
        return False
    if item.get("max_version") and newer(VERSION, item["max_version"]):
        return False
    return True


def safe_url(url):
    return url if isinstance(url, str) and url.startswith("https://") else ""


class Remote:
    """Giữ cấu hình từ xa mới nhất (cache trên đĩa); tải lại định kỳ ở luồng nền."""

    def __init__(self):
        self.payload = {}
        self._lock = threading.Lock()
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                self.payload = verify(json.load(f)) or {}
        except (OSError, ValueError):
            pass

    def fetch_once(self):
        """True nếu đọc được file cấu hình đúng chữ ký."""
        for url in urls():
            try:
                r = requests.get(url, headers=UA, timeout=10, params={"t": int(time.time() // 60)})
                r.raise_for_status()
                doc = r.json()
            except Exception as e:
                log.debug(f"remote config {url}: {e}")
                continue
            payload = verify(doc)
            if payload is None:
                log.warning(f"Cấu hình từ xa sai chữ ký, bỏ qua: {url}")
                continue
            with self._lock:
                self.payload = payload
            try:
                with open(CACHE_FILE, "w", encoding="utf-8") as f:
                    json.dump(doc, f, ensure_ascii=False)
            except OSError:
                pass
            return True
        return False

    def start(self, on_update):
        """Đọc ngay + mỗi REFRESH giây; đọc được -> on_update() (ở luồng nền)."""
        def loop():
            while True:
                if self.fetch_once():
                    try:
                        on_update()
                    except Exception:
                        log.exception("remote on_update")
                time.sleep(REFRESH)
        threading.Thread(target=loop, daemon=True, name="remote").start()

    def get(self, key, default=None):
        with self._lock:
            return self.payload.get(key, default)

    def kill_switch(self):
        """Lời nhắn khoá app (chuỗi) hoặc None."""
        ks = self.get("kill_switch") or {}
        if not ks.get("enabled"):
            return None
        if ks.get("min_version") and newer(ks["min_version"], VERSION):
            return None
        if ks.get("max_version") and newer(VERSION, ks["max_version"]):
            return None
        return text(ks.get("message"), "Tạm khoá")

    def update_info(self):
        """Thông tin bản mới (dict) hoặc None nếu đang dùng bản mới nhất. force = bắt buộc cập nhật."""
        up = self.get("update") or {}
        latest = up.get("latest_version")
        if not latest or not newer(latest, VERSION):
            return None
        return {
            "latest": latest,
            "force": bool(up.get("min_version") and newer(up["min_version"], VERSION)),
            "notes": text(up.get("notes")),
            "download_url": up.get("download_url", ""),
            "guide_url": text(up.get("guide_url")) or up.get("download_url", ""),
            "package_url": up.get("package_url", ""),
            "package_sha256": up.get("package_sha256", ""),
            "package_size": up.get("package_size", 0),
        }

    def links(self):
        """[{id, icon, text, url}] nút cố định (chỉ link https)."""
        out = []
        for it in self.get("links") or []:
            if isinstance(it, dict) and safe_url(it.get("url")) and in_window(it):
                out.append({"id": str(it.get("id", "")), "icon": str(it.get("icon", "")),
                            "text": text(it.get("text"), it.get("url")), "url": it["url"]})
        return out

    def popups(self):
        """Thông báo đang hiệu lực."""
        return [p for p in (self.get("popups") or []) if isinstance(p, dict) and p.get("id") and in_window(p)]
