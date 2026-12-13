"""
store.py
========
Dữ liệu của Săn boss:
  - cấu hình (trong settings.json -> features.boss_hunt): tài khoản, đạo quân, ưu tiên, nguồn tọa độ
  - DATA/boss_hunt/bosses.json     tọa độ boss đã nhập
  - DATA/boss_hunt/hunted.json     boss đã có tài khoản bay tới (mọi tài khoản bỏ qua 1 thời gian)
  - DATA/boss_hunt/positions.json  vị trí nút cố định đã học (click thẳng, khỏi tìm ảnh)
  - DATA/boss_hunt/stats.jsonl     mỗi lần xuất quân 1 dòng (thống kê)
  - DATA/boss_hunt/armies/<id>/    ảnh ô tướng Ready / Waiting của từng tài khoản (tự chụp)
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field

from core import paths
from core import settings as settings_mod
from core.settings import read_json, write_json
from features.boss_hunt import catalog
from features.boss_hunt.bosses import BossList

log = logging.getLogger(__name__)

FEATURE = "boss_hunt"
DIR = os.path.join(paths.DATA_DIR, FEATURE)
ARMY_NUMBERS = (1, 2, 3, 4)

DEFAULTS = {
    "accounts": [],
    "priority_on": True,
    "priority": [],               # loại boss theo thứ tự ưu tiên (trong 1 loại: level cao trước)
    "hunted_minutes": 60,         # boss đã bay tới -> mọi tài khoản bỏ qua bấy nhiêu phút
    "list_max_age": 120,          # tọa độ nhập vào quá bấy nhiêu phút -> coi như boss đã mất (0 = không)
    "label_check": True,          # kiểm tra nhãn boss trước khi bấm vào boss
    "zoom_reset": True,           # bắt đầu chạy: M vào thành, M ra bản đồ (zoom mặc định)
    "server": "",                 # số server (kingdom) - ghi vào file xuất để chia sẻ đúng server
    "evonai": {"on": False, "port": 9222},
}


@dataclass
class Account:
    id: str
    name: str
    user: str = ""                # user Windows chạy game ("" = user hiện tại)
    enabled: bool = True
    city: tuple | None = None
    armies: dict = field(default_factory=lambda: {n: {} for n in ARMY_NUMBERS})   # {1: {"Golem": {3, 4}}}

    def armies_for(self, boss):
        """Đạo quân (1-4) được giao đánh loại + level của boss."""
        out = []
        for n in ARMY_NUMBERS:
            levels = self.armies.get(n, {}).get(boss.category)
            if levels and (boss.level is None or boss.level in levels):
                out.append(n)
        return out

    def can_hit(self, boss):
        return bool(self.armies_for(boss))

    def army_summary(self, n):
        chosen = self.armies.get(n, {})
        return ", ".join(f"{c} {catalog.format_levels(chosen[c])}" for c in catalog.CATEGORIES if chosen.get(c))

    def army_dir(self):
        return os.path.join(DIR, "armies", self.id)

    def army_image(self, n, kind):
        """kind = 'Ready' (ô có tướng) / 'Waiting' (ô trống '+')."""
        return os.path.join(self.army_dir(), f"March{n}_{kind}.png")

    def to_json(self):
        return {"id": self.id, "name": self.name, "user": self.user, "enabled": self.enabled,
                "city": list(self.city) if self.city else None,
                "armies": {str(n): {c: sorted(lv) for c, lv in ch.items() if lv} for n, ch in self.armies.items()}}

    @staticmethod
    def from_json(d):
        armies = {n: {} for n in ARMY_NUMBERS}
        for k, chosen in (d.get("armies") or {}).items():
            try:
                n = int(k)
            except ValueError:
                continue
            if n in armies:
                armies[n] = {c: set(lv) for c, lv in chosen.items() if lv and c in catalog.LEVELS}
        city = d.get("city")
        return Account(d.get("id") or new_id(), d.get("name") or "?", d.get("user") or "",
                       bool(d.get("enabled", True)), tuple(city) if city else None, armies)


def new_id():
    return uuid.uuid4().hex[:8]


class Store:
    def __init__(self, ctx):
        self.ctx = ctx
        os.makedirs(DIR, exist_ok=True)
        self.cfg = settings_mod.feature(ctx.settings, FEATURE, DEFAULTS)
        self.accounts = [Account.from_json(a) for a in self.cfg["accounts"]]
        self.cfg["priority"] = [c for c in self.cfg["priority"] if c in catalog.LEVELS]
        self.bosses = BossList(os.path.join(DIR, "bosses.json"))
        self.stats = AttackStats(os.path.join(DIR, "stats.jsonl"))
        self.army_meta = read_json(os.path.join(DIR, "armies", "meta.json"), {}) or {}

    def save(self):
        self.cfg["accounts"] = [a.to_json() for a in self.accounts]
        self.ctx.save()

    def save_army_image(self, acc, n, kind, img, client_size):
        from core.matcher import write_image
        path = acc.army_image(n, kind)
        write_image(path, img)
        self.army_meta[f"{acc.id}/{n}/{kind}"] = list(client_size)
        write_json(os.path.join(DIR, "armies", "meta.json"), self.army_meta)
        return path

    def army_ref(self, acc, n, kind):
        v = self.army_meta.get(f"{acc.id}/{n}/{kind}")
        return tuple(v) if v else None

    def wanted_levels(self, accounts=None):
        """{loại: [level]} mà đạo quân của các tài khoản (đang bật) được giao."""
        wanted = {}
        for a in accounts if accounts is not None else [a for a in self.accounts if a.enabled]:
            for chosen in a.armies.values():
                for c, lv in chosen.items():
                    wanted.setdefault(c, set()).update(lv)
        return {c: sorted(lv) for c, lv in wanted.items()}


# ======================================================================== nhớ giữa các lần chạy
class HuntHistory:
    """Tọa độ đã có tài khoản bay tới (đánh / boss mất) -> mọi tài khoản bỏ qua ttl phút."""

    def __init__(self, ttl_minutes, path=None):
        self.path = path or os.path.join(DIR, "hunted.json")
        self.ttl = ttl_minutes * 60
        self._lock = threading.Lock()
        now = time.time()
        self.data = {k: t for k, t in (read_json(self.path, {}) or {}).items() if now - t < self.ttl}

    def done_ago(self, x, y):
        t = self.data.get(f"{x},{y}")
        if t is None or time.time() - t >= self.ttl:
            return None
        return (time.time() - t) / 60

    def add(self, x, y):
        with self._lock:
            self.data[f"{x},{y}"] = time.time()
            write_json(self.path, self.data)


class PositionMemory:
    """
    Nút cố định (Step1, Step2, Step5, Step11, Step13) tìm bằng ảnh rồi ghi lại vị trí; đủ
    `confirm` lần liên tiếp cùng chỗ -> click thẳng. Cứ `recheck` lần lại kiểm tra bằng ảnh.
    Vị trí lưu theo kích thước cửa sổ (tương đối góc cửa sổ) -> đổi kích thước thì học lại.
    """

    def __init__(self, confirm=5, recheck=20, tol=3, path=None):
        self.path = path or os.path.join(DIR, "positions.json")
        self.confirm, self.recheck, self.tol = confirm, recheck, tol
        self._lock = threading.Lock()
        self.data = read_json(self.path, {}) or {}

    @staticmethod
    def _key(name, gw):
        return f"{name}@{gw.width}x{gw.height}"

    def learned(self, name, gw):
        with self._lock:
            e = self.data.get(self._key(name, gw))
            if not e or e["count"] < self.confirm:
                return None
            e["uses"] = e.get("uses", 0) + 1
            if self.recheck and e["uses"] % self.recheck == 0:
                return None
            return (gw.left + e["pos"][0], gw.top + e["pos"][1])

    def record(self, name, gw, pos):
        with self._lock:
            key = self._key(name, gw)
            rel = [pos[0] - gw.left, pos[1] - gw.top]
            e = self.data.get(key)
            if e and abs(e["pos"][0] - rel[0]) <= self.tol and abs(e["pos"][1] - rel[1]) <= self.tol:
                e["count"] += 1
            else:
                self.data[key] = {"pos": rel, "count": 1, "uses": 0}
            write_json(self.path, self.data)

    def forget(self, name, gw):
        with self._lock:
            if self.data.pop(self._key(name, gw), None) is not None:
                write_json(self.path, self.data)


# ======================================================================== thống kê
@dataclass
class StatEntry:
    count: int = 0
    armies: Counter = field(default_factory=Counter)
    last: float = 0.0


class AttackStats:
    KEEP_DAYS = 90

    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        self.version = 0
        cutoff = time.time() - self.KEEP_DAYS * 86400
        self.records = []
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if r.get("t", 0) >= cutoff:
                        self.records.append(r)
        except FileNotFoundError:
            pass

    def add(self, account, boss, army):
        r = {"t": round(time.time(), 1), "acc": account, "cat": boss.category, "lv": boss.level,
             "name": boss.name, "x": boss.x, "y": boss.y, "army": army}
        with self._lock:
            self.records.append(r)
            self.version += 1
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def summary(self, since=0.0):
        """{tài khoản: {(loại, level): StatEntry}}."""
        out = {}
        with self._lock:
            records = [r for r in self.records if r["t"] >= since]
        for r in records:
            e = out.setdefault(r["acc"], {}).setdefault((r["cat"], r["lv"]), StatEntry())
            e.count += 1
            e.armies[r["army"]] += 1
            e.last = max(e.last, r["t"])
        return out
