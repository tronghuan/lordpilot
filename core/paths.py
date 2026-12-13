"""
paths.py
========
Mọi đường dẫn của app.

  BUNDLE_DIR  file đi kèm chương trình (ảnh mẫu gốc, icon) - chỉ đọc.
              Chạy mã nguồn: thư mục lordpilot/. Bản exe: _internal/.
  DATA_DIR    dữ liệu người dùng (cài đặt, log, ảnh tự chụp...).
              Mặc định CẠNH file exe (mang cả thư mục đi máy khác được); thư mục đó
              không ghi được (vd C:\\Program Files) -> %LOCALAPPDATA%\\LordPilot.
"""

import os
import sys

from version import APP_ID

FROZEN = getattr(sys, "frozen", False)
APP_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUNDLE_DIR = getattr(sys, "_MEIPASS", APP_DIR)


def _writable(folder):
    try:
        os.makedirs(folder, exist_ok=True)
        probe = os.path.join(folder, ".write_test")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def _pick_data_dir():
    override = os.environ.get("LORDPILOT_DATA")       # chạy thử với thư mục dữ liệu riêng
    if override:
        os.makedirs(override, exist_ok=True)
        return override
    portable = os.path.join(APP_DIR, "data")
    if _writable(portable):
        return portable
    local = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP_ID)
    os.makedirs(local, exist_ok=True)
    return local


DATA_DIR = _pick_data_dir()
LOG_DIR = os.path.join(DATA_DIR, "logs")
SHOT_DIR = os.path.join(DATA_DIR, "screenshots")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

BUNDLED_TPL_DIR = os.path.join(BUNDLE_DIR, "assets", "templates")
USER_TPL_DIR = os.path.join(DATA_DIR, "my_templates")
TEMPLATE_MANIFEST = os.path.join(BUNDLED_TPL_DIR, "manifest.json")
USER_TPL_META = os.path.join(USER_TPL_DIR, "meta.json")
ICON_FILE = os.path.join(BUNDLE_DIR, "assets", "icon.ico")


def ensure_dirs():
    for d in (LOG_DIR, SHOT_DIR, USER_TPL_DIR):
        os.makedirs(d, exist_ok=True)


def open_folder(path):
    os.makedirs(path, exist_ok=True)
    os.startfile(path)
