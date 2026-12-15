"""
settings.py
===========
Đọc/ghi settings.json (cấu hình người dùng).

- Giá trị đã lưu đè lên mặc định; khóa mới của bản cập nhật tự lấy giá trị mặc định.
- "schema" = phiên bản cấu trúc file. Đổi cấu trúc -> tăng SCHEMA và thêm 1 hàm vào
  MIGRATIONS (nâng file cũ lên), để người dùng cập nhật app không mất cài đặt.
- Ghi qua file tạm rồi os.replace -> mất điện giữa chừng không hỏng file.
"""

import copy
import ctypes
import json
import logging
import os
import threading

from core import paths

log = logging.getLogger(__name__)

SCHEMA = 1


def system_ui_lang():
    """
    'vi' nếu Windows tiếng Việt, định dạng vùng tiếng Việt, HOẶC vị trí nhà là Việt Nam
    (nhiều người dùng Windows tiếng Anh nhưng vẫn muốn app tiếng Việt); còn lại 'en'.
    """
    k32 = ctypes.windll.kernel32
    LANG_VIETNAMESE, GEO_VIETNAM, GEOCLASS_NATION = 0x2A, 251, 16
    try:
        if (k32.GetUserDefaultUILanguage() & 0x3FF) == LANG_VIETNAMESE:
            return "vi"
        if (k32.GetUserDefaultLCID() & 0x3FF) == LANG_VIETNAMESE:
            return "vi"
        if k32.GetUserGeoID(GEOCLASS_NATION) == GEO_VIETNAM:
            return "vi"
    except Exception:
        pass
    return "en"


DEFAULTS = {
    "schema": SCHEMA,
    "ui_lang": "",                 # "" = theo ngôn ngữ Windows
    "appearance": "system",        # system / dark / light
    "game": {
        "exe": "",                 # "" = tự tìm
        "last_seen": "",           # thư mục gốc của game lần cuối thấy đang chạy (tự ghi)
        "lang": "auto",            # ngôn ngữ trong game: auto / vi / en
        "detected": "",            # ngôn ngữ tự nhận lần gần nhất (dùng ngay khi mở app, khỏi chờ OCR)
        "auto_maximize": True,     # phóng to cửa sổ game (core/layout.py)
    },
    "hotkeys": {"stop": "F12"},
    "notify": {"sound": True, "telegram": {"enabled": False, "token": "", "chat_id": "", "photo": True},
               "report": {"start_stop": True, "errors": True, "every_min": 60, "commands": True}},
    "first_run_done": False,
    "telemetry": None,             # thống kê ẩn danh: None = chưa hỏi, True / False = người dùng chọn
    "features": {},                # cài đặt riêng của từng tính năng: {feature_id: {...}}
}

# MIGRATIONS[n] nâng dict từ schema n lên n+1
MIGRATIONS = {}

_lock = threading.RLock()


def _merge(default, loaded):
    if not isinstance(default, dict) or not isinstance(loaded, dict):
        return copy.deepcopy(loaded)
    out = copy.deepcopy(default)
    for k, v in loaded.items():
        out[k] = _merge(default[k], v) if k in default and isinstance(default[k], dict) else copy.deepcopy(v)
    return out


def _migrate(data):
    ver = int(data.get("schema", 1))
    while ver < SCHEMA:
        data = MIGRATIONS[ver](data)
        ver += 1
        data["schema"] = ver
    return data


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as e:
        log.warning(f"Không đọc được {path}: {e}")
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load():
    with _lock:
        data = read_json(paths.SETTINGS_FILE, {}) or {}
        if not isinstance(data, dict):
            data = {}
        s = _merge(DEFAULTS, _migrate(data))
        if not s["ui_lang"]:
            s["ui_lang"] = system_ui_lang()
        return s


def save(settings):
    with _lock:
        write_json(paths.SETTINGS_FILE, settings)


def _fill_missing(cur, defaults):
    for k, v in defaults.items():
        if k not in cur:
            cur[k] = copy.deepcopy(v)
        elif isinstance(v, dict) and isinstance(cur[k], dict):
            _fill_missing(cur[k], v)


def feature(settings, feature_id, defaults):
    """
    Cài đặt của 1 tính năng (tạo theo mặc định nếu chưa có, thêm khóa mới nếu thiếu).
    Luôn trả về CÙNG 1 dict nằm trong settings (gọi nhiều lần không tạo bản sao) để chỗ nào
    sửa cũng được lưu.
    """
    cur = settings["features"].get(feature_id)
    if not isinstance(cur, dict):
        cur = settings["features"][feature_id] = copy.deepcopy(defaults)
    else:
        _fill_missing(cur, defaults)
    return cur
