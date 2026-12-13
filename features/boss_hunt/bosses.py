"""
bosses.py
=========
Tọa độ boss: đọc từ chữ dán vào, file txt / json / csv / Excel (.xlsx), xuất file để chia sẻ,
và danh sách tọa độ đã lưu (DATA/boss_hunt/bosses.json, mỗi boss nhớ lúc thêm để bỏ boss cũ).

Chữ nhận được nhiều kiểu, mỗi dòng 1 boss:
    Lv.3 Excellent Bayar Knight X:698 Y:551
    382 878  Yêu tinh Vàng
    Golem 687:795 lv5
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import threading
import time
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from core.settings import read_json, write_json
from features.boss_hunt import catalog

MAP_MIN, MAP_MAX = 1, 1199          # bản đồ là hình vuông 1200 x 1200

LEVEL_RE = re.compile(r"(?:\bLv|\bLevel|\bCấp|\bCap)\.?\s*(\d{1,2})\b", re.IGNORECASE)
XY_RE = re.compile(r"\bX\s*:?\s*(\d{1,4})\s*[,;]?\s*Y\s*:?\s*(\d{1,4})", re.IGNORECASE)
SEP_PAIR_RE = re.compile(r"(?<![\d.])(\d{1,4})\s*[:,;/]\s*(\d{1,4})(?![\d.])")   # 687:795, 687,795
PAIR_RE = re.compile(r"(?<![\d.])(\d{1,4})\s+(\d{1,4})(?![\d.])")                  # 382 878
NOISE_RE = re.compile(r"\(\s*boss\s*\)|\bxy\s*:|[|()\[\]]", re.IGNORECASE)


@dataclass
class Boss:
    name: str
    level: int | None
    x: int
    y: int
    source: str = ""            # manual / file / evonai / ...
    added_at: float = 0.0       # lúc thêm vào danh sách (epoch giây)
    _cat: str = field(default="", repr=False, compare=False)

    @property
    def xy(self):
        return (self.x, self.y)

    @property
    def label(self):
        return f"Lv.{self.level} {self.name}" if self.level else self.name

    @property
    def category(self):
        if not self._cat:
            self._cat = catalog.category_of(self.name)
        return self._cat

    def to_json(self):
        return {"name": self.name, "level": self.level, "x": self.x, "y": self.y,
                "source": self.source, "added_at": round(self.added_at, 1)}


def distance(a, b):
    return math.dist(a, b)


def _valid(x, y):
    return MAP_MIN <= x <= MAP_MAX and MAP_MIN <= y <= MAP_MAX


def _clean_name(text):
    text = NOISE_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" \t-–—:,;.")


# ======================================================================== chữ
def parse_line(line):
    """1 dòng chữ -> Boss, None nếu không có cặp tọa độ hợp lệ."""
    text = (line or "").strip()
    if not text:
        return None
    level = None
    m = LEVEL_RE.search(text)
    if m:
        level = int(m.group(1))
        text = text[:m.start()] + " " + text[m.end():]
    m = XY_RE.search(text) or SEP_PAIR_RE.search(text) or PAIR_RE.search(text)
    if not m:
        return None
    x, y = int(m.group(1)), int(m.group(2))
    if not _valid(x, y):
        return None
    name = _clean_name(text[:m.start()] + " " + text[m.end():])
    return Boss(name or "?", level, x, y)


def parse_text(text):
    """Nhiều dòng -> [Boss], bỏ dòng rác và tọa độ trùng (giữ dòng đầu)."""
    return _dedup(parse_line(line) for line in (text or "").splitlines())


def _dedup(items):
    seen, out = set(), []
    for b in items:
        if b and b.xy not in seen:
            seen.add(b.xy)
            out.append(b)
    return out


# ======================================================================== file
X_KEYS = {"x", "toadox", "coordx", "posx"}
Y_KEYS = {"y", "toadoy", "coordy", "posy"}
LEVEL_KEYS = {"level", "lv", "lvl", "cap", "caodo"}
NAME_KEYS = {"name", "boss", "ten", "tenboss", "loai", "type", "monster", "quai"}
COORD_KEYS = {"coord", "coords", "coordinate", "coordinates", "toado", "xy", "location", "vitri", "pos", "position"}


def _key(text):
    return re.sub(r"[^a-z0-9]", "", catalog._plain(str(text)))


def _int(v):
    try:
        return int(float(str(v).strip()))
    except (TypeError, ValueError):
        return None


def _from_fields(name, level, x, y, coord):
    """Boss từ các cột/khóa đã tách; coord = chuỗi 'X:1 Y:2' / '1:2' / [1, 2] khi không có x, y riêng."""
    if (x is None or y is None) and coord not in (None, ""):
        if isinstance(coord, (list, tuple)) and len(coord) >= 2:
            x, y = _int(coord[0]), _int(coord[1])
        else:
            b = parse_line(str(coord))
            if b:
                x, y = b.x, b.y
    x, y = _int(x), _int(y)
    if x is None or y is None or not _valid(x, y):
        return None
    lv = _int(level)
    name = _clean_name(str(name or ""))
    if lv is None and name:
        m = LEVEL_RE.search(name)
        if m:
            lv = int(m.group(1))
            name = _clean_name(name[:m.start()] + " " + name[m.end():])
    return Boss(name or "?", lv, x, y)


def _from_dict(d):
    keys = {_key(k): v for k, v in d.items()}

    def pick(names):
        return next((keys[k] for k in names if k in keys), None)

    return _from_fields(pick(NAME_KEYS), pick(LEVEL_KEYS), pick(X_KEYS), pick(Y_KEYS), pick(COORD_KEYS))


def _from_rows(rows):
    """Bảng (csv / Excel): có dòng tiêu đề x/y/name/level -> theo cột; không có -> mỗi dòng như chữ."""
    rows = [[("" if c is None else str(c)).strip() for c in r] for r in rows]
    rows = [r for r in rows if any(r)]
    out = []
    header = None
    for i, r in enumerate(rows[:5]):
        keys = [_key(c) for c in r]
        if (any(k in X_KEYS for k in keys) and any(k in Y_KEYS for k in keys)) or any(k in COORD_KEYS for k in keys):
            header = (i, keys)
            break
    if header:
        i0, keys = header
        for r in rows[i0 + 1:]:
            b = _from_dict({keys[j]: r[j] for j in range(min(len(keys), len(r))) if keys[j]})
            out.append(b)
    else:
        out = [parse_line(" ".join(r)) for r in rows]
    return _dedup(out)


def _from_json(data):
    if isinstance(data, dict):
        for k in ("bosses", "items", "data", "list", "coords", "monsters"):
            if isinstance(data.get(k), list):
                return _from_json(data[k])
        return _dedup([_from_dict(data)])
    out = []
    for item in data if isinstance(data, list) else []:
        if isinstance(item, dict):
            out.append(_from_dict(item))
        elif isinstance(item, str):
            out.append(parse_line(item))
        elif isinstance(item, (list, tuple)):
            out.append(parse_line(" ".join(str(c) for c in item)))
    return _dedup(out)


def _col_index(ref):
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path):
    """Mọi dòng của mọi sheet trong file .xlsx (không cần cài Excel / thư viện ngoài)."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    rows = []
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))
        sheets = sorted((n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)),
                        key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
        for name in sheets:
            root = ET.fromstring(z.read(name))
            for row in root.iter(f"{{{ns['m']}}}row"):
                cells = {}
                for c in row.findall("m:c", ns):
                    t = c.get("t")
                    if t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter(f"{{{ns['m']}}}t"))
                    else:
                        v = c.find("m:v", ns)
                        val = v.text if v is not None else ""
                        if t == "s" and val:
                            val = shared[int(val)]
                    ref = c.get("r")
                    cells[_col_index(ref) if ref else len(cells)] = val
                if cells:
                    rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
    return rows


def _read_text(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-16", "cp1258", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def read_file(path):
    """File txt / json / csv / xlsx -> [Boss]. Lỗi định dạng -> ValueError."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx":
        return _from_rows(read_xlsx(path))
    if ext == ".xls":
        raise ValueError("xls")
    text = _read_text(path)
    if ext == ".json" or text.lstrip()[:1] in ("[", "{"):
        try:
            return _from_json(json.loads(text))
        except ValueError:
            if ext == ".json":
                raise
    if ext in (".csv", ".tsv"):
        dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t|") if text.strip() else csv.excel
        return _from_rows(csv.reader(io.StringIO(text), dialect))
    return parse_text(text)


def write_file(path, bosses, server=""):
    """Xuất danh sách để chia sẻ: .json (kèm server), .csv, hoặc .txt (mỗi dòng 1 boss)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        write_json(path, {"app": "LordPilot", "format": 1, "server": server,
                          "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                          "bosses": [{"name": b.name, "level": b.level, "x": b.x, "y": b.y} for b in bosses]})
    elif ext == ".csv":
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["name", "level", "x", "y"])
            for b in bosses:
                w.writerow([b.name, b.level or "", b.x, b.y])
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(f"{b.label} X:{b.x} Y:{b.y}" for b in bosses) + "\n")


# ======================================================================== danh sách đã lưu
class BossList:
    """Tọa độ boss người dùng nhập / nhập file (dùng chung giữa UI và bot, an toàn luồng)."""

    def __init__(self, path):
        self.path = path
        self._lock = threading.RLock()
        self.version = 0
        self.items = []
        self.load()

    def load(self):
        data = read_json(self.path, {}) or {}
        items = []
        for d in data.get("bosses", []):
            try:
                items.append(Boss(d["name"], d.get("level"), int(d["x"]), int(d["y"]),
                                  d.get("source", ""), float(d.get("added_at", 0))))
            except (KeyError, TypeError, ValueError):
                continue
        with self._lock:
            self.items = items
            self.version += 1

    def _save(self):
        write_json(self.path, {"bosses": [b.to_json() for b in self.items]})
        self.version += 1

    def all(self):
        with self._lock:
            return list(self.items)

    def add(self, bosses, source):
        """Thêm / làm mới boss (cùng tọa độ -> cập nhật tên, level, giờ). Trả về (mới, cập nhật)."""
        now = time.time()
        added = updated = 0
        with self._lock:
            index = {b.xy: i for i, b in enumerate(self.items)}
            for b in bosses:
                nb = Boss(b.name, b.level, b.x, b.y, source, now)
                if b.xy in index:
                    self.items[index[b.xy]] = nb
                    updated += 1
                else:
                    index[b.xy] = len(self.items)
                    self.items.append(nb)
                    added += 1
            self._save()
        return added, updated

    def remove(self, xys):
        xys = set(xys)
        with self._lock:
            before = len(self.items)
            self.items = [b for b in self.items if b.xy not in xys]
            if len(self.items) != before:
                self._save()
            return before - len(self.items)

    def clear(self):
        with self._lock:
            self.items = []
            self._save()

    @staticmethod
    def _fresh(b, max_age_min, now):
        return not max_age_min or now - b.added_at < max_age_min * 60

    def valid(self, max_age_min):
        """Boss chưa quá hạn (thêm trong vòng max_age_min phút; 0 = không hết hạn)."""
        now = time.time()
        with self._lock:
            return [b for b in self.items if self._fresh(b, max_age_min, now)]

    def purge_expired(self, max_age_min):
        now = time.time()
        with self._lock:
            before = len(self.items)
            self.items = [b for b in self.items if self._fresh(b, max_age_min, now)]
            if len(self.items) != before:
                self._save()
            return before - len(self.items)
