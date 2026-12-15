"""
Mở game nhiều tài khoản: mỗi tài khoản game chạy dưới 1 user Windows riêng (game chỉ cho 1
tài khoản / user Windows). Chạy game bằng user khác = "Run as different user"
(CreateProcessWithLogonW). Mật khẩu lưu mã hoá DPAPI: chỉ user Windows này trên máy này giải được.
"""

import base64
import ctypes
import logging
import os
import subprocess
import time
import uuid
from ctypes import wintypes

import win32crypt

from core import settings as settings_mod, windows
from core.i18n import L

log = logging.getLogger("launcher")
FEATURE = "launcher"
JOB_NAME = "launcher"
DEFAULTS = {"accounts": [], "delay": 3}


# ======================================================================== mật khẩu
def protect(text):
    if not text:
        return ""
    blob = win32crypt.CryptProtectData(text.encode("utf-8"), "LordPilot", None, None, None, 0)
    return base64.b64encode(blob).decode("ascii")


def unprotect(data):
    if not data:
        return ""
    try:
        return win32crypt.CryptUnprotectData(base64.b64decode(data), None, None, None, 0)[1].decode("utf-8")
    except Exception:
        return ""


# ======================================================================== cấu hình
def cfg(ctx):
    return settings_mod.feature(ctx.settings, FEATURE, DEFAULTS)


def new_account(user, password="", note=""):
    return {"id": uuid.uuid4().hex[:8], "user": user, "pw": protect(password), "note": note, "selected": True}


def is_me(user):
    return not user or user.lower() == windows.current_user().lower()


def all_rows(ctx):
    """User Windows hiện tại (luôn có) + các tài khoản đã thêm."""
    c = cfg(ctx)
    me = windows.current_user()
    rows = [a for a in c["accounts"] if not is_me(a["user"])]
    mine = next((a for a in c["accounts"] if is_me(a["user"])), None)
    if mine is None:
        mine = {"id": "me", "user": me, "pw": "", "note": "", "selected": True}
        c["accounts"].insert(0, mine)
    return [mine] + rows


# ======================================================================== chạy game
LOGON_WITH_PROFILE = 0x1
CREATE_NEW_CONSOLE = 0x10
CREATE_UNICODE_ENVIRONMENT = 0x400


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                ("lpReserved2", ctypes.POINTER(ctypes.c_byte)), ("hStdInput", wintypes.HANDLE),
                ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


CREATE_NO_WINDOW = 0x08000000
STARTF_USESHOWWINDOW = 0x1


def _logon_process(exe, args, user, password, domain=".", hidden=False):
    """CreateProcessWithLogonW (nạp profile của user). Trả về (PID, handle tiến trình - người gọi tự đóng)."""
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(si)
    flags = CREATE_UNICODE_ENVIRONMENT | (CREATE_NO_WINDOW if hidden else CREATE_NEW_CONSOLE)
    if hidden:
        si.dwFlags, si.wShowWindow = STARTF_USESHOWWINDOW, 0
    pi = PROCESS_INFORMATION()
    cmd = ctypes.create_unicode_buffer(f'"{exe}"' + (f" {args}" if args else ""))
    if "\\" in user:
        domain, user = user.split("\\", 1)
    ok = advapi32.CreateProcessWithLogonW(user, domain, password, LOGON_WITH_PROFILE, None, cmd, flags, None,
                                          os.path.dirname(exe), ctypes.byref(si), ctypes.byref(pi))
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(err, ctypes.FormatError(err).strip())
    kernel32.CloseHandle(pi.hThread)
    return pi.dwProcessId, pi.hProcess


def run_as_user(exe, user, password, domain="."):
    """Chạy exe dưới user Windows khác (như "Run as different user"). Trả về PID."""
    pid, handle = _logon_process(exe, "", user, password, domain)
    ctypes.windll.kernel32.CloseHandle(handle)
    return pid


def launch(install, acc):
    """Mở game cho 1 tài khoản. Lỗi -> OSError (vd 1326 = sai user / mật khẩu)."""
    if is_me(acc["user"]):
        p = subprocess.Popen([install.exe], cwd=os.path.dirname(install.exe), close_fds=True)
        return p.pid
    pw = unprotect(acc.get("pw", ""))
    if not pw:
        raise OSError(1326, L("chưa có mật khẩu", "no password saved"))
    return run_as_user(install.exe, acc["user"], pw)


def running_users():
    return {(p.user or "").lower() for p in windows.game_processes()}


def is_running(acc, running=None):
    running = running_users() if running is None else running
    return (acc["user"] or windows.current_user()).lower() in running


def close(acc):
    """Tắt game của tài khoản. Trả về (số đã tắt, số không tắt được)."""
    user = (acc["user"] or windows.current_user()).lower()
    done = failed = 0
    for p in windows.game_processes():
        if (p.user or "").lower() != user:
            continue
        r = subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, text=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        if r.returncode == 0:
            done += 1
        else:
            failed += 1
            log.warning(f"[{acc['user']}] taskkill PID {p.pid}: {(r.stderr or r.stdout).strip()}")
    return done, failed


def wait_window(acc, timeout=90):
    """Chờ cửa sổ game của tài khoản hiện ra (True nếu thấy)."""
    end = time.time() + timeout
    while time.time() < end:
        if windows.find_window_of_user(acc["user"]):
            return True
        time.sleep(1)
    return False


# ======================================================================== user Windows
def user_exists(name):
    import win32net
    try:
        win32net.NetUserGetInfo(None, name, 0)
        return True
    except Exception:
        return False


def create_windows_user(name, password):
    """
    Tạo user Windows (Windows hỏi quyền admin 1 lần): mật khẩu không hết hạn, thuộc nhóm Users
    (theo SID nên đúng trên Windows mọi ngôn ngữ). Trả về True nếu tạo xong.
    """
    from win32com.shell import shell, shellcon
    import win32con
    import win32event
    import win32process

    def q(s):
        return "'" + s.replace("'", "''") + "'"

    script = (f"$p = ConvertTo-SecureString {q(password)} -AsPlainText -Force; "
              f"New-LocalUser -Name {q(name)} -Password $p -PasswordNeverExpires -AccountNeverExpires "
              f"-Description 'LordPilot game account' -ErrorAction Stop | Out-Null; "
              f"Add-LocalGroupMember -SID 'S-1-5-32-545' -Member {q(name)} -ErrorAction SilentlyContinue")
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")   # khỏi lo dấu " trong mật khẩu
    info = shell.ShellExecuteEx(fMask=shellcon.SEE_MASK_NOCLOSEPROCESS, lpVerb="runas", lpFile="powershell.exe",
                                lpParameters=f"-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -EncodedCommand {encoded}",
                                nShow=win32con.SW_HIDE)
    h = info["hProcess"]
    win32event.WaitForSingleObject(h, 60000)
    code = win32process.GetExitCodeProcess(h)
    return code == 0 and user_exists(name)


def profile_dir(user):
    """Thư mục profile của user Windows (C:\\Users\\<user>), None nếu user chưa đăng nhập lần nào."""
    import win32security
    import winreg
    try:
        sid = win32security.ConvertSidToStringSid(win32security.LookupAccountName(None, user)[0])
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\ProfileList\\" + sid)
        path = os.path.expandvars(winreg.QueryValueEx(key, "ProfileImagePath")[0])
    except Exception:
        return None
    return path if os.path.isdir(path) else None


def ensure_profile(user, password, timeout=60):
    """
    Tạo profile (C:\\Users\\<user>) như lần đăng nhập đầu: chạy ngầm "cmd /c exit" dưới user đó
    (LOGON_WITH_PROFILE). Không cần quyền admin. Trả về đường dẫn profile, None nếu không tạo được.
    """
    if profile_dir(user):
        return profile_dir(user)
    cmd = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
    pid, handle = _logon_process(cmd, "/c exit", user, password, hidden=True)
    import win32event
    try:
        win32event.WaitForSingleObject(handle, timeout * 1000)
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)
    end = time.time() + 10
    while time.time() < end and not profile_dir(user):
        time.sleep(0.5)
    path = profile_dir(user)
    if path:
        log.info(L(f"[{user}] Đã tạo thư mục profile {path}.", f"[{user}] Profile folder created: {path}."))
    return path


# ======================================================================== dữ liệu game (tài nguyên tải về)
# Game tải ~2-9GB tài nguyên về thư mục tạm của TỪNG user Windows (Unity temporaryCachePath):
#   %LOCALAPPDATA%\Temp\topgamesinc\Evony_ The King's Return\AssetsBundles ...
# Chỉ copy thư mục này (không copy LocalLow / registry - chỗ đó có thông tin đăng nhập tài khoản game).
COPY_GAME_DATA = False          # TẠM TẮT (chưa đúng ý người dùng): bấm Mở không copy tài nguyên game sang user khác
CACHE_PARENT = r"AppData\Local\Temp\topgamesinc"
CACHE_SKIP = ("DownloadTemp",)
DISK_SPARE = 2 << 30            # chừa lại ít nhất 2GB trống sau khi copy


def my_cache():
    """Thư mục tài nguyên game của user hiện tại (có AssetsBundles), None nếu chưa có."""
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Temp", "topgamesinc")
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return None
    for name in names:
        path = os.path.join(base, name)
        if name.lower().startswith("evony") and os.path.isdir(os.path.join(path, "AssetsBundles")):
            return path
    return None


def cache_target(user, src=None):
    """Thư mục tài nguyên game tương ứng ở user khác, None nếu user chưa có profile / mình chưa có tài nguyên."""
    src = src or my_cache()
    prof = profile_dir(user)
    if not src or not prof:
        return None
    return os.path.join(prof, CACHE_PARENT, os.path.basename(src))


def needs_cache(user):
    """User khác chưa có tài nguyên game (mà mình có) -> nên copy sang. os.path.exists đi xuyên được thư mục user khác."""
    if is_me(user):
        return False
    dst = cache_target(user)
    return bool(dst) and not os.path.exists(os.path.join(dst, "AssetsBundles"))


def folder_size(path):
    """(số file, tổng byte) của thư mục, bỏ các thư mục CACHE_SKIP."""
    n = size = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in CACHE_SKIP]
        for f in files:
            try:
                size += os.path.getsize(os.path.join(root, f))
                n += 1
            except OSError:
                pass
    return n, size


def copy_cache(user, log_path, progress=None):
    """
    Copy tài nguyên game của user hiện tại sang user khác (Windows hỏi quyền admin 1 lần - ghi vào thư mục
    user khác cần quyền admin). robocopy chạy ẩn, ghi log từng file -> progress(byte đã copy, tổng byte).
    File copy sang nhận quyền theo thư mục profile của user kia + đổi chủ sở hữu thành user đó.
    Trả về (True, "") hoặc (False, lý do); từ chối quyền admin -> PermissionError.
    """
    import re
    import shutil
    from win32com.shell import shell, shellcon
    import win32con
    import win32event
    import win32process

    src = my_cache()
    dst = cache_target(user, src)
    if not src:
        return False, L("máy này chưa có tài nguyên game (user hiện tại chưa mở game lần nào)",
                        "no game data on this PC yet (the current user never opened the game)")
    if not dst:
        return False, L("user chưa có profile", "the user has no profile yet")
    total = folder_size(src)[1]
    free = shutil.disk_usage(os.path.dirname(profile_dir(user)) or "C:\\").free
    if free < total + DISK_SPARE:
        return False, L(f"ổ đĩa không đủ chỗ (cần {total / 2**30:.1f}GB, còn {free / 2**30:.1f}GB)",
                        f"not enough disk space (need {total / 2**30:.1f}GB, {free / 2**30:.1f}GB free)")

    def q(s):
        return "'" + s.replace("'", "''") + "'"

    try:
        os.remove(log_path)
    except OSError:
        pass
    script = (f"robocopy {q(src)} {q(dst)} /E /COPY:DAT /DCOPY:T /MT:16 /R:1 /W:1 /BYTES /NP /NDL /NJH /NJS "
              f"/XD {' '.join(q(os.path.join(src, d)) for d in CACHE_SKIP)} /UNILOG:{q(log_path)} | Out-Null; "
              f"$rc = $LASTEXITCODE; "
              f"icacls {q(dst)} /setowner {q(user)} /T /C /Q | Out-Null; "
              f"if ($rc -ge 8) {{ exit $rc }} else {{ exit 0 }}")
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        info = shell.ShellExecuteEx(fMask=shellcon.SEE_MASK_NOCLOSEPROCESS, lpVerb="runas", lpFile="powershell.exe",
                                    lpParameters=f"-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -EncodedCommand {encoded}",
                                    nShow=win32con.SW_HIDE)
    except Exception as e:                       # 1223 = người dùng bấm "Không" ở hộp thoại quyền admin
        if getattr(e, "winerror", 0) == 1223:
            raise PermissionError(L("không được cấp quyền admin", "admin permission was declined"))
        return False, str(e)
    h = info["hProcess"]
    num = re.compile(r"\s(\d+)\s+[A-Za-z]:\\")
    while win32event.WaitForSingleObject(h, 1000) == win32event.WAIT_TIMEOUT:
        if progress:
            done = 0
            try:
                with open(log_path, encoding="utf-16", errors="ignore") as f:
                    for line in f:
                        m = num.search(line)
                        if m:
                            done += int(m.group(1))
            except OSError:
                pass
            progress(min(done, total), total)
    code = win32process.GetExitCodeProcess(h)
    if code != 0:
        return False, L(f"robocopy lỗi {code} (xem {log_path})", f"robocopy failed with {code} (see {log_path})")
    log.info(L(f"[{user}] Đã copy tài nguyên game ({total / 2**30:.1f}GB) -> {dst}",
               f"[{user}] Game data copied ({total / 2**30:.1f}GB) -> {dst}"))
    return True, ""


def prepare(acc, progress=None):
    """
    Trước khi mở game cho user khác: chưa có profile -> tạo; chưa có tài nguyên game -> copy từ user hiện tại
    (khỏi tải lại vài GB). Người dùng từ chối quyền admin -> nhớ lại, lần sau không hỏi nữa (game tự tải).
    Trả về lý do khi không copy được ("" = ổn / không cần). Sai mật khẩu -> OSError như launch().
    """
    from core.paths import LOG_DIR
    user = acc["user"]
    pw = unprotect(acc.get("pw", ""))
    if is_me(user) or not pw:
        return ""
    if not profile_dir(user) and not ensure_profile(user, pw):
        return L("không tạo được thư mục profile", "could not create the profile folder")
    if acc.get("cache_skip") or not needs_cache(user):
        return ""
    os.makedirs(LOG_DIR, exist_ok=True)
    try:
        ok, why = copy_cache(user, os.path.join(LOG_DIR, f"copy_{user}.log"), progress)
    except PermissionError as e:
        acc["cache_skip"] = True
        ok, why = False, str(e)
    if not ok:
        log.warning(L(f"[{user}] Không copy được tài nguyên game: {why} - game sẽ tự tải.",
                      f"[{user}] Could not copy the game data: {why} - the game will download it."))
    return why


def local_users():
    """User Windows thường trên máy (bỏ user đang dùng, user bị khoá, Administrator / Guest... có sẵn)."""
    import win32net
    me = windows.current_user().lower()
    out, resume = [], 0
    while True:
        rows, _total, resume = win32net.NetUserEnum(None, 20, 0, resume)
        for u in rows:
            if u["user_id"] < 1000 or u["flags"] & 0x2 or u["name"].lower() == me:   # 0x2 = UF_ACCOUNTDISABLE
                continue
            out.append(u["name"])
        if not resume:
            break
    return sorted(out, key=_natural)


def _natural(name):
    import re
    return [int(s) if s.isdigit() else s.lower() for s in re.split(r"(\d+)", name)]


def check_password(user, password):
    """
    Thử đăng nhập user Windows (không mở gì). Trả về (ok, lý do): ok = True / False, hoặc None khi
    không biết được (vd user không có quyền đăng nhập trực tiếp - vẫn có thể mở game được).
    """
    import win32con
    import win32security
    domain = "."
    if "\\" in user:
        domain, user = user.split("\\", 1)
    try:
        h = win32security.LogonUser(user, domain, password, win32con.LOGON32_LOGON_INTERACTIVE,
                                    win32con.LOGON32_PROVIDER_DEFAULT)
        h.Close()
        return True, ""
    except win32security.error as e:
        code = e.winerror
        if code == 1326:
            return False, L("sai mật khẩu", "wrong password")
        if code == 1327:
            return False, L("user không có mật khẩu", "the user has no password")
        if code == 1331:
            return False, L("user bị khoá", "the user is disabled")
        if code == 1909:
            return False, L("user tạm bị khoá do nhập sai nhiều lần", "the user is locked out")
        return None, e.strerror


def close_all():
    """Tắt mọi game đang chạy trên máy (mọi user). Trả về (số đã tắt, số không tắt được)."""
    done = failed = 0
    for p in windows.game_processes():
        r = subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, text=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        if r.returncode == 0:
            done += 1
        else:
            failed += 1
            log.warning(f"[{p.user or '?'}] taskkill PID {p.pid}: {(r.stderr or r.stdout).strip()}")
    return done, failed
