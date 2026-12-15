"""
telemetry.py
============
Thống kê sử dụng ẨN DANH (chỉ khi người dùng đồng ý: settings["telemetry"] is True; None = chưa hỏi).
Gửi lên Worker Cloudflare dùng chung với Quay Tướng (bảng lp_events riêng), xem ở <worker>/lordpilot.

Gửi: mã máy ngẫu nhiên (uuid, theo máy chứ không theo thư mục app), phiên bản, Windows, màn hình,
ngôn ngữ app / game, kích thước cửa sổ game, trang mở, mỗi lượt chạy bot (thời gian, lý do dừng, số liệu
kết quả, cài đặt chính), lỗi (loại lỗi + vị trí trong code), ảnh mẫu khớp được / không.
KHÔNG gửi: tên user / máy Windows, tên tài khoản / nhân vật game, tọa độ, ảnh chụp, token Telegram,
mật khẩu, đường dẫn file, tên hồ sơ Click Maker.

Sự kiện xếp hàng trong DATA/telemetry_queue.jsonl, gửi theo lô mỗi FLUSH giây và khi đóng app.
"""

import collections
import ctypes
import json
import logging
import os
import platform
import sys
import threading
import time
import traceback
import uuid

import requests

from core import jobs, paths, windows
from version import VERSION

log = logging.getLogger("telemetry")

URL = "https://quaytuong.quaytuong-tool.workers.dev/v1/lp/events"
FLUSH = 5 * 60
MAX_QUEUE = 5000
BATCH = 500
QUEUE_FILE = os.path.join(paths.DATA_DIR, "telemetry_queue.jsonl")
ID_FILE = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "LordPilot", "install_id.txt")

_ctx = None
_session = uuid.uuid4().hex[:12]
_t_open = time.time()
_lock = threading.Lock()
_id = None


# ======================================================================== mã máy / bật tắt
def install_id():
    global _id
    if _id:
        return _id
    try:
        with open(ID_FILE, encoding="utf-8") as f:
            v = f.read().strip()
            if len(v) == 32:
                _id = v
                return v
    except OSError:
        pass
    _id = uuid.uuid4().hex
    try:
        os.makedirs(os.path.dirname(ID_FILE), exist_ok=True)
        with open(ID_FILE, "w", encoding="utf-8") as f:
            f.write(_id)
    except OSError:
        pass
    return _id


def machine_code():
    """Mã máy ngắn hiện trong Cài đặt (= 8 ký tự đầu trên trang thống kê)."""
    return install_id()[:8].upper()


def enabled():
    return bool(URL) and _ctx is not None and _ctx.settings.get("telemetry") is True


def set_consent(value):
    """Người dùng chọn có / không gửi thống kê."""
    _ctx.settings["telemetry"] = bool(value)
    _ctx.save()
    if value:
        track("consent", value=True)
        app_open()
    else:
        try:
            os.remove(QUEUE_FILE)
        except OSError:
            pass
        _send([{"t": round(time.time(), 1), "type": "consent", "session": _session, "data": {"value": False}}])


# ======================================================================== hàng đợi
def track(event, **data):
    if not enabled():
        return
    item = {"t": round(time.time(), 1), "type": event, "session": _session, "data": data}
    with _lock:
        try:
            with open(QUEUE_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")
        except OSError:
            pass


def _send(items, timeout=15):
    body = {"install_id": install_id(), "app_version": VERSION, "events": items}
    r = requests.post(URL, json=body, timeout=timeout, headers={"User-Agent": f"LordPilot/{VERSION}"})
    r.raise_for_status()


def flush(timeout=15):
    """Gửi hàng đợi. True nếu gửi hết."""
    if not enabled():
        return False
    with _lock:
        try:
            with open(QUEUE_FILE, encoding="utf-8") as f:
                items = [json.loads(line) for line in f if line.strip()][-MAX_QUEUE:]
        except (OSError, ValueError):
            items = []
        if not items:
            return True
        sent = 0
        try:
            for i in range(0, len(items), BATCH):
                _send(items[i:i + BATCH], timeout)
                sent = i + BATCH
        except Exception as e:
            log.debug(f"telemetry: {e}")
        rest = items[sent:]
        try:
            with open(QUEUE_FILE, "w", encoding="utf-8") as f:
                f.writelines(json.dumps(it, ensure_ascii=False) + "\n" for it in rest)
        except OSError:
            pass
        return not rest


def install(ctx, ui=True):
    """Gọi 1 lần lúc mở app (ui=False: chạy không giao diện, vd lịch Quà VIP)."""
    global _ctx
    if _ctx is not None:
        return
    _ctx = ctx
    if not ui:
        return
    jobs.listeners.append(on_job)

    def loop():
        while True:
            time.sleep(FLUSH)
            flush()
    threading.Thread(target=loop, daemon=True, name="telemetry").start()
    app_open()


# ======================================================================== sự kiện chuẩn
def monitors():
    out = []
    try:
        import win32api
        for hmon, _, _rect in win32api.EnumDisplayMonitors():
            info = win32api.GetMonitorInfo(hmon)
            l, t, r, b = info["Monitor"]
            dx, dy = ctypes.c_uint(), ctypes.c_uint()
            try:
                ctypes.windll.shcore.GetDpiForMonitor(int(hmon), 0, ctypes.byref(dx), ctypes.byref(dy))
                dpi = dx.value
            except Exception:
                dpi = 0
            out.append({"w": r - l, "h": b - t, "scale": round(dpi / 96 * 100) if dpi else 0,
                        "primary": bool(info.get("Flags", 0) & 1)})
    except Exception:
        pass
    return out


def game_windows():
    """[[rộng, cao]] vùng client của các cửa sổ game đang mở."""
    try:
        return [[gw.width, gw.height] for gw in windows.find_windows() if not gw.minimized]
    except Exception:
        return []


def app_open():
    s = _ctx.settings
    try:
        import psutil
        ram = round(psutil.virtual_memory().total / 2 ** 30)
    except Exception:
        ram = 0
    try:
        build = sys.getwindowsversion().build
    except Exception:
        build = 0
    track("app_open", os_release=platform.release(), os_build=build, cpu_count=os.cpu_count(), ram_gb=ram,
          monitors=monitors(), lang=s.get("ui_lang"), game_lang=_game_lang(), appearance=s.get("appearance"),
          tz_offset_min=-(time.altzone if time.daylight else time.timezone) // 60,
          frozen=bool(getattr(sys, "frozen", False)), games=game_windows(),
          telegram=bool(s["notify"]["telegram"].get("enabled")))


def app_close():
    track("app_close", duration_s=round(time.time() - _t_open))


def page(page_id):
    track("page", name=page_id)


def _game_lang():
    try:
        return _ctx.game_lang()
    except Exception:
        return None


# ======================================================================== lượt chạy bot
_tpl = collections.defaultdict(lambda: [0, 0, 0.0])   # (feature, ảnh, lang) -> [lần tìm, lần khớp, điểm cao nhất]
_tpl_lock = threading.Lock()


def template_result(feature, name, lang, score, thresh):
    """Vision.find gọi sau mỗi lần tìm ảnh mẫu (đếm để biết ảnh nào hay không khớp)."""
    with _tpl_lock:
        t = _tpl[(feature, name, lang)]
        t[0] += 1
        if score is not None and score >= thresh:
            t[1] += 1
        if score is not None and score > t[2]:
            t[2] = score


def _take_templates(feature):
    with _tpl_lock:
        keys = [k for k in _tpl if k[0] == feature]
        out = [{"name": k[1], "lang": k[2], "tries": _tpl[k][0], "hits": _tpl[k][1], "best": round(_tpl[k][2], 2)}
               for k in keys]
        for k in keys:
            del _tpl[k]
    out.sort(key=lambda x: x["hits"] / max(1, x["tries"]))
    return out[:40]


def _current(name):
    import importlib
    try:
        return getattr(importlib.import_module(f"features.{name}"), "current", None)
    except ImportError:
        return None


def run_config(name):
    """Cài đặt chính lúc bắt đầu chạy (không có tên tài khoản / tọa độ)."""
    feats = _ctx.settings.get("features", {})
    c = feats.get(name) or {}
    if name == "boss_hunt":
        import features.boss_hunt as bh
        st = bh.get_store(_ctx)
        on = [a for a in st.accounts if a.enabled]
        bosses = sorted({f"{cat} {lv}" for a in on for ch in a.armies.values() for cat, lvs in ch.items() for lv in lvs})
        return {"accounts": len(on), "armies": sum(1 for a in on for ch in a.armies.values() if ch),
                "bosses": bosses[:40], "evonai": bool((st.cfg.get("evonai") or {}).get("on")),
                "boss_list": len(st.bosses.items) if hasattr(st.bosses, "items") else None}
    if name == "tavern":
        return {"targets": [{"name": t.get("name"), "need": t.get("need")} for t in c.get("targets", [])],
                "auto_buy": c.get("auto_buy"), "burst": c.get("burst"), "gem_limit": c.get("gem_limit")}
    if name == "viking":
        modes = collections.Counter(v.get("mode") for v in (c.get("accounts") or {}).values() if v.get("on"))
        return {"accounts": sum(modes.values()), "modes": dict(modes)}
    if name == "black_market":
        return {"dry_run": c.get("dry_run"), "max_refresh": c.get("max_refresh"), "max_buys": c.get("max_buys")}
    if name == "rallies":
        return {"svs": c.get("svs"), "max_marches": c.get("max_marches")}
    if name == "bubble":
        return {"warn_hours": c.get("warn_hours"), "check_min": c.get("check_min"), "auto_start": c.get("auto_start")}
    if name == "daily_vip":
        return {"accounts": sum(1 for v in (c.get("accounts") or {}).values() if v.get("on"))}
    return {}


def run_metrics(name):
    """Số liệu kết quả của lượt chạy vừa xong."""
    cur = _current(name)
    if name == "daily_vip":
        from features import daily_vip
        res = collections.Counter(r["result"] for r in daily_vip.history())
        return {"ok": res.get("OK", 0), "skip": res.get("SKIP", 0), "fail": res.get("FAIL", 0)}
    if cur is None:
        return {}
    if name == "boss_hunt":
        return {"sent": cur.sent, "accounts": len(cur.runners), "killed": dict(getattr(cur, "killed", {}))}
    if name == "viking":
        return {"accounts": len(cur.runners), "levels": getattr(cur, "levels_done", 0),
                "done": sum(1 for r in cur.runners if r.done)}
    if name == "rallies":
        snap = cur.snapshot()
        return {"windows": len(snap), "joined": sum(n for _l, n, _s in snap)}
    if name == "greet":
        snap = cur.snapshot()
        return {"windows": len(snap), "greets": sum(n for _l, n, _s in snap)}
    if name == "tavern":
        s = cur.stats()
        return {"refreshes": s["refreshes"], "gems": s["gems"], "skipped": s["skipped"],
                "recruited": list(getattr(cur, "run_recruited", [])), "end": getattr(cur, "end_kind", None),
                "scale": round(cur.scale, 2)}
    if name == "black_market":
        return {"refreshes": cur.refreshes, "buys": cur.buys, "items": list(getattr(cur, "run_items", []))}
    if name == "clicker":
        return {"rounds": cur.get("round"), "steps": cur.get("steps")}
    return {}


def _where(err):
    """file:dòng cuối cùng trong code LordPilot của lỗi (không có đường dẫn đầy đủ)."""
    try:
        frames = traceback.extract_tb(err.__traceback__)
        own = [f for f in frames if "site-packages" not in f.filename] or frames
        f = own[-1]
        return f"{os.path.basename(f.filename)}:{f.lineno} {f.name}"
    except Exception:
        return ""


def on_job(event, job):
    if (job.name not in jobs.MOUSE_JOBS and job.name != "bubble") or not enabled():
        return
    try:
        if event == "start":
            _take_templates(job.name)
            track("run_start", feature=job.name, games=game_windows(), game_lang=_game_lang(), **run_config(job.name))
            return
        if job.error is not None:
            reason = "crash"
        elif job.stopped:
            reason = "user"
        else:
            reason = "finished"
        data = {"feature": job.name, "duration_s": round(time.time() - job.started), "reason": reason}
        try:
            data["metrics"] = run_metrics(job.name)
        except Exception as e:
            data["metrics"] = {"error": type(e).__name__}
        data["templates"] = _take_templates(job.name)
        if job.error is not None:
            data["error"] = type(job.error).__name__
            data["where"] = _where(job.error)
            track("crash", feature=job.name, error=data["error"], where=data["where"], version=VERSION)
        track("run_end", **data)
    except Exception as e:
        log.debug(f"telemetry on_job: {e}")
