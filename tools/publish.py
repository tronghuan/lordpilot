"""
publish.py - phát hành bản mới LordPilot cho tự cập nhật.

    ..\\.venv\\Scripts\\python.exe tools\\publish.py --notes-vi "..." --notes-en "..." [--force] [--publish]

  1. Đọc dist\\LordPilot-<phiên bản>.update.json (build.bat -> release.py tạo: tên gói, SHA-256, kích thước).
  2. Ghi đoạn "update" vào remote_config.json (gốc repo): bản mới nhất, link gói trên GitHub Release, ghi chú.
     --force: min_version = bản này -> mọi bản cũ hơn BẮT BUỘC cập nhật (không dùng tiếp được).
  3. Ký -> remote_config.signed.json bằng khoá DÙNG CHUNG với Quay Tướng (%USERPROFILE%\\.quaytuong\\
     config_signing_key.pem - không bao giờ đưa lên git), kiểm tra lại bằng khoá công khai trong app.
  4. --publish: tạo GitHub Release v<phiên bản> + tải gói lên (gh, tài khoản tronghuan), RỒI mới commit + push
     file cấu hình (để app không bao giờ thấy link gói chưa có). Không có --publish = chỉ ký, in việc sẽ làm.
Thông báo / link nhóm / khoá khẩn cấp: sửa "popups" / "links" / "kill_switch" trong remote_config.json rồi
    ..\\.venv\\Scripts\\python.exe tools\\publish.py --config-only --publish      (không cần build)
"""

import base64
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from core.remote import PUBLIC_KEY, REPO, canonical, verify  # noqa: E402
from version import APP_ID, VERSION  # noqa: E402

KEY_FILE = os.path.join(os.path.expanduser("~"), ".quaytuong", "config_signing_key.pem")
SRC = os.path.join(HERE, "remote_config.json")
OUT = os.path.join(HERE, "remote_config.signed.json")
GH_USER = "tronghuan"


def arg(name, default=""):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def sign(payload):
    from cryptography.hazmat.primitives import serialization
    if not os.path.exists(KEY_FILE):
        sys.exit(f"Không thấy khoá bí mật {KEY_FILE}")
    with open(KEY_FILE, "rb") as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    doc = {"payload": payload, "sig": base64.b64encode(key.sign(canonical(payload))).decode()}
    if verify(doc, PUBLIC_KEY) is None:
        sys.exit("Khoá bí mật KHÔNG khớp khoá công khai trong core/remote.py - dừng.")
    return doc


GUIDES = os.path.join(HERE, "assets", "guides", "guides.json")


def guides_entry(old=None):
    """Mục "guides" cho cấu hình đã ký: phiên bản + link + SHA-256 của assets/guides/guides.json (đúng byte trên GitHub)."""
    import hashlib
    with open(GUIDES, "rb") as f:
        raw = f.read()
    ver = json.loads(raw.decode("utf-8")).get("version", 0)
    sha = hashlib.sha256(raw).hexdigest()
    if old and old.get("sha256") != sha and old.get("version") == ver:
        sys.exit(f"guides.json đã sửa nhưng vẫn version {ver} - tăng \"version\" trong {GUIDES} rồi chạy lại.")
    return {"version": ver, "url": f"https://raw.githubusercontent.com/{REPO}/main/assets/guides/guides.json", "sha256": sha}


def run(cmd, env=None):
    print("  $ " + " ".join(cmd))
    subprocess.run(cmd, cwd=HERE, check=True, env=env)


def config_only():
    """Chỉ ký lại remote_config.json (thông báo, link nhóm, khoá khẩn cấp...) rồi push - không cần build."""
    with open(SRC, encoding="utf-8") as f:
        payload = json.load(f)
    payload["guides"] = guides_entry(payload.get("guides"))
    with open(SRC, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(sign(payload), f, ensure_ascii=False, indent=1)
    print(f"Đã ký {OUT}: {len(payload.get('popups') or [])} thông báo, {len(payload.get('links') or [])} link, "
          f"khoá khẩn cấp: {'BẬT' if (payload.get('kill_switch') or {}).get('enabled') else 'tắt'}")
    if "--publish" not in sys.argv:
        print("Chưa đăng (thêm --publish để push).")
        return
    run(["git", "add", "remote_config.json", "remote_config.signed.json", "assets/guides"])
    run(["git", "commit", "-m", "Update remote config"])
    run(["git", "push", "origin", "HEAD:main"])
    print("Xong. App thấy trong vòng 30 phút (hoặc khi mở lại app).")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if "--config-only" in sys.argv:
        return config_only()
    info_path = os.path.join(HERE, "dist", f"{APP_ID}-{VERSION}.update.json")
    if not os.path.exists(info_path):
        sys.exit(f"Chưa có {info_path} - chạy build.bat trước.")
    with open(info_path, encoding="utf-8") as f:
        info = json.load(f)
    if info.get("version") != VERSION:
        sys.exit(f"Gói là bản {info.get('version')}, version.py là {VERSION} - build lại.")
    zip_path = os.path.join(HERE, "dist", info["file"])

    try:
        with open(SRC, encoding="utf-8") as f:
            payload = json.load(f)
    except FileNotFoundError:
        payload = {"kill_switch": {"enabled": False, "message": {"vi": "", "en": ""}}}
    tag = f"v{VERSION}"
    old = payload.get("update") or {}
    payload["update"] = {
        "latest_version": VERSION,
        "min_version": VERSION if "--force" in sys.argv else old.get("min_version", ""),
        "notes": {"vi": arg("--notes-vi", f"Bản {VERSION}"), "en": arg("--notes-en", f"Version {VERSION}")},
        "package_url": f"https://github.com/{REPO}/releases/download/{tag}/{info['file']}",
        "package_sha256": info["sha256"],
        "package_size": info["size"],
        "download_url": f"https://github.com/{REPO}/releases/tag/{tag}",
        "guide_url": f"https://github.com/{REPO}/blob/main/huong_dan_cap_nhat.md",
    }
    payload["guides"] = guides_entry(payload.get("guides"))
    with open(SRC, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(sign(payload), f, ensure_ascii=False, indent=1)
    up = payload["update"]
    print(f"Đã ký {OUT}: bản {VERSION}, bắt buộc từ: {up['min_version'] or '(không)'}, "
          f"gói {info['file']} {info['size'] / 2**20:.1f} MB")

    if "--publish" not in sys.argv:
        print("Chưa phát hành (thêm --publish để tạo GitHub Release + push cấu hình).")
        return
    token = subprocess.run(["gh", "auth", "token", "--user", GH_USER], capture_output=True, text=True).stdout.strip()
    if not token:
        sys.exit(f"gh chưa đăng nhập tài khoản {GH_USER}")
    env = dict(os.environ, GH_TOKEN=token)
    notes = f"{up['notes']['vi']}\n\n{up['notes']['en']}\n\nSHA-256: `{info['sha256']}`"
    run(["gh", "release", "create", tag, zip_path, "--repo", REPO, "--title", f"{APP_ID} {VERSION}", "--notes", notes], env)
    run(["git", "add", "remote_config.json", "remote_config.signed.json"])
    run(["git", "commit", "-m", f"Release {VERSION}: update config" + (" (required)" if "--force" in sys.argv else "")])
    run(["git", "push", "origin", "HEAD:main"])
    print("Xong. App sẽ thấy bản mới trong vòng 30 phút (hoặc bấm Kiểm tra cập nhật ở Cài đặt).")


if __name__ == "__main__":
    main()
