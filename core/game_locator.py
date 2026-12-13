"""
game_locator.py
===============
Tự tìm game đã cài trên máy, không cần người dùng nhập đường dẫn.

Bộ cài game: <thư mục gốc>\\launcher.exe + <thư mục gốc>\\Game\\<số bản>\\evony.exe.
Game tự cập nhật -> có thư mục số mới (vd 398501 -> 403383): luôn lấy bản số lớn nhất.

Thứ tự tìm (gộp kết quả, bỏ trùng; đường dẫn người dùng tự chọn luôn đứng đầu):
  1. game đang chạy (đường dẫn exe của tiến trình - chắc chắn đúng nhất)
  2. registry (mục gỡ cài đặt có tên "Evony")
  3. shortcut trên Desktop / Start Menu
  4. các thư mục hay gặp trên mọi ổ đĩa
"""

import ctypes
import glob
import logging
import os
import string
import winreg
from ctypes import wintypes
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

GAME_EXE = "evony.exe"
LAUNCHER_EXE = "launcher.exe"
NAME_HINT = "evony"

SOURCE_ORDER = {"manual": 0, "running": 1, "last_seen": 2, "registry": 3, "shortcut": 4, "scan": 5}


@dataclass
class GameInstall:
    exe: str                     # đường dẫn evony.exe (bản mới nhất)
    root: str                    # thư mục gốc (chứa launcher.exe nếu có)
    launcher: str = ""
    build: str = ""              # tên thư mục bản game, vd "403383"
    sources: list = field(default_factory=list)

    @property
    def best_source(self):
        return min(self.sources, key=lambda s: SOURCE_ORDER.get(s, 9)) if self.sources else "scan"


# ----------------------------------------------------------------------------- tiện ích
def _build_number(folder):
    name = os.path.basename(os.path.normpath(folder))
    return int(name) if name.isdigit() else -1


def resolve_install(path):
    """
    Từ 1 đường dẫn bất kỳ (evony.exe, launcher.exe, thư mục gốc, thư mục Game\\<bản>)
    -> GameInstall của bản game MỚI NHẤT trong cùng bộ cài, hoặc None.
    """
    if not path:
        return None
    path = os.path.normpath(os.path.expandvars(path.strip().strip('"')))
    folder = path if os.path.isdir(path) else os.path.dirname(path)
    if not os.path.isdir(folder):
        return None

    # leo lên tối đa 3 cấp tìm thư mục gốc (có launcher.exe hoặc thư mục Game)
    root, cur = None, folder
    for _ in range(4):
        if os.path.isfile(os.path.join(cur, LAUNCHER_EXE)) or os.path.isdir(os.path.join(cur, "Game")):
            root = cur
            break
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent

    candidates = []
    if root:
        candidates += glob.glob(os.path.join(root, "Game", "*", GAME_EXE))
        candidates += glob.glob(os.path.join(root, "Game", GAME_EXE))
        candidates += glob.glob(os.path.join(root, GAME_EXE))
    if not candidates and os.path.isfile(os.path.join(folder, GAME_EXE)):
        candidates.append(os.path.join(folder, GAME_EXE))
        root = root or folder
    if not candidates:
        return None

    def key(exe):
        d = os.path.dirname(exe)
        return (_build_number(d), os.path.getmtime(exe))

    exe = max(candidates, key=key)
    launcher = os.path.join(root, LAUNCHER_EXE)
    build = os.path.basename(os.path.dirname(exe))
    return GameInstall(exe=exe, root=root, launcher=launcher if os.path.isfile(launcher) else "",
                       build=build if build.isdigit() else "")


# ----------------------------------------------------------------------------- 4 nguồn
def _process_image_path(pid):
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        k32.CloseHandle(h)


def from_running():
    from core import windows   # tránh import vòng
    out = []
    for p in windows.game_processes():
        path = _process_image_path(p.pid)
        if path:
            out.append(path)
    return out


def from_registry():
    out = []
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, sub in roots:
        try:
            base = winreg.OpenKey(hive, sub)
        except OSError:
            continue
        with base:
            for i in range(winreg.QueryInfoKey(base)[0]):
                try:
                    with winreg.OpenKey(base, winreg.EnumKey(base, i)) as k:
                        name = _reg_value(k, "DisplayName")
                        if NAME_HINT not in name.lower():
                            continue
                        for v in ("InstallLocation", "DisplayIcon", "UninstallString"):
                            val = _reg_value(k, v)
                            if val:
                                out.append(val.split('"')[1] if val.startswith('"') else val.split(" uninstall")[0])
                except OSError:
                    continue
    return out


def _reg_value(key, name):
    try:
        val = winreg.QueryValueEx(key, name)[0]
        return str(val).split(",")[0].strip() if val else ""
    except OSError:
        return ""


def from_shortcuts():
    folders = [
        os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Desktop"),
        os.path.join(os.path.expanduser("~"), "Desktop"),
        os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
        os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
    ]
    links = []
    for f in folders:
        if os.path.isdir(f):
            links += [p for p in glob.glob(os.path.join(f, "**", "*.lnk"), recursive=True)
                      if NAME_HINT in os.path.basename(p).lower()]
    if not links:
        return []
    out = []
    try:
        import pythoncom
        from win32com.client import Dispatch
        pythoncom.CoInitialize()
        shell = Dispatch("WScript.Shell")
        for p in links:
            try:
                target = shell.CreateShortcut(p).TargetPath
                if target:
                    out.append(target)
            except Exception:
                continue
    except Exception as e:
        log.debug(f"Đọc shortcut lỗi: {e}")
    return out


def _fixed_drives():
    drives = []
    bitmask = ctypes.windll.kernel32.GetLogicalDrives()
    for i, letter in enumerate(string.ascii_uppercase):
        if bitmask & (1 << i):
            root = f"{letter}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:   # DRIVE_FIXED
                drives.append(root)
    return drives


SCAN_SUBDIRS = [
    r"Evony",
    r"Games\Evony",
    r"Game\Evony",
    r"Program Files\TopGames\Evony",
    r"Program Files (x86)\TopGames\Evony",
    r"Program Files\Evony",
    r"Program Files (x86)\Evony",
    r"TopGames\Evony",
]


def from_scan():
    out = []
    for d in _fixed_drives():
        for sub in SCAN_SUBDIRS:
            p = os.path.join(d, sub)
            if os.path.isdir(p):
                out.append(p)
    local = os.environ.get("LOCALAPPDATA", "")
    for sub in (r"TopGames\Evony", r"Evony", r"Programs\Evony"):
        p = os.path.join(local, sub)
        if os.path.isdir(p):
            out.append(p)
    return out


# ----------------------------------------------------------------------------- tổng hợp
def find_installs(manual="", last_seen=""):
    """
    Mọi bộ cài tìm được, tốt nhất trước: chọn tay > đang chạy > lần trước thấy game chạy >
    bản game mới hơn > registry > shortcut > quét ổ đĩa.
    (Máy có thể có nhiều bộ cài, vd 1 bộ cũ trong Program Files, 1 bộ đang chơi ở ổ D.)
    """
    found = {}

    def add(path, source):
        inst = resolve_install(path)
        if inst is None:
            return
        key = os.path.normcase(inst.exe)
        if key in found:
            if source not in found[key].sources:
                found[key].sources.append(source)
        else:
            inst.sources.append(source)
            found[key] = inst

    if manual:
        add(manual, "manual")
    if last_seen:
        add(last_seen, "last_seen")
    for name, fn in (("running", from_running), ("registry", from_registry),
                     ("shortcut", from_shortcuts), ("scan", from_scan)):
        try:
            for p in fn():
                add(p, name)
        except Exception as e:
            log.warning(f"Tìm game ({name}) lỗi: {e}")

    def rank(inst):
        src = SOURCE_ORDER.get(inst.best_source, 9)
        pinned = src if src <= SOURCE_ORDER["last_seen"] else 9
        return (pinned, -_build_number(os.path.dirname(inst.exe)), src)

    return sorted(found.values(), key=rank)


def best_install(manual="", last_seen=""):
    installs = find_installs(manual, last_seen)
    return installs[0] if installs else None
