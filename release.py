"""
release.py
==========
Nén dist/LordPilot thành dist/LordPilot-<phiên bản>.zip (KHÔNG kèm thư mục data của bạn)
+ in SHA-256 và kích thước (dùng cho tự cập nhật sau này).
"""

import hashlib
import json
import os
import zipfile

from version import APP_ID, VERSION

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(HERE, "dist", APP_ID)
OUT = os.path.join(HERE, "dist", f"{APP_ID}-{VERSION}.zip")


def main():
    if not os.path.isdir(APP_DIR):
        raise SystemExit(f"Chưa build: {APP_DIR}")
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for root, dirs, files in os.walk(APP_DIR):
            rel_root = os.path.relpath(root, APP_DIR)
            if rel_root == "." and "data" in dirs:
                dirs.remove("data")
            for f in files:
                full = os.path.join(root, f)
                z.write(full, os.path.join(APP_ID, os.path.relpath(full, APP_DIR)))
    h = hashlib.sha256()
    with open(OUT, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    info = {"version": VERSION, "file": os.path.basename(OUT), "size": os.path.getsize(OUT), "sha256": h.hexdigest()}
    with open(OUT[:-4] + ".update.json", "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2)
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
