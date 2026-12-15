"""
Nhận quà VIP hằng ngày cho nhiều tài khoản (tài khoản = các dòng ở "Mở game nhiều tài khoản").

Mỗi ngày (mặc định 00:05, lịch Windows gọi `LordPilot.exe --daily-vip`, chạy được cả khi app
đang tắt), lần lượt từng tài khoản được chọn:
  1. Game của user đó đang mở -> dùng luôn; chưa mở -> mở game, chờ cửa sổ.
  2. (tùy chọn) rương "Viễn Chinh" -> "Nhận".
  3. Rương "Phần thưởng" (khung 0h-1h có phần thưởng VIP) -> "Nhận Tất cả".
     Nhấn rương mà không thấy nút nhận (quảng cáo che) -> nhấn Close / Back rồi thử lại.
     Không nhấn Esc: ở màn hình chính Esc mở hộp thoại thoát game.
  4. Đóng game của user đó rồi mới sang tài khoản kế (1 game 1 lúc).
Rương chỉ hiện khi có phần thưởng: không thấy sau 60 giây -> BỎ QUA (không thử lại).
Lỗi khác -> thử lại sau khi chạy hết lượt (tối đa 2 lần), miễn còn trong khung giờ.
Mỗi lần thử ghi 1 dòng vào DATA/daily_vip/history/<ngày>.csv; đã nhận hôm nay -> bỏ qua.
"""

import base64
import csv
import ctypes
import datetime as dt
import logging
import os
import subprocess
import sys
import time

from core import jobs, notify, paths, windows
from core import settings as settings_mod
from core.i18n import L
from features.common import Session, Stopped, Tagged, WindowGone, history_dir

log = logging.getLogger("daily_vip")
FEATURE = "daily_vip"
JOB_NAME = "daily_vip"
TASK_NAME = "LordPilot Daily VIP"
DEFAULTS = {"accounts": {}, "time": "00:05", "end": "01:00", "close_after": True}

OK, SKIP, FAIL = "OK", "SKIP", "FAIL"
LOAD_TIMEOUT = 60            # chờ rương tối đa (tính cả lúc game load); không thấy -> bỏ qua
CLAIM_WAIT = 5               # nhấn rương rồi chờ nút nhận tối đa
MAX_CHEST_CLICKS = 4
MAX_ATTEMPTS = 2
MIN_MINUTES_LEFT = 3         # còn ít hơn bấy nhiêu phút tới hết khung giờ -> không mở thêm tài khoản
SKIP_GRACE = 10              # Viễn Chinh: đã vào game (thấy rương Phần thưởng) mà 10s chưa thấy -> bỏ qua
UI_WAIT = 1.5

PHAN_THUONG = {"id": "reward", "icon": "PhanThuong", "claim": "NhanTatCa", "icon_t": 0.75, "claim_t": 0.80,
               "name": ("Phần thưởng", "Rewards")}
VIEN_CHINH = {"id": "expedition", "icon": "VienChinh", "claim": "Nhan", "icon_t": 0.75, "claim_t": 0.80,
              "name": ("Viễn Chinh", "Expedition"), "skip_if": "PhanThuong"}
POPUP_BUTTONS = ("Close", "Back")


def cfg(ctx):
    return settings_mod.feature(ctx.settings, FEATURE, DEFAULTS)


def acc_cfg(c, acc_id):
    return c["accounts"].setdefault(acc_id, {"on": True, "vien_chinh": False})


def running():
    return bool(jobs.running(JOB_NAME))


def start(ctx, now=False, force=False):
    if running():
        return None
    return jobs.start(JOB_NAME, lambda job: run(ctx, job, now=now, force=force))


def stop():
    for j in jobs.running(JOB_NAME):
        j.stop()


# ======================================================================== lịch sử
def history_file(day=None):
    return os.path.join(history_dir(FEATURE), f"{day or dt.date.today()}.csv")


def record(user, result, attempt, note):
    path = history_file()
    new = not os.path.exists(path)
    now = dt.datetime.now()
    with open(path, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "time", "user", "result", "attempt", "note"])
        w.writerow([now.date().isoformat(), now.strftime("%H:%M:%S"), user, result, attempt, note])


def history(day=None):
    try:
        with open(history_file(day), newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def done_today():
    return {r["user"].lower() for r in history() if r["result"] == OK}


# ======================================================================== máy
def screen_locked():
    user32 = ctypes.windll.user32
    h = user32.OpenInputDesktop(0, False, 0x0100)
    if not h:
        return True
    user32.CloseDesktop(h)
    return False


def keep_awake(on=True):
    flags = 0x80000000 | (0x1 | 0x2 if on else 0)
    ctypes.windll.kernel32.SetThreadExecutionState(flags)


def _today_at(hhmm):
    h, m = (int(x) for x in hhmm.split(":"))
    return dt.datetime.combine(dt.date.today(), dt.time(h, m))


# ======================================================================== nhận thưởng 1 cửa sổ
class Claimer(Session):
    def _btn(self, name, thresh, screen):
        m, _b, _s = self.match(name, thresh, screen)
        return self.vision.to_screen(self.gw, m) if m else None

    def close_popup(self, screen):
        for name in POPUP_BUTTONS:
            pos = self._btn(name, 0.80, screen)
            if pos:
                self.click(pos, name, wait=UI_WAIT)
                return True
        return False

    def tidy_up(self):
        self.sleep(UI_WAIT)
        for _ in range(3):
            if not self.close_popup(self.shot()):
                break

    def wait_claim(self, task):
        end = time.time() + CLAIM_WAIT
        while True:
            pos = self._btn(task["claim"], task["claim_t"], self.shot())
            if pos or time.time() >= end:
                return pos
            self.sleep(0.5)

    def claim(self, task, deadline):
        """(OK / SKIP / FAIL, ghi chú) cho 1 việc nhận (rương -> nút nhận)."""
        name = L(*task["name"])
        start = time.time()
        end = min(start + LOAD_TIMEOUT, deadline.timestamp())
        clicks, claimed, seen, other_since = 0, False, False, None
        self.log.info(L(f"  [{name}] Chờ rương (tối đa {LOAD_TIMEOUT}s)…", f"  [{name}] Waiting for the chest (max {LOAD_TIMEOUT}s)…"))
        while time.time() < end:
            screen = self.shot()
            pos = self._btn(task["claim"], task["claim_t"], screen)
            if pos:
                self.click(pos, L("nút nhận", "claim button"), wait=UI_WAIT)
                claimed = True
                self.tidy_up()
                continue
            icon = self._btn(task["icon"], task["icon_t"], screen)
            if not icon and claimed:
                return OK, L(f"{name}: đã nhận", f"{name}: claimed")
            if icon:
                if not seen:
                    seen = True
                    self.log.info(L(f"  [{name}] Thấy rương sau {time.time() - start:.0f}s.", f"  [{name}] Chest seen after {time.time() - start:.0f}s."))
                if clicks >= MAX_CHEST_CLICKS:
                    break
                clicks += 1
                self.click(icon, L(f"rương {name}", f"{name} chest"), wait=UI_WAIT)
                if self.wait_claim(task):
                    continue
                self.log.info(L("  Nhấn rương mà không thấy nút nhận -> có thể quảng cáo che, tìm Close / Back.",
                                "  Chest clicked but no claim button -> maybe an ad, looking for Close / Back."))
                screen = self.shot()
            elif task.get("skip_if") and not seen and self._btn(task["skip_if"], 0.75, screen):
                other_since = other_since or time.time()
                if time.time() - other_since >= SKIP_GRACE:
                    return SKIP, L(f"{name}: không có", f"{name}: not available")
            if not self.close_popup(screen):
                self.sleep(1)
        if claimed:
            return OK, L(f"{name}: đã nhấn nhận nhưng rương vẫn còn", f"{name}: claimed but the chest is still there")
        if not seen:
            return SKIP, L(f"{name}: không thấy rương sau {time.time() - start:.0f}s", f"{name}: no chest after {time.time() - start:.0f}s")
        return FAIL, L(f"{name}: nhấn rương {clicks} lần mà không thấy nút nhận", f"{name}: chest clicked {clicks} times, no claim button")


# ======================================================================== chạy
def _process(ctx, job, acc, ac, deadline, close_after):
    import features.launcher as lc
    tag = Tagged(log, acc["user"])
    gw = windows.find_window_of_user(acc["user"])
    if gw is not None:
        tag.info(L("Game đang mở sẵn -> dùng luôn.", "Game already open -> using it."))
    else:
        inst = ctx.install or ctx.refresh_install()
        if not inst:
            return FAIL, L("không tìm thấy game", "game not found")
        try:
            pid = lc.launch(inst, acc)
        except OSError as e:
            return FAIL, L("không mở được game: ", "could not open the game: ") + str(e)
        tag.info(L(f"Đã mở game (PID {pid}), chờ cửa sổ…", f"Game opened (PID {pid}), waiting for the window…"))
        gw = windows.wait_window_of_user(acc["user"], 120, 5, lambda: job.stopped)
        if gw is None:
            return FAIL, L("không thấy cửa sổ game", "game window not found")
    s = Claimer(ctx, FEATURE, gw, job, log)
    s.log = tag
    notes, result = [], FAIL
    try:
        tasks = ([VIEN_CHINH] if ac.get("vien_chinh") else []) + [PHAN_THUONG]
        for task in tasks:
            result, note = s.claim(task, deadline)
            notes.append(note)
            (tag.info if result == OK else tag.warning)(f"  {result}: {note}")
            if result != OK:
                s.save_debug(task["id"])
    except WindowGone:
        result = FAIL
        notes.append(L("cửa sổ game đã đóng", "game window closed"))
    finally:
        if close_after and not job.stopped:
            tag.info(L("Đóng game.", "Closing the game."))
            try:
                windows.close_game(s.gw)
            except Exception as e:
                tag.warning(f"close: {e}")
    return result, " | ".join(notes)


def run(ctx, job, now=False, force=False):
    """Chạy 1 lượt. now=True: chạy cả ngoài khung giờ (để thử)."""
    import features.launcher as lc
    c = cfg(ctx)
    t_now = dt.datetime.now()
    start_at, end_at = _today_at("00:00"), _today_at(c["end"])
    if start_at <= t_now < end_at:
        deadline = end_at
    elif now:
        deadline = t_now + (end_at - start_at)
        log.info(L(f"Chạy thử ngoài khung giờ, tối đa tới {deadline:%H:%M}.", f"Test run outside the time window, until {deadline:%H:%M}."))
    else:
        log.info(L(f"Ngoài khung giờ 00:00-{c['end']} -> không chạy.", f"Outside 00:00-{c['end']} -> not running."))
        return
    if screen_locked():
        log.error(L("Màn hình Windows đang KHÓA -> không chụp / click được game.", "Windows is LOCKED -> cannot capture / click the game."))
        return
    rows = [a for a in lc.all_rows(ctx) if acc_cfg(c, a["id"])["on"]]
    skip = set() if force else done_today()
    pending = [a for a in rows if a["user"].lower() not in skip]
    if len(pending) < len(rows):
        log.info(L("Đã nhận hôm nay, bỏ qua: ", "Already claimed today, skipping: ")
                 + ", ".join(a["user"] for a in rows if a["user"].lower() in skip))
    attempts = {a["id"]: 0 for a in pending}
    keep_awake(True)
    log.info(L(f"QUÀ VIP: {len(pending)} tài khoản", f"DAILY VIP: {len(pending)} accounts"))
    try:
        while pending and not job.stopped:
            acc = pending.pop(0)
            left = (deadline - dt.datetime.now()).total_seconds() / 60
            if left < MIN_MINUTES_LEFT:
                log.warning(L("Sắp hết khung giờ -> dừng.", "Time window almost over -> stopping."))
                for a in [acc] + pending:
                    record(a["user"], FAIL, attempts[a["id"]], "time window over")
                break
            attempts[acc["id"]] += 1
            t0 = time.time()
            try:
                result, note = _process(ctx, job, acc, acc_cfg(c, acc["id"]), deadline, c["close_after"])
            except Stopped:
                record(acc["user"], FAIL, attempts[acc["id"]], "stopped")
                break
            except Exception as e:
                log.exception(acc["user"])
                result, note = FAIL, repr(e)
            log.info(f"[{acc['user']}] ===== {result} ({time.time() - t0:.0f}s) {note}")
            record(acc["user"], result, attempts[acc["id"]], note)
            if result == FAIL and attempts[acc["id"]] < MAX_ATTEMPTS:
                pending.append(acc)
            if job.wait(3):
                break
    finally:
        keep_awake(False)
        log.info(L("QUÀ VIP: xong lượt chạy.", "DAILY VIP: run finished."))
        rows = {r["user"]: r["result"] for r in history()}
        if rows:
            text = "\n".join(f"{'✅' if v == OK else ('⏭' if v == SKIP else '❌')} {u}" for u, v in rows.items())
            notify.send(ctx.settings, L("🎁 Quà VIP hôm nay:\n", "🎁 Daily VIP today:\n") + text,
                        sound="good" if all(v != FAIL for v in rows.values()) else "alert")


def run_headless(now=False, force=False):
    """`LordPilot.exe --daily-vip`: chạy không giao diện (lịch Windows gọi). F12 để dừng."""
    import win32api
    import win32event
    import winerror
    from core import hotkeys, logs
    from core.context import AppContext
    from core.i18n import set_language
    import features.launcher.strings  # noqa: F401
    logs.setup()
    mutex = win32event.CreateMutex(None, False, "LordPilotDailyVIP")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        log.warning("daily_vip: another run is in progress")
        return 0
    ctx = AppContext()
    set_language(ctx.settings["ui_lang"])
    from core import telemetry
    telemetry.install(ctx, ui=False)
    from core import layout
    layout.install(ctx, startup=False)      # chạy không qua jobs.start -> phóng to khi chờ thấy cửa sổ game
    job = jobs.Job(JOB_NAME, None)
    telemetry.on_job("start", job)
    watcher = hotkeys.HotkeyWatcher(lambda _k: job.stop())
    watcher.set_keys([ctx.settings["hotkeys"]["stop"]])
    watcher.start()
    try:
        run(ctx, job, now=now, force=force)
    except Exception as e:
        job.error = e
        raise
    finally:
        watcher.stop()
        telemetry.on_job("end", job)
        telemetry.flush(timeout=10)
        del mutex
    return 0


# ======================================================================== lịch Windows
def _ps(script):
    script = "$ProgressPreference = 'SilentlyContinue'\n" + script
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", enc],
                          capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)


def _command():
    """(chương trình, tham số) để lịch Windows chạy nhận quà không giao diện."""
    if paths.FROZEN:
        return sys.executable, "--daily-vip"
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return (pyw if os.path.isfile(pyw) else exe), f'"{os.path.join(paths.APP_DIR, "app.py")}" --daily-vip'


def install_task(at):
    exe, args = _command()
    q = lambda s: "'" + s.replace("'", "''") + "'"   # noqa: E731
    script = f"""
$ErrorActionPreference = 'Stop'
$a = New-ScheduledTaskAction -Execute {q(exe)} -Argument {q(args)} -WorkingDirectory {q(os.path.dirname(exe))}
$t = New-ScheduledTaskTrigger -Daily -At {q(at)}
$s = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 70) -MultipleInstances IgnoreNew
$p = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName {q(TASK_NAME)} -Action $a -Trigger $t -Settings $s -Principal $p -Force | Out-Null
"""
    r = _ps(script)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:500])


def uninstall_task():
    _ps(f"Unregister-ScheduledTask -TaskName '{TASK_NAME}' -Confirm:$false")


def task_next_run():
    """Giờ chạy tiếp theo của lịch Windows (chuỗi), None nếu chưa cài."""
    r = _ps(f"(Get-ScheduledTaskInfo -TaskName '{TASK_NAME}' -ErrorAction Stop).NextRunTime.ToString('yyyy-MM-dd HH:mm')")
    out = (r.stdout or "").strip()
    return out if r.returncode == 0 and out else None
