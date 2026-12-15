"""
diag.py - Kiểm tra màn hình cho Săn boss (KHÔNG bấm gì): chụp cửa sổ game, ghi màn hình / kích thước / DPI,
chấm điểm các ảnh mẫu nhìn thấy được ở bản đồ thế giới (thanh tọa độ Step1, bảng Hành quân), kiểm tra
ảnh mẫu / ảnh ô tướng / ảnh nhãn boss có đủ không. Kết quả: các dòng chữ (log) + ảnh chụp +
DATA/boss_hunt/screen_check/<user>.txt để gửi lại khi lỗi.

Tự chạy ở lần đầu mỗi tài khoản gặp 1 kích thước cửa sổ mới (engine._attach); nút "Kiểm tra màn hình".
"""

import ctypes
import datetime as dt
import logging
import os
import re
import time

from core import capture, layout, windows
from core.i18n import L
from core.settings import read_json, write_json
from core.vision import DEFAULT_REF_H
from features.boss_hunt import catalog
from features.boss_hunt.client import DESC, FEATURE, desc
from features.boss_hunt.store import ARMY_NUMBERS, DIR

log = logging.getLogger("boss_hunt")
CHECK_DIR = os.path.join(DIR, "screen_check")
DONE_FILE = os.path.join(DIR, "screen_checks.json")
SCALE_WARN = 0.20            # tỉ lệ tìm được lệch quá 20% so với đoán theo cửa sổ -> báo


def _key(acc, gw):
    return f"{acc.id}@{gw.width}x{gw.height}"


def needs_check(acc, gw):
    """Tài khoản chưa kiểm tra màn hình ở kích thước cửa sổ này."""
    return _key(acc, gw) not in (read_json(DONE_FILE, {}) or {})


def _mark(acc, gw, problems):
    data = read_json(DONE_FILE, {}) or {}
    data[_key(acc, gw)] = {"t": round(time.time()), "problems": problems}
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


def check(client, auto=False):
    """
    Kiểm tra 1 cửa sổ game (không click). Trả về (số vấn đề, [(mức log, dòng chữ)], đường dẫn ảnh chụp).
    auto=True: chạy tự động lúc bắt đầu săn (ghi lại là đã kiểm tra kích thước cửa sổ này).
    """
    acc, vision, store = client.acc, client.vision, client.store
    lines, problems = [], 0

    def ok(vi, en):
        lines.append((logging.INFO, "  ✔ " + L(vi, en)))

    def info(vi, en):
        lines.append((logging.INFO, "  • " + L(vi, en)))

    def bad(vi, en):
        nonlocal problems
        problems += 1
        lines.append((logging.WARNING, "  ✖ " + L(vi, en)))

    client.refresh_window()
    gw = client.gw
    screen = client.shot()
    if screen is None:
        bad("Không chụp được cửa sổ game.", "Could not capture the game window.")
        return problems, lines, None
    H, W = screen.shape[:2]
    lines.append((logging.INFO, L(f"KIỂM TRA MÀN HÌNH - {acc.name}", f"SCREEN CHECK - {acc.name}")
                  + (L(" (tự chạy lần đầu ở kích thước cửa sổ này)", " (automatic, first time at this window size)") if auto else "")))

    # ---- màn hình / cửa sổ
    mon = monitor_of(gw)
    where = L(f"màn hình {mon[0]} ({mon[1]['w']}x{mon[1]['h']}, {mon[1]['scale']}%)",
              f"monitor {mon[0]} ({mon[1]['w']}x{mon[1]['h']}, {mon[1]['scale']}%)") if mon else "?"
    zoomed = layout.is_zoomed(gw.hwnd)
    info(f"Cửa sổ game {W}x{H} ở ({gw.left},{gw.top}) trên {where}, DPI cửa sổ {window_dpi(gw)}"
         + (", đã phóng to" if zoomed else ", CHƯA phóng to"),
         f"Game window {W}x{H} at ({gw.left},{gw.top}) on {where}, window DPI {window_dpi(gw)}"
         + (", maximized" if zoomed else ", NOT maximized"))
    info("Các màn hình: " + "; ".join(layout.describe()), "Monitors: " + "; ".join(layout.describe()))
    if H < 600:
        bad(f"Cửa sổ game thấp ({H}px) - chữ / nút nhỏ, dễ nhận sai. Nên phóng to cửa sổ.",
            f"The game window is short ({H}px) - small text / buttons are easy to misread. Maximize it.")

    # ---- ảnh mẫu đủ chưa
    lang = client.ctx.game_lang()
    missing = [n for n in DESC if n != "Back" and not vision.images(FEATURE, n)]
    if missing:
        bad(f"Thiếu ảnh mẫu ({lang}): " + ", ".join(desc(n) for n in missing),
            f"Missing templates ({lang}): " + ", ".join(desc(n) for n in missing))
    else:
        ok(f"Đủ ảnh mẫu các bước ({lang}).", f"All step templates present ({lang}).")

    # ---- bản đồ thế giới: thanh tọa độ Step1 (tỉ lệ đã học, rồi dò mọi tỉ lệ)
    expect = H / DEFAULT_REF_H
    thresh = client._thresh("Step1")
    m = vision.find(gw, screen, FEATURE, "Step1", thresh)
    how = L("tỉ lệ đã học", "learned scale")
    if not m or m.score < thresh:
        m = vision.find(gw, screen, FEATURE, "Step1", thresh, sweep=True)
        how = L("dò mọi tỉ lệ", "full scale sweep")
    if m and m.score >= thresh:
        ok(f"Thấy thanh tọa độ (Step1): khớp {m.score:.2f} ở tỉ lệ {m.scale:.2f} ({how}), đoán theo cửa sổ {expect:.2f}.",
           f"Coordinate bar (Step1) found: {m.score:.2f} at scale {m.scale:.2f} ({how}), window suggests {expect:.2f}.")
        if abs(m.scale / expect - 1) > SCALE_WARN:
            info(f"Giao diện game to/nhỏ khác cửa sổ chuẩn {m.scale / expect:.0%} (DPI / cài đặt hiển thị) - bot dùng tỉ lệ vừa tìm được.",
                 f"Game UI is {m.scale / expect:.0%} of the usual size for this window (DPI / display settings) - the bot uses the scale just found.")
    else:
        bad(f"Không thấy thanh tọa độ (Step1) (khớp cao nhất {m.score if m else 0:.2f}, cần {thresh}) - "
            f"game có đang ở BẢN ĐỒ THẾ GIỚI không? Nếu có: ảnh mẫu Step1 không hợp màn hình này.",
            f"Coordinate bar (Step1) not found (best {m.score if m else 0:.2f}, need {thresh}) - "
            f"is the game on the WORLD MAP? If so, the Step1 template does not fit this screen.")

    # ---- bảng Hành quân (OCR)
    try:
        status = client.read_march_status()
    except Exception as e:
        status = None
        log.debug(f"march status: {e}")
    if status:
        ok(f"Đọc được bảng Hành quân: {status[0]}/{status[1]}.", f"March panel read: {status[0]}/{status[1]}.")
    else:
        info("Không đọc được bảng Hành quân góc trên-trái (không sao nếu không có đạo nào đang đi).",
             "Could not read the March panel top-left (fine if no army is out).")

    # ---- ảnh ô tướng (Ready / Waiting) của các đạo được giao boss
    for n in ARMY_NUMBERS:
        if not acc.armies.get(n):
            continue
        for kind in ("Ready", "Waiting"):
            if not os.path.isfile(acc.army_image(n, kind)):
                info(f"Đạo {n}: chưa chụp ô tướng {kind} -> bot không kiểm tra đạo đã về.",
                     f"Army {n}: no {kind} general-slot image -> the bot won't check whether it is back.")
                continue
            ref = store.army_ref(acc, n, kind)
            if not ref:
                info(f"Đạo {n}: ảnh {kind} không rõ chụp ở kích thước nào -> bot dò mọi tỉ lệ lần đầu.",
                     f"Army {n}: unknown capture size of the {kind} image -> the bot sweeps all scales the first time.")
            elif tuple(ref) != (W, H):
                info(f"Đạo {n}: ảnh {kind} chụp ở cửa sổ {ref[0]}x{ref[1]}, giờ {W}x{H} -> bot tự nhân tỉ lệ (nên chụp lại nếu hay báo sai).",
                     f"Army {n}: {kind} image taken at {ref[0]}x{ref[1]}, now {W}x{H} -> the bot rescales (recapture if it misreads).")

    # ---- ảnh nhãn boss
    wanted = store.wanted_levels([acc])
    no_label = [f"{c} Lv.{lv}" for c, lvs in wanted.items() for lv in lvs
                if not vision.images(FEATURE, catalog.label_name(c, lv))]
    if no_label:
        info("Chưa có ảnh nhãn (không kiểm tra boss còn không, bấm thẳng): " + ", ".join(no_label[:10])
             + (" …" if len(no_label) > 10 else ""),
             "No label image (boss not checked, clicked directly): " + ", ".join(no_label[:10])
             + (" …" if len(no_label) > 10 else ""))

    # ---- lưu
    user = re.sub(r"[^\w.-]", "_", acc.user or windows.current_user())
    shot = None
    try:
        shot = capture.save_shot(screen, f"boss_hunt_{user}_screen_check_{W}x{H}")
    except Exception as e:
        log.debug(f"save_shot: {e}")
    verdict = (L(f"=> {problems} vấn đề - xem các dòng ✖. Ảnh chụp + báo cáo đã lưu để gửi lại khi cần.",
                 f"=> {problems} problem(s) - see the ✖ lines. Screenshot + report saved to send if needed.")
               if problems else L("=> Ổn.", "=> OK."))
    lines.append((logging.WARNING if problems else logging.INFO, verdict))
    if shot:
        lines.append((logging.INFO, L("  Ảnh chụp: ", "  Screenshot: ") + shot))
    try:
        os.makedirs(CHECK_DIR, exist_ok=True)
        path = os.path.join(CHECK_DIR, f"{user}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}\n" + "\n".join(t for _lv, t in lines) + "\n")
        lines.append((logging.INFO, L("  Báo cáo: ", "  Report: ") + path))
    except OSError as e:
        log.debug(f"report: {e}")
    _mark(acc, gw, problems)
    return problems, lines, shot
