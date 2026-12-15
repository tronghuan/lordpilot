"""
report.py
=========
Báo cáo Telegram cho mọi bot (âm thanh + gửi tin đi qua notify.send):
  * bot bắt đầu / dừng: thời gian chạy, kết quả, cảnh báo gần nhất; bot chết vì lỗi -> kèm ảnh game
  * lỗi trong lúc chạy (log ERROR), mỗi bot tối đa 1 tin / ERROR_GAP giây
  * báo cáo định kỳ mỗi N phút khi có bot đang chạy
  * lệnh từ Telegram (chỉ nhận từ đúng Chat ID đã cài): /status (báo cáo + ảnh game), /stop (dừng mọi bot)
Quay tướng, Chợ Đen, Quà VIP tự gửi tin bắt đầu / dừng của mình (SELF_REPORTED).
Cài đặt: settings["notify"]["report"] = {start_stop, errors, every_min, commands}.
"""

import importlib
import json
import logging
import threading
import time

from core import capture, jobs, notify, windows
from core.i18n import L, tr

log = logging.getLogger("report")
SELF_REPORTED = {"tavern", "black_market", "daily_vip"}   # tự báo bắt đầu / dừng / định kỳ
ERROR_GAP = 600
MAX_PHOTOS = 4

_ctx = None
_last_error = {}
_warnings = {}          # job name -> [dòng cảnh báo / lỗi gần nhất]
_next_periodic = 0.0


def cfg():
    return _ctx.settings["notify"]["report"]


def tg_ready():
    tg = _ctx.settings["notify"]["telegram"]
    return bool(tg.get("enabled") and tg.get("token") and tg.get("chat_id"))


def install(ctx):
    """Gọi 1 lần khi mở app (cửa sổ chính)."""
    global _ctx
    if _ctx is not None:
        return
    _ctx = ctx
    jobs.listeners.append(_on_job)
    h = _LogHandler(logging.WARNING)
    logging.getLogger().addHandler(h)
    threading.Thread(target=_loop, daemon=True, name="report").start()


# ======================================================================== nội dung
def feature_name(name):
    return tr(f"feat_{name}")


def duration(seconds):
    m = int(seconds // 60)
    return f"{m // 60}h{m % 60:02d}" if m >= 60 else L(f"{m} phút", f"{m} min")


def summary(name):
    """Kết quả hiện tại của 1 bot (nhiều dòng), "" nếu không có."""
    try:
        mod = importlib.import_module(f"features.{name}")
    except ImportError:
        return ""
    cur = getattr(mod, "current", None)
    if cur is None:
        return ""
    try:
        if name == "boss_hunt":
            lines = [L(f"Đã gửi {cur.sent} đạo đánh boss", f"{cur.sent} marches sent to bosses")]
            lines += [f"• {r.acc.name}: {r.status}" for r in cur.runners]
        elif name == "viking":
            lines = [f"• {r.acc.name}: {r.status}" for r in cur.runners]
        elif name == "rallies":
            lines = [f"• {lab}: {L('đã tham gia', 'joined')} {n} — {st}" for lab, n, st in cur.snapshot()]
        elif name == "greet":
            lines = [f"• {lab}: {n} {L('lượt chào', 'greets')} — {st}" for lab, n, st in cur.snapshot()]
        elif name == "clicker":
            lines = [L(f"Hồ sơ {cur['profile']}: vòng {cur['round']}, bước {cur['step']}",
                       f"Profile {cur['profile']}: round {cur['round']}, step {cur['step']}")]
        elif name == "tavern":
            lines = [cur.summary()]
        elif name == "black_market":
            lines = [L(f"Làm mới {cur.refreshes} lần, mua {cur.buys} món", f"{cur.refreshes} refreshes, {cur.buys} items bought")]
        else:
            return ""
    except Exception as e:
        return f"({type(e).__name__}: {e})"
    return "\n".join(lines)


def status_text():
    running = [j for j in jobs.running() if j.name in jobs.MOUSE_JOBS]
    if not running:
        text = L("📊 Không có bot nào đang chạy.", "📊 No bot is running.")
    else:
        parts = []
        for j in running:
            head = f"▶ {feature_name(j.name)} — {duration(time.time() - j.started)}"
            parts.append("\n".join(filter(None, [head, summary(j.name)])))
        text = "📊 " + L("Đang chạy:", "Running:") + "\n\n" + "\n\n".join(parts)
    try:
        from features import bubble
        lines = bubble.summary_lines(_ctx) if _ctx is not None else []
    except Exception as e:
        lines = [f"({type(e).__name__}: {e})"]
    if lines:
        text += "\n\n🕊 " + L("Bóng:", "Truce:") + "\n" + "\n".join(lines)
    return text


def game_photos():
    """Ảnh chụp các cửa sổ game đang mở (tối đa MAX_PHOTOS)."""
    out = []
    for gw in [w for w in windows.find_windows() if not w.minimized][:MAX_PHOTOS]:
        try:
            img = capture.capture(gw)
            if img is not None:
                out.append(capture.save_shot(img, "telegram"))
        except Exception as e:
            log.debug(f"chụp {gw}: {e}")
    return out


# ======================================================================== sự kiện
def _on_job(event, job):
    if job.name not in jobs.MOUSE_JOBS:
        return
    if event == "start":
        _warnings[job.name] = []
        if job.name not in SELF_REPORTED and cfg()["start_stop"]:
            notify.send(_ctx.settings, "▶ " + L(f"{feature_name(job.name)} bắt đầu chạy", f"{feature_name(job.name)} started"))
        return
    took = duration(time.time() - job.started)
    if job.error is not None:
        if not cfg()["errors"]:
            return
        text = "❌ " + L(f"{feature_name(job.name)} dừng vì lỗi sau {took}:", f"{feature_name(job.name)} crashed after {took}:") \
            + f"\n{type(job.error).__name__}: {job.error}"
        photos = game_photos() if tg_ready() else []
        notify.send(_ctx.settings, "\n\n".join(filter(None, [text, summary(job.name)])), photos[0] if photos else None, "alert")
        return
    if job.name in SELF_REPORTED or not cfg()["start_stop"]:
        return
    text = "⏹ " + L(f"{feature_name(job.name)} đã dừng sau {took}", f"{feature_name(job.name)} stopped after {took}")
    warn = _warnings.get(job.name) or []
    if warn:
        text += "\n\n" + L("Cảnh báo gần nhất:", "Latest warnings:") + "\n" + "\n".join(f"⚠ {w}" for w in warn[-3:])
    notify.send(_ctx.settings, "\n\n".join(filter(None, [text, summary(job.name)])), sound="stop")


class _LogHandler(logging.Handler):
    """Ghi nhớ cảnh báo của bot; log ERROR -> gửi Telegram (giãn cách ERROR_GAP)."""

    def emit(self, record):
        name = record.name.split(".")[0]
        if name not in jobs.MOUSE_JOBS or _ctx is None:
            return
        try:
            msg = record.getMessage().splitlines()[0][:300]
            w = _warnings.setdefault(name, [])
            w.append(msg)
            del w[:-10]
            if record.levelno < logging.ERROR or name in SELF_REPORTED or not cfg()["errors"]:
                return
            now = time.time()
            if now - _last_error.get(name, 0) < ERROR_GAP:
                return
            _last_error[name] = now
            notify.send(_ctx.settings, f"⚠ {feature_name(name)}: {msg}")
        except Exception:
            pass


# ======================================================================== định kỳ + lệnh
def _loop():
    offset = None
    token_seen = None
    while True:
        try:
            _periodic()
            c = cfg()
            if c["commands"] and tg_ready():
                tg = _ctx.settings["notify"]["telegram"]
                if tg["token"] != token_seen:
                    token_seen, offset = tg["token"], None
                    _set_menu(tg["token"])
                offset = _poll(tg, offset)
            else:
                time.sleep(5)
        except Exception as e:
            log.debug(f"report loop: {e}")
            time.sleep(15)


def _periodic():
    global _next_periodic
    every = float(cfg().get("every_min") or 0)
    now = time.time()
    running = [j for j in jobs.running() if j.name in jobs.MOUSE_JOBS and j.name not in SELF_REPORTED]
    if not every or not running:
        _next_periodic = 0.0
        return
    if not _next_periodic:
        _next_periodic = now + every * 60
    elif now >= _next_periodic:
        _next_periodic = now + every * 60
        notify.send(_ctx.settings, status_text())


def _set_menu(token):
    """Menu lệnh (nút "/" trong khung chat Telegram)."""
    cmds = [{"command": "status", "description": L("Báo cáo bot đang chạy + ảnh game", "Running bots report + game screenshots")},
            {"command": "stop", "description": L("Dừng mọi bot", "Stop every bot")}]
    try:
        notify.tg_call(token, "setMyCommands", {"commands": json.dumps(cmds, ensure_ascii=False)})
    except Exception as e:
        log.debug(f"setMyCommands: {e}")


def _poll(tg, offset):
    """1 lần getUpdates (chờ tối đa 20 s), xử lý lệnh. Trả về offset mới."""
    data = {"timeout": 20, "allowed_updates": '["message"]'}
    if offset is not None:
        data["offset"] = offset
    updates = notify.tg_call(tg["token"], "getUpdates", data, timeout=30)
    if offset is None:
        # lần đầu: bỏ qua lệnh cũ gửi lúc app đang tắt
        return (updates[-1]["update_id"] + 1) if updates else 0
    for u in updates:
        offset = u["update_id"] + 1
        msg = u.get("message") or {}
        if str((msg.get("chat") or {}).get("id")) != str(tg["chat_id"]):
            continue
        cmd = (msg.get("text") or "").strip().split("@")[0].split(" ")[0].lower()
        _command(tg, cmd)
    return offset


def _command(tg, cmd):
    if cmd in ("/status", "/s", "/baocao"):
        notify.tg_send(tg["token"], tg["chat_id"], status_text())
        for p in game_photos():
            notify.tg_send(tg["token"], tg["chat_id"], "", p)
    elif cmd in ("/stop", "/dung"):
        n = len([j for j in jobs.running() if j.name in jobs.MOUSE_JOBS])
        jobs.stop_all()
        notify.tg_send(tg["token"], tg["chat_id"], "⏹ " + L(f"Đã dừng {n} bot.", f"Stopped {n} bot(s)."))
    elif cmd.startswith("/"):
        notify.tg_send(tg["token"], tg["chat_id"], L(
            "Lệnh:\n/status - báo cáo bot đang chạy + ảnh game\n/stop - dừng mọi bot",
            "Commands:\n/status - running bots report + game screenshots\n/stop - stop every bot"))
