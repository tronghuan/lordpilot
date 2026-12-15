"""
Click Maker: tự tạo "tool auto click" không cần code.

Hồ sơ (DATA/clicker/profiles/<tên>.json, cùng định dạng Click Maker cũ -> nhập được hồ sơ cũ):
    repeat (0 = mãi), delay_between_rounds_ms, start_delay_s,
    actions: [{x, y, button, clicks, click_interval_ms, delay_ms, comment, win?, ws?}]
Vị trí lấy trên cửa sổ game được lưu THEO CỬA SỔ (win = user Windows, ws = kích thước client lúc lấy):
khi chạy, vị trí đổi theo chỗ / kích thước cửa sổ hiện tại. Vị trí không nằm trên game (hoặc hồ sơ
cũ) = tọa độ màn hình cố định.
"""

import json
import logging
import os
import re

from core import input as inp, jobs, paths, windows
from core.i18n import L
from core.settings import read_json, write_json
from features.common import Stopped

log = logging.getLogger("clicker")
JOB_NAME = "clicker"
DIR = os.path.join(paths.DATA_DIR, "clicker", "profiles")
ACTION_DEFAULTS = {"button": "left", "clicks": 1, "click_interval_ms": 100, "delay_ms": 1000, "comment": ""}
current = None


def new_profile(name):
    return {"name": name, "repeat": 1, "delay_between_rounds_ms": 0, "start_delay_s": 3.0, "actions": []}


def safe_name(name):
    return re.sub(r'[\\/:*?"<>|]+', "_", name).strip() or "profile"


def path_of(name):
    return os.path.join(DIR, safe_name(name) + ".json")


def list_profiles():
    os.makedirs(DIR, exist_ok=True)
    return sorted((f[:-5] for f in os.listdir(DIR) if f.lower().endswith(".json")), key=str.lower)


def load(name):
    p = read_json(path_of(name), None)
    if not isinstance(p, dict):
        return new_profile(name)
    p.setdefault("actions", [])
    for a in p["actions"]:
        for k, v in ACTION_DEFAULTS.items():
            a.setdefault(k, (p.get("defaults") or {}).get(k, v))
    return p


def save(profile):
    os.makedirs(DIR, exist_ok=True)
    write_json(path_of(profile["name"]), profile)


def delete(name):
    try:
        os.remove(path_of(name))
    except OSError:
        pass


def import_file(src):
    """Nhập hồ sơ Click Maker cũ (.json). Trả về tên hồ sơ."""
    with open(src, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not isinstance(data.get("actions"), list):
        raise ValueError("not a Click Maker profile")
    name = data.get("name") or os.path.splitext(os.path.basename(src))[0]
    base, n = name, 2
    while os.path.exists(path_of(name)):
        name, n = f"{base} ({n})", n + 1
    data["name"] = name
    save(data)
    return name


def make_action(screen_pos):
    """Vị trí chuột -> hành động: trên cửa sổ game -> lưu theo cửa sổ, ngoài game -> tọa độ màn hình."""
    x, y = screen_pos
    a = dict(ACTION_DEFAULTS)
    for gw in windows.find_windows():
        if not gw.minimized and inp.inside(gw, x, y):
            a.update(x=x - gw.left, y=y - gw.top, win=gw.user or windows.current_user(), ws=[gw.width, gw.height])
            return a
    a.update(x=x, y=y)
    return a


def describe(a):
    if a.get("win"):
        return f"{a['x']}, {a['y']}  ({a['win']})"
    return f"{a['x']}, {a['y']}  ({L('màn hình', 'screen')})"


def screen_point(a):
    """(gw hoặc None, x, y màn hình) của hành động; cửa sổ không còn -> None."""
    if not a.get("win"):
        return None, int(a["x"]), int(a["y"])
    gw = windows.find_window_of_user(a["win"])
    if gw is None or gw.minimized:
        return None, None, None
    w0, h0 = a.get("ws") or [gw.width, gw.height]
    return gw, gw.left + round(a["x"] * gw.width / w0), gw.top + round(a["y"] * gw.height / h0)


def running():
    return bool(jobs.running(JOB_NAME))


def start(profile):
    if running():
        return None
    return jobs.start(JOB_NAME, lambda job: run(profile, job))


def stop():
    for j in jobs.running(JOB_NAME):
        j.stop()


def run(profile, job):
    global current
    current = {"profile": profile["name"], "round": 0, "step": "", "steps": len(profile["actions"])}

    def sleep(ms):
        if job.wait(max(0, ms) / 1000):
            raise Stopped()

    actions = profile["actions"]
    repeat = int(profile.get("repeat", 1))
    log.info(L(f"CLICK MAKER: {profile['name']} - {len(actions)} vị trí, {repeat or '∞'} vòng",
               f"CLICK MAKER: {profile['name']} - {len(actions)} positions, {repeat or '∞'} rounds"))
    try:
        if not actions:
            log.warning(L("Hồ sơ chưa có vị trí nào.", "The profile has no positions."))
            return
        sleep(float(profile.get("start_delay_s", 3)) * 1000)
        rnd = 0
        while not repeat or rnd < repeat:
            rnd += 1
            current["round"] = rnd
            for i, a in enumerate(actions, 1):
                sleep(int(a.get("delay_ms", 0)))
                gw, x, y = screen_point(a)
                if x is None:
                    log.warning(L(f"Vị trí {i}: không thấy cửa sổ game của {a.get('win')} -> bỏ qua.",
                                  f"Position {i}: no game window of {a.get('win')} -> skipped."))
                    continue
                current["step"] = f"{i}/{len(actions)}"
                for k in range(max(1, int(a.get("clicks", 1)))):
                    if job.stopped:
                        raise Stopped()
                    if gw is not None:
                        windows.activate(gw)
                    inp.click_screen(x, y, a.get("button", "left"))
                    if k + 1 < int(a.get("clicks", 1)):
                        sleep(int(a.get("click_interval_ms", 100)))
            log.info(L(f"Xong vòng {rnd}", f"Round {rnd} done") + (f"/{repeat}" if repeat else ""))
            if not repeat or rnd < repeat:
                sleep(int(profile.get("delay_between_rounds_ms", 0)))
    except Stopped:
        pass
    finally:
        log.info(L("ĐÃ DỪNG CLICK MAKER", "CLICK MAKER STOPPED"))
