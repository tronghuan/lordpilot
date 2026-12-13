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


def run_as_user(exe, user, password, domain="."):
    """Chạy exe dưới user Windows khác (như "Run as different user"). Trả về PID."""
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(si)
    pi = PROCESS_INFORMATION()
    cmd = ctypes.create_unicode_buffer(f'"{exe}"')
    if "\\" in user:
        domain, user = user.split("\\", 1)
    ok = advapi32.CreateProcessWithLogonW(user, domain, password, LOGON_WITH_PROFILE, None, cmd,
                                          CREATE_NEW_CONSOLE | CREATE_UNICODE_ENVIRONMENT, None,
                                          os.path.dirname(exe), ctypes.byref(si), ctypes.byref(pi))
    if not ok:
        err = ctypes.get_last_error()
        raise OSError(err, ctypes.FormatError(err).strip())
    kernel32.CloseHandle(pi.hThread)
    kernel32.CloseHandle(pi.hProcess)
    return pi.dwProcessId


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
