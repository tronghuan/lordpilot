"""
game_lang.py
============
Tự nhận biết game đang để tiếng Việt hay tiếng Anh.

Cách 1 (luôn dùng được, không cần ảnh mẫu): đọc chữ trên màn hình game bằng OCR rồi
đếm cụm từ tiếng Việt / tiếng Anh hay gặp trên giao diện. OCR đọc tiếng Việt ra không
dấu ("Liên minh" -> "Lienminh") nên cụm từ viết không dấu, không khoảng trắng.
Dòng chat bị bỏ qua (người chơi chat tiếng Anh trong game tiếng Việt).

Cách 2 (khi có ảnh mẫu "probe" ở CẢ 2 ngôn ngữ): so ảnh vi và en, bên nào khớp hơn.

Kết quả chỉ tin khi chênh lệch rõ; không rõ -> None (UI hỏi người dùng chọn).
"""

import logging
from dataclasses import dataclass, field

from core import ocr

log = logging.getLogger(__name__)

# Cụm từ (không dấu, bỏ khoảng trắng) hay gặp trên giao diện game. So trên chữ đã bỏ
# khoảng trắng vì OCR hay dính chữ ("Lienminh", "Motdukhachdang").
VI_PHRASES = """
lienminh trinhsat phieuluu sukien giatri chieumo dangnhap tienphong hanhtrinh trungtam thanhpho
dukhach congthanh nhiemvu phanthuong thamgia chientranh quaivat bando tainguyen nangcap xaydung
nghiencuu khobau cuahang sudung xacnhan huybo dichchuyen tieptuc dongy lucchien thanhtri mienphi
luongthuc hoanthanh tancong hanhquan daoquan tuyenmo lammoi tuongtruyenthuyet nhantatca vienchinh
mynhan quanly thongtin hotro timkiem toado capdo trieuhoi chodem
""".split()

EN_PHRASES = """
alliance scout adventure recruit event value rewards claim gold food lumber stone iron troops
general research build upgrade worldmap items cancel confirm close quest daily ranking monster
rally kingdom teleport search level speed boost collect gather march attack refresh historic
tavern portraits unlocked mail
""".split()

MIN_HITS = 3          # cần ít nhất ngần này cụm từ
RATIO = 3.0           # bên thắng phải nhiều gấp ngần này lần bên thua


@dataclass
class LangResult:
    lang: str = None             # "vi" / "en" / None (không chắc)
    method: str = ""             # ocr / template
    vi: float = 0.0
    en: float = 0.0
    words: list = field(default_factory=list)


def detect_by_ocr(screen):
    if screen is None:
        return LangResult(method="ocr")
    # bỏ dòng chat (người chơi gõ tiếng gì cũng được): có tag liên minh "[ABC]" hoặc "tên: nội dung"
    texts = [t for t, _pos, conf in ocr.read(screen)
             if conf >= 0.5 and "[" not in t and "]" not in t and ":" not in t.strip(":")[:-1]]
    joined = "|".join(ocr.norm(t).replace(" ", "") for t in texts)
    vi = sum(joined.count(p) for p in VI_PHRASES)
    en = sum(joined.count(p) for p in EN_PHRASES)
    lang = None
    if vi >= MIN_HITS and vi >= RATIO * max(en, 1):
        lang = "vi"
    elif en >= MIN_HITS and en >= RATIO * max(vi, 1):
        lang = "en"
    return LangResult(lang, "ocr", vi, en, texts[:40])


def detect_by_templates(vision, gw, screen, thresh=0.80, margin=0.08):
    """So các ảnh probe có ở cả vi và en. None nếu không có probe đủ 2 ngôn ngữ."""
    lib = vision.lib
    best = {"vi": 0.0, "en": 0.0}
    usable = 0
    for feature, name in lib.probes():
        st = lib.status(feature, name)
        if not (st.get("vi") and st.get("en")) or "common" in st.values():
            continue
        usable += 1
        for lang in ("vi", "en"):
            m = vision.find(gw, screen, feature, name, thresh, lang=lang)
            if m:
                best[lang] = max(best[lang], m.score)
    if not usable:
        return None
    lang = None
    if best["vi"] >= thresh and best["vi"] >= best["en"] + margin:
        lang = "vi"
    elif best["en"] >= thresh and best["en"] >= best["vi"] + margin:
        lang = "en"
    return LangResult(lang, "template", best["vi"], best["en"])


def detect(vision, gw, screen):
    res = None
    try:
        res = detect_by_templates(vision, gw, screen)
    except Exception as e:
        log.warning(f"Nhận ngôn ngữ bằng ảnh mẫu lỗi: {e}")
    if res and res.lang:
        return res
    try:
        return detect_by_ocr(screen)
    except Exception as e:
        log.warning(f"Nhận ngôn ngữ bằng OCR lỗi: {e}")
        return res or LangResult()
