"""
updater.py - tự cập nhật bản đóng gói LordPilot.exe (chuyển từ Quay Tướng).

Luồng:
  1. BẢN CŨ  prepare(): kiểm tra quyền ghi + dung lượng -> tải gói zip -> so SHA-256 / kích thước (lấy từ
                        file cấu hình ĐÃ KÝ, nên không ai tráo được gói) -> giải nén vào _update/new.
  2. BẢN CŨ  launch_apply(): chạy _update/new/.../LordPilot.exe --apply-update ... rồi tự thoát.
  3. BẢN MỚI apply_main() (cửa sổ nhỏ báo tiến trình): chờ bản cũ thoát -> cất exe + _internal cũ vào
       _update/old -> chép bản mới vào -> KIỂM TRA 1: "LordPilot.exe --selftest" (dữ liệu thử riêng, đúng
       phiên bản) -> KIỂM TRA 2: mở app thật (--post-update), chờ app báo đã khởi động (started_ok.json).
       Lỗi ở bất kỳ bước nào -> khôi phục bản cũ và mở lại bản cũ.
  4. Kết quả ghi _update/status.json; app đọc khi mở để báo thành công / thất bại (kèm link tải tay).
Dữ liệu người dùng (thư mục data: cài đặt, log, ảnh tự chụp...) không bị đụng tới.
"""

import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import zipfile

import requests

from core import paths
from core.i18n import L
from version import APP_ID, APP_NAME, VERSION

EXE_NAME = f"{APP_ID}.exe"
PAYLOAD = (EXE_NAME, "_internal")          # những thứ được thay khi cập nhật
SELFTEST_TIMEOUT = 240
START_TIMEOUT = 150

REASONS = {
    "not_frozen": ("đang chạy mã nguồn, không phải bản đóng gói", "running from source, not the packaged app"),
    "no_package": ("bản mới chưa có gói tự cập nhật", "the new version has no auto-update package"),
    "no_write": ("không ghi được vào thư mục app (thử chạy app ở thư mục khác, vd Desktop)",
                 "cannot write to the app folder (move the app elsewhere, e.g. Desktop)"),
    "disk": ("ổ đĩa không đủ chỗ", "not enough disk space"),
    "download": ("tải gói lỗi", "download failed"),
    "checksum": ("gói tải về sai mã kiểm tra (có thể bị hỏng / bị tráo)", "the package checksum does not match (corrupt / tampered)"),
    "bad_package": ("gói tải về không đúng cấu trúc", "the package has a wrong layout"),
    "cancelled": ("đã huỷ", "cancelled"),
    "old_running": ("bản cũ không tắt", "the old version did not exit"),
    "replace": ("không thay được file (đang bị khoá?)", "could not replace files (locked?)"),
    "selftest": ("bản mới tự kiểm tra lỗi", "the new version failed its self-test"),
    "start": ("bản mới không mở được", "the new version did not start"),
    "version": ("bản mới báo sai phiên bản", "the new version reported a wrong version"),
}


class UpdateError(Exception):
    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = str(detail)


def reason_text(reason, detail=""):
    vi, en = REASONS.get(reason, (reason, reason))
    return L(vi, en) + (f" ({detail})" if detail else "")


def update_dir(app_dir=None):
    return os.path.join(app_dir or paths.APP_DIR, "_update")


def status_path(app_dir=None):
    return os.path.join(update_dir(app_dir), "status.json")


def marker_path(app_dir=None):
    return os.path.join(update_dir(app_dir), "started_ok.json")


def _log(app_dir, msg):
    try:
        os.makedirs(update_dir(app_dir), exist_ok=True)
        with open(os.path.join(update_dir(app_dir), "update.log"), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}\n")
    except OSError:
        pass


def _url_ok(url):
    u = str(url or "")
    return u.startswith("https://") or u.startswith(("http://127.0.0.1", "http://localhost"))


def unsupported_reason(info):
    """Lý do không tự cập nhật được (khoá REASONS), hoặc None nếu được."""
    if not paths.FROZEN:
        return "not_frozen"
    if not info or not _url_ok(info.get("package_url")) or not info.get("package_sha256"):
        return "no_package"
    return None


# =============================================================================== BẢN CŨ
def _check_writable(app_dir):
    d = update_dir(app_dir)
    try:
        os.makedirs(d, exist_ok=True)
        test = os.path.join(d, ".write_test")
        with open(test, "w") as f:
            f.write("ok")
        os.remove(test)
        probe = os.path.join(app_dir, ".write_test")       # thư mục app cũng phải đổi tên được file
        with open(probe, "w") as f:
            f.write("ok")
        os.replace(probe, probe + "2")
        os.remove(probe + "2")
    except OSError as e:
        raise UpdateError("no_write", app_dir) from e


def _rmtree(path, tries=10):
    for i in range(tries):
        if not os.path.exists(path):
            return
        try:
            if os.path.isdir(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
            return
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(0.5)


def _retry(fn, tries=20, delay=0.5):
    """Lặp lại khi file đang bị khoá tạm (phần mềm diệt virus, Windows Search...)."""
    for i in range(tries):
        try:
            return fn()
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(delay)


def prepare(info, progress=None, cancelled=None, app_dir=None):
    """Tải + kiểm tra + giải nén gói. Trả về thư mục chứa LordPilot.exe mới."""
    app_dir = app_dir or paths.APP_DIR
    progress = progress or (lambda done, total: None)
    cancelled = cancelled or (lambda: False)
    url = info["package_url"]
    want_sha = str(info["package_sha256"]).lower()
    want_size = int(info.get("package_size") or 0)

    _check_writable(app_dir)
    need = (want_size or 300 * 2 ** 20) * 4
    if shutil.disk_usage(app_dir).free < need:
        raise UpdateError("disk", f"{need // 2 ** 20} MB")

    d = update_dir(app_dir)
    zip_path = os.path.join(d, "package.zip")
    new_dir = os.path.join(d, "new")
    for p in (zip_path, new_dir, os.path.join(d, "old"), marker_path(app_dir)):
        _rmtree(p)

    _log(app_dir, f"tải {url}")
    sha = hashlib.sha256()
    done = 0
    try:
        with requests.get(url, stream=True, timeout=30, headers={"User-Agent": f"{APP_NAME}/{VERSION}"}) as r:
            r.raise_for_status()
            total = want_size or int(r.headers.get("content-length") or 0)
            with open(zip_path, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    if cancelled():
                        raise UpdateError("cancelled")
                    f.write(chunk)
                    sha.update(chunk)
                    done += len(chunk)
                    if want_size and done > want_size:
                        raise UpdateError("checksum", "size")
                    progress(done, total)
    except UpdateError:
        raise
    except Exception as e:
        raise UpdateError("download", e) from e

    if (want_size and done != want_size) or sha.hexdigest() != want_sha:
        _log(app_dir, f"sai checksum: {sha.hexdigest()} / {done} bytes")
        raise UpdateError("checksum", sha.hexdigest()[:12])

    try:
        with zipfile.ZipFile(zip_path) as z:
            root = os.path.realpath(new_dir)
            for m in z.infolist():
                dest = os.path.realpath(os.path.join(new_dir, m.filename))
                if dest != root and not dest.startswith(root + os.sep):
                    raise UpdateError("bad_package", m.filename)
            z.extractall(new_dir)
    except UpdateError:
        raise
    except Exception as e:
        raise UpdateError("bad_package", e) from e
    _rmtree(zip_path)

    src = find_payload(new_dir)
    if not src:
        raise UpdateError("bad_package", f"{EXE_NAME}/_internal")
    _log(app_dir, f"đã giải nén bản mới vào {src}")
    return src


def find_payload(folder):
    """Thư mục chứa LordPilot.exe + _internal (gói có thể có 1 thư mục bọc ngoài)."""
    cands = [folder] + [os.path.join(folder, n) for n in os.listdir(folder) if os.path.isdir(os.path.join(folder, n))]
    for c in cands:
        if os.path.isfile(os.path.join(c, EXE_NAME)) and os.path.isdir(os.path.join(c, "_internal")):
            return c
    return None


def launch_apply(new_root, to_version, guide_url="", download_url="", app_dir=None):
    """Mở bản mới (ở thư mục tạm) để nó tự thay thế bản cũ. Bản cũ phải thoát ngay sau đó."""
    app_dir = app_dir or paths.APP_DIR
    args = [os.path.join(new_root, EXE_NAME), "--apply-update", app_dir, str(os.getpid()),
            VERSION, to_version, guide_url or "", download_url or ""]
    _log(app_dir, f"chạy trình cập nhật: {args[0]}")
    subprocess.Popen(args, cwd=new_root, close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)


# =============================================================================== BẢN MỚI (trình cập nhật)
def _wait_pid(pid, timeout):
    """True nếu tiến trình pid đã thoát trong thời hạn."""
    SYNCHRONIZE = 0x00100000
    h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
    if not h:
        return True
    try:
        return ctypes.windll.kernel32.WaitForSingleObject(h, int(timeout * 1000)) == 0
    finally:
        ctypes.windll.kernel32.CloseHandle(h)


def write_status(app_dir, **data):
    data["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    os.makedirs(update_dir(app_dir), exist_ok=True)
    with open(status_path(app_dir), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def read_status(app_dir=None):
    try:
        with open(status_path(app_dir), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def clear_status(app_dir=None):
    try:
        os.remove(status_path(app_dir))
    except OSError:
        pass


def mark_started(app_dir=None):
    """Bản mới (--post-update) đã mở xong giao diện -> báo cho trình cập nhật."""
    try:
        os.makedirs(update_dir(app_dir), exist_ok=True)
        with open(marker_path(app_dir), "w", encoding="utf-8") as f:
            json.dump({"version": VERSION}, f)
    except OSError:
        pass


def selftest_ok(app_dir, version):
    """Chạy selftest của exe đã cài với thư mục dữ liệu THỬ riêng (không đụng dữ liệu người dùng)."""
    exe = os.path.join(app_dir, EXE_NAME)
    data = os.path.join(update_dir(app_dir), "selftest_data")
    _rmtree(data)
    env = dict(os.environ, LORDPILOT_DATA=data)
    try:
        p = subprocess.run([exe, "--selftest"], cwd=app_dir, timeout=SELFTEST_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except OSError as e:
        return False, str(e)
    try:
        with open(os.path.join(data, "logs", "selftest.txt"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return False, f"exit {p.returncode}, no selftest.txt"
    bad = []
    if not text.startswith(f"{APP_NAME} {version}"):
        bad.append("version")
    if "RESULT: OK" not in text:
        bad.append("RESULT")
    return (not bad and p.returncode == 0), "; ".join(bad) or f"exit {p.returncode}"


class Applier:
    """Các bước thay thế bản cũ (chạy trong bản mới). say(text) báo tiến trình."""

    def __init__(self, app_dir, old_pid, from_v, to_v, guide_url="", download_url="", say=None):
        self.app_dir, self.old_pid = app_dir, old_pid
        self.from_v, self.to_v = from_v, to_v
        self.guide_url, self.download_url = guide_url, download_url
        self.say = say or (lambda text: None)
        self.src = os.path.dirname(os.path.abspath(sys.executable))
        self.old_dir = os.path.join(update_dir(app_dir), "old")
        self.backed_up = []
        self.result = None

    def log(self, msg):
        _log(self.app_dir, msg)

    def run(self):
        try:
            self._run()
            write_status(self.app_dir, status="ok", **{"from": self.from_v, "to": self.to_v})
            self.result = ("ok", "", "", True)
            self.log(f"cập nhật {self.from_v} -> {self.to_v}: THÀNH CÔNG")
        except UpdateError as e:
            self.log(f"lỗi {e.reason}: {e.detail}")
            restored = self._rollback()
            write_status(self.app_dir, status="failed", reason=e.reason, detail=e.detail, rolled_back=restored,
                         guide_url=self.guide_url, download_url=self.download_url,
                         **{"from": self.from_v, "to": self.to_v})
            self.result = ("failed", e.reason, e.detail, restored)
            if restored:
                self._start_old()
        return self.result

    def _run(self):
        self.say(L("Chờ bản cũ tắt…", "Waiting for the old version to exit…"))
        if not _wait_pid(self.old_pid, 60):
            raise UpdateError("old_running")
        time.sleep(0.5)

        self.say(L("Cất bản cũ…", "Backing up the old version…"))
        _rmtree(self.old_dir)
        os.makedirs(self.old_dir)
        try:
            for name in PAYLOAD:
                cur = os.path.join(self.app_dir, name)
                if os.path.exists(cur):
                    _retry(lambda c=cur, n=name: os.replace(c, os.path.join(self.old_dir, n)))
                    self.backed_up.append(name)
        except OSError as e:
            raise UpdateError("replace", e) from e

        self.say(L("Chép bản mới…", "Copying the new version…"))
        try:
            _retry(lambda: shutil.copytree(os.path.join(self.src, "_internal"),
                                           os.path.join(self.app_dir, "_internal"), dirs_exist_ok=True), tries=5)
            _retry(lambda: shutil.copy2(os.path.join(self.src, EXE_NAME), os.path.join(self.app_dir, EXE_NAME)))
        except OSError as e:
            raise UpdateError("replace", e) from e

        self.say(L("Bản mới tự kiểm tra…", "The new version is self-testing…"))
        ok, detail = selftest_ok(self.app_dir, self.to_v)
        self.log(f"selftest: {'OK' if ok else 'LỖI'} {detail}")
        if not ok:
            raise UpdateError("selftest", detail)

        self.say(L("Mở bản mới…", "Starting the new version…"))
        mk = marker_path(self.app_dir)
        _rmtree(mk)
        try:
            proc = subprocess.Popen([os.path.join(self.app_dir, EXE_NAME), "--post-update"], cwd=self.app_dir,
                                    close_fds=True, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        except OSError as e:
            raise UpdateError("start", e) from e
        t0 = time.time()
        while time.time() - t0 < START_TIMEOUT:
            if os.path.exists(mk):
                try:
                    with open(mk, encoding="utf-8") as f:
                        v = json.load(f).get("version")
                except (OSError, ValueError):
                    v = None
                if v != self.to_v:
                    proc.kill()
                    raise UpdateError("version", v)
                return
            if proc.poll() is not None:
                raise UpdateError("start", f"exit {proc.returncode}")
            time.sleep(0.5)
        proc.kill()
        raise UpdateError("start", "timeout")

    def _rollback(self):
        """Đưa bản cũ trở lại. True nếu thành công."""
        if not self.backed_up:
            return True
        self.say(L("Lỗi - đang khôi phục bản cũ…", "Failed - restoring the old version…"))
        try:
            for name in PAYLOAD:
                cur = os.path.join(self.app_dir, name)
                if name in self.backed_up and os.path.exists(cur):
                    _retry(lambda c=cur: _rmtree(c), tries=5)
            for name in self.backed_up:
                _retry(lambda n=name: os.replace(os.path.join(self.old_dir, n), os.path.join(self.app_dir, n)))
            self.log("đã khôi phục bản cũ")
            return True
        except OSError as e:
            self.log(f"KHÔNG khôi phục được bản cũ: {e}")
            return False

    def _start_old(self):
        try:
            subprocess.Popen([os.path.join(self.app_dir, EXE_NAME)], cwd=self.app_dir, close_fds=True,
                             creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        except OSError as e:
            self.log(f"không mở lại được bản cũ: {e}")


def _settings_lang(app_dir):
    for p in (os.path.join(app_dir, "data", "settings.json"),
              os.path.join(os.environ.get("LOCALAPPDATA", ""), APP_ID, "settings.json")):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f).get("ui_lang", "vi")
        except (OSError, ValueError):
            continue
    return "vi"


def apply_main(argv):
    """LordPilot.exe --apply-update <app_dir> <pid> <from> <to> [guide_url] [download_url]"""
    import tkinter as tk
    import webbrowser

    from core.i18n import set_language

    i = argv.index("--apply-update")
    args = argv[i + 1:] + ["", ""]
    app_dir, pid, from_v, to_v, guide_url, download_url = args[:6]
    set_language(_settings_lang(app_dir))

    root = tk.Tk()
    root.title(APP_NAME)
    root.geometry("460x170")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    head = tk.Label(root, text=L(f"Đang cập nhật {APP_NAME} lên {to_v}", f"Updating {APP_NAME} to {to_v}"),
                    font=("Segoe UI", 12, "bold"))
    head.pack(pady=(18, 8))
    msg = tk.Label(root, text="…", font=("Segoe UI", 10), wraplength=420, justify="center")
    msg.pack(padx=12)
    btns = tk.Frame(root)
    btns.pack(pady=12)

    def say(text):
        root.after(0, lambda: msg.configure(text=text))

    ap = Applier(app_dir, pid, from_v, to_v, guide_url, download_url, say=say)

    def finished():
        res = ap.result
        if res[0] == "ok" or res[3]:     # thành công, hoặc đã khôi phục + mở lại bản cũ (bản cũ sẽ báo lỗi)
            root.destroy()
            return
        head.configure(text=L("Cập nhật thất bại", "Update failed"), fg="#dc2626")
        msg.configure(text=L(f"Không khôi phục được bản cũ. Hãy tải lại app bằng tay rồi giải nén vào {app_dir} "
                             f"(giữ thư mục data).",
                             f"Could not restore the old version. Download the app manually and unzip it into {app_dir} "
                             f"(keep the data folder)."))
        root.geometry("520x220")
        url = guide_url or download_url
        if url:
            tk.Button(btns, text=L("Mở trang tải", "Open the download page"),
                      command=lambda: webbrowser.open(url)).pack(side="left", padx=6)
        tk.Button(btns, text=L("Đóng", "Close"), command=root.destroy).pack(side="left", padx=6)

    def work():
        ap.run()
        root.after(0, finished)

    threading.Thread(target=work, daemon=True).start()
    root.mainloop()
