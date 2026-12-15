"""
screen_check.py - Kiểm tra màn hình chung cho mọi tính năng (KHÔNG bấm gì): chụp các cửa sổ game, ghi màn hình /
kích thước / DPI / phóng to chưa, ảnh mẫu của tính năng có đủ không, ảnh mẫu nào đang thấy trên màn hình hiện tại
ở tỉ lệ nào (so với tỉ lệ đoán theo cửa sổ). Kết quả ra log của tính năng + ảnh chụp +
DATA/screen_check/<tính năng>_<user>.txt để gửi lại khi lỗi.

Tự chạy (jobs.before_run) ở lần đầu mỗi tính năng gặp 1 kích thước cửa sổ game mới (DATA/screen_checks.json);
nút "Kiểm tra màn hình" ở trang mỗi tính năng. Săn boss có bản riêng chi tiết hơn (features/boss_hunt/diag.py).
"""

import ctypes
import datetime as dt
import logging
import os
import re
import threading
import time

import cv2

from core import capture, jobs, layout, matcher, paths, windows
from core.i18n import L
from core.settings import read_json, write_json
from core.vision import DEFAULT_REF_H

log = logging.getLogger(__name__)
CHECK_DIR = os.path.join(paths.DATA_DIR, "screen_check")
DONE_FILE = os.path.join(paths.DATA_DIR, "screen_checks.json")
SKIP = {"boss_hunt", "clicker", "launcher"}     # Săn boss: diag riêng; Auto click / Mở game: không dùng ảnh mẫu
SEEN_T = 0.80               # khớp từ mức này -> coi là "đang thấy trên màn hình"
SCALE_WARN = 0.20           # tỉ lệ tìm được lệch quá 20% so với đoán theo cửa sổ -> ghi chú
MAX_TPL = 40
_ctx = None
_lock = threading.Lock()


def _user(gw):
    return re.sub(r"[^\w.-]", "_", gw.user or windows.current_user())


def _key(feature, gw):
    return f"{feature}|{(gw.user or windows.current_user()).lower()}|{gw.width}x{gw.height}"


def needs(feature, gw):
    return _key(feature, gw) not in (read_json(DONE_FILE, {}) or {})


def _mark(feature, gw, problems):
    with _lock:
        data = read_json(DONE_FILE, {}) or {}
        data[_key(feature, gw)] = {"t": round(time.time()), "problems": problems}
        write_json(DONE_FILE, data)


def monitor_of(gw):
    """(số thứ tự 1.., thông tin màn hình) chứa tâm cửa sổ, None nếu không rõ."""
    cx, cy = gw.left + gw.width // 2, gw.top + gw.height // 2
    for i, m in enumerate(layout.monitors(), 1):
        if m["x"] <= cx < m["x"] + m["w"] and m["y"] <= cy < m["y"] + m["h"]:
            return i, m
    return None


def window_dpi(gw):
    try:
        return int(ctypes.windll.user32.GetDpiForWindow(gw.hwnd))
    except Exception:
        return 0


def window_line(gw, W, H):
    """1 dòng mô tả cửa sổ game: kích thước, vị trí, màn hình, DPI, phóng to chưa."""
    mon = monitor_of(gw)
    where = L(f"màn hình {mon[0]} ({mon[1]['w']}x{mon[1]['h']}, {mon[1]['scale']}%)",
              f"monitor {mon[0]} ({mon[1]['w']}x{mon[1]['h']}, {mon[1]['scale']}%)") if mon else "?"
    zoomed = layout.is_zoomed(gw.hwnd)
    return L(f"Cửa sổ game {W}x{H} ở ({gw.left},{gw.top}) trên {where}, DPI cửa sổ {window_dpi(gw)}"
             + (", đã phóng to" if zoomed else ", CHƯA phóng to"),
             f"Game window {W}x{H} at ({gw.left},{gw.top}) on {where}, window DPI {window_dpi(gw)}"
             + (", maximized" if zoomed else ", NOT maximized"))


def check(ctx, feature, gw, lg=None, auto=False):
    """Kiểm tra 1 cửa sổ game cho 1 tính năng (không click). Trả về số vấn đề; kết quả ghi vào log `lg`."""
    lg = lg or logging.getLogger(feature)
    vision = ctx.vision
    lines, problems = [], 0

    def add(level, mark, vi, en):
        lines.append((level, f"  {mark} " + L(vi, en)))

    gw = windows.refresh(gw) or gw
    screen = capture.capture(gw)
    who = gw.user or windows.current_user()
    lines.append((logging.INFO, L(f"KIỂM TRA MÀN HÌNH - {who}", f"SCREEN CHECK - {who}")
                  + (L(" (tự chạy lần đầu ở kích thước cửa sổ này)", " (automatic, first time at this window size)") if auto else "")))
    if screen is None:
        add(logging.WARNING, "✖", "Không chụp được cửa sổ game.", "Could not capture the game window.")
        for level, text in lines:
            lg.log(level, text)
        return 1
    H, W = screen.shape[:2]
    lines.append((logging.INFO, "  • " + window_line(gw, W, H)))
    lines.append((logging.INFO, "  • " + L("Các màn hình: ", "Monitors: ") + "; ".join(layout.describe())))
    if H < 600:
        problems += 1
        add(logging.WARNING, "✖", f"Cửa sổ game thấp ({H}px) - chữ / nút nhỏ, dễ nhận sai. Nên phóng to cửa sổ.",
            f"The game window is short ({H}px) - small text / buttons are easy to misread. Maximize it.")

    lang = ctx.game_lang()
    missing = ctx.lib.missing(feature, lang)
    if missing:
        problems += 1
        add(logging.WARNING, "✖", f"Thiếu ảnh mẫu ({lang}): " + ", ".join(missing[:12]),
            f"Missing templates ({lang}): " + ", ".join(missing[:12]))

    # ảnh mẫu nào đang thấy trên màn hình hiện tại, ở tỉ lệ nào
    seen, far = [], []
    names = [n for n in ctx.lib.names(feature) if "/" not in n][:MAX_TPL]
    f = min(1.0, 700 / H)                        # dò trên ảnh thu nhỏ (nhanh ~4 lần), tỉ lệ quy về ảnh gốc
    small = cv2.resize(screen, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else screen
    for name in names:
        best = None
        for img, ref in vision.images(feature, name):
            e = H / (ref or DEFAULT_REF_H)
            m = matcher.find(small, [img], SEEN_T, [round(e * f * (1 + d / 100), 3) for d in range(-8, 9, 4)], False)
            if m:
                m = matcher.Match(m.score, m.x, m.y, m.w, m.h, m.scale / f, m.index)
            if m and (best is None or m.score > best[0].score):
                best = (m, e)
        if best and best[0].score >= SEEN_T:
            m, e = best
            seen.append(f"{name} {m.score:.2f}@{m.scale:.2f}")
            if abs(m.scale / e - 1) > SCALE_WARN:
                far.append(name)
    if seen:
        add(logging.INFO, "✔", "Đang thấy trên màn hình (khớp@tỉ lệ): " + ", ".join(seen),
            "Visible on screen now (match@scale): " + ", ".join(seen))
    else:
        add(logging.INFO, "•", "Chưa thấy nút nào của chức năng này trên màn hình hiện tại (bình thường nếu game chưa ở "
            "đúng màn hình) - khi chạy, bot tự dò lại tỉ lệ / đọc chữ nút nếu ảnh mẫu không khớp.",
            "No button of this feature is visible right now (normal if the game is not on that screen yet) - while "
            "running, the bot re-scans scales / reads button text if a template does not match.")
    if far:
        add(logging.INFO, "•", "Giao diện game to/nhỏ khác cửa sổ chuẩn (DPI / cài đặt hiển thị): " + ", ".join(far),
            "Game UI size differs from the usual for this window (DPI / display settings): " + ", ".join(far))
    k = vision.book.factor(gw.hwnd)
    if k and abs(k - 1) > SCALE_WARN:
        add(logging.INFO, "•", f"Hệ số tỉ lệ đã học cho cửa sổ này: {k:.2f}.", f"Learned scale factor for this window: {k:.2f}.")

    shot = None
    try:
        shot = capture.save_shot(screen, f"{feature}_{_user(gw)}_screen_check_{W}x{H}")
    except Exception as e:
        log.debug(f"save_shot: {e}")
    lines.append((logging.WARNING if problems else logging.INFO,
                  L(f"=> {problems} vấn đề - xem các dòng ✖.", f"=> {problems} problem(s) - see the ✖ lines.") if problems
                  else L("=> Ổn.", "=> OK.")))
    if shot:
        lines.append((logging.INFO, L("  Ảnh chụp: ", "  Screenshot: ") + shot))
    try:
        os.makedirs(CHECK_DIR, exist_ok=True)
        path = os.path.join(CHECK_DIR, f"{feature}_{_user(gw)}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}\n" + "\n".join(t for _lv, t in lines) + "\n")
        lines.append((logging.INFO, L("  Báo cáo: ", "  Report: ") + path))
    except OSError as e:
        log.debug(f"report: {e}")
    for level, text in lines:
        lg.log(level, text)
    _mark(feature, gw, problems)
    return problems


def check_all(ctx, feature, lg=None):
    """Nút "Kiểm tra màn hình": mọi cửa sổ game đang mở. Trả về (số cửa sổ, tổng số vấn đề)."""
    lg = lg or logging.getLogger(feature)
    wins = windows.find_windows()
    if not wins:
        lg.warning(L("Chưa có cửa sổ game nào đang mở.", "No game window is open."))
    total = 0
    for gw in wins:
        try:
            total += check(ctx, feature, gw, lg)
        except Exception:
            lg.exception(L("Lỗi kiểm tra màn hình", "Screen check error"))
    return len(wins), total


def _before_run(job):
    if job.name in SKIP or (job.name not in jobs.MOUSE_JOBS and job.name != "bubble"):
        return
    lg = logging.getLogger(job.name)
    for gw in windows.find_windows():
        if needs(job.name, gw):
            try:
                check(_ctx, job.name, gw, lg, auto=True)
            except Exception:
                lg.exception(L("Lỗi kiểm tra màn hình", "Screen check error"))


def install(ctx):
    """Gắn vào jobs.before_run (sau layout: cửa sổ đã phóng to)."""
    global _ctx
    _ctx = ctx
    if _before_run not in jobs.before_run:
        jobs.before_run.append(_before_run)
