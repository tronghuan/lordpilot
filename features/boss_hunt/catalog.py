"""
catalog.py
==========
Loại boss + level (theo bộ lọc của evonai.app), đổi tên boss -> loại, tên ảnh nhãn.

Tên boss trong danh sách tọa độ không luôn trùng tên loại ("Excellent Bayar Knight" thuộc
"Bayard Knight"; Phoenix / Fafnir / Behemoth thuộc "Boss"), nên category_of() so theo TỪ:
mỗi từ của tên loại phải có 1 từ trong tên boss trùng 5 chữ cái đầu (từ ngắn hơn 5 chữ
phải trùng hẳn). Tên tiếng Việt đổi qua ALIASES trước. Không khớp loại nào -> "Boss".
"""

import re
import unicodedata

BOSS = "Boss"

CATALOG = [
    ("Aglaope", [1]),
    ("Bayard Knight", list(range(1, 6))),
    (BOSS, list(range(1, 24))),
    ("Cerberus", list(range(1, 6))),
    ("Golden Goblin", [7]),
    ("Golem", list(range(1, 8))),
    ("Greedy Goblin", [1, 4]),
    ("Hydra", list(range(1, 7))),
    ("Lava Turtle", list(range(1, 8))),
    ("Nian", list(range(1, 7))),
    ("Pan (Ground)", list(range(1, 8))),
    ("Pan (Mounted)", list(range(1, 8))),
    ("Pan (Ranged)", list(range(1, 8))),
    ("Pumpkin Monster", list(range(1, 9))),
    ("Sphinx", list(range(1, 9))),
    ("Taotie", list(range(1, 4))),
    ("Warlord", list(range(1, 8))),
    ("Witch", list(range(1, 8))),
    ("Ymir", list(range(1, 8))),
]
CATEGORIES = [c for c, _ in CATALOG]
LEVELS = dict(CATALOG)

# Tên tiếng Việt trong game (không dấu, chữ thường) -> tên tiếng Anh để tìm loại
ALIASES = {
    "yeu tinh vang": "Golden Goblin",
    "yeu tinh tham lam": "Greedy Goblin",
    "nguoi da": "Golem",
    "hiep si bayar": "Bayard Knight",
    "phu thuy": "Witch",
    "rua dung nham": "Lava Turtle",
    "quai vat bi ngo": "Pumpkin Monster",
    "nhan su": "Sphinx",
    "lanh chua": "Warlord",
    "phuong hoang": "Phoenix",
    "quai vat khong lo": "Behemoth",
}

# Nhãn trên bản đồ chỉ ghi "Pan" cho cả 3 loại Pan -> dùng chung 1 bộ ảnh
LABEL_GROUP = {"Pan (Ground)": "pan", "Pan (Mounted)": "pan", "Pan (Ranged)": "pan"}


def _plain(text):
    s = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _words(text):
    return re.findall(r"[a-z0-9]+", _plain(text))


def _same_word(a, b):
    if len(a) < 5 or len(b) < 5:
        return a == b
    return a[:5] == b[:5]


_MATCH_ORDER = sorted((c for c in CATEGORIES if c != BOSS), key=lambda c: -len(_words(c)))


def english_name(name):
    """Thay cụm tiếng Việt quen thuộc bằng tên tiếng Anh ('Người Đá' -> 'Golem')."""
    plain = " ".join(_words(name))
    for vi, en in ALIASES.items():
        if vi in plain:
            return en
    return name


def category_of(name):
    """Tên boss (vd 'Excellent Bayar Knight', 'Người đá') -> loại trong CATALOG."""
    words = _words(english_name(name))
    for cat in _MATCH_ORDER:
        if all(any(_same_word(cw, w) for w in words) for cw in _words(cat)):
            return cat
    return BOSS


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", _plain(text)).strip("_")


def label_name(category, level):
    """Tên ảnh mẫu nhãn boss, vd ('Golem', 3) -> 'labels/golem_3'."""
    return f"labels/{LABEL_GROUP.get(category) or slug(category)}_{level}"


def format_levels(levels):
    """{1,2,3,5,7,8} -> 'Lv.1-3, 5, 7-8'."""
    levels = sorted(levels)
    if not levels:
        return ""
    parts, start, prev = [], levels[0], levels[0]
    for lv in levels[1:] + [None]:
        if lv is not None and lv == prev + 1:
            prev = lv
            continue
        parts.append(f"{start}" if start == prev else f"{start}-{prev}")
        if lv is not None:
            start = prev = lv
    return "Lv." + ", ".join(parts)
