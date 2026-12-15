"""
selftest.py
===========
`LordPilot.exe --selftest`: kiểm tra không cần giao diện, ghi DATA/logs/selftest.txt.
Dùng để thử bản đóng gói trên máy sạch và để người dùng gửi khi báo lỗi.
"""

import os
import platform
import sys
import time
import traceback

import cv2
import numpy as np

from core import matcher, paths
from core.i18n import set_language
from version import APP_NAME, VERSION


def _synthetic_matcher_test(lib):
    """Lấy 1 ảnh mẫu thật, dán vào nền nhiễu ở nhiều tỉ lệ, kiểm tra tìm đúng chỗ + tỉ lệ."""
    files = lib.files("boss_hunt", "Step11", "vi", fallback=False) or lib.files("tavern", "F5", "vi", fallback=False)
    if not files:
        return ["matcher: SKIP (không có ảnh mẫu)"]
    tpl = matcher.read_image(files[0].path)
    rng = np.random.default_rng(1)
    lines = []
    for s in (0.6, 0.85, 1.0, 1.38, 1.7):
        bg = rng.integers(0, 255, (900, 1600, 3), dtype=np.uint8)
        bg = cv2.GaussianBlur(bg, (0, 0), 3)
        t = matcher.scale_image(tpl, s)
        x, y = 700, 400
        bg[y:y + t.shape[0], x:x + t.shape[1]] = t
        t0 = time.time()
        m = matcher.find(bg, [tpl], 0.85)
        ok = m and m.score >= 0.85 and abs(m.x - x) <= 3 and abs(m.y - y) <= 3 and abs(m.scale - s) <= 0.03
        lines.append(f"matcher scale {s:.2f}: {'OK' if ok else 'FAIL'} score={m.score if m else 0:.3f} "
                     f"found={m.scale if m else 0:.2f} at=({m.x if m else -1},{m.y if m else -1}) "
                     f"{time.time() - t0:.2f}s")
    return lines


def _ocr_test(lib):
    """Đọc chữ trên ảnh mẫu có chữ - kiểm tra model OCR có trong gói và chạy được."""
    from core import ocr
    files = lib.files("daily_vip", "NhanTatCa", "vi", fallback=False)
    if not files:
        return ["ocr: SKIP"]
    t0 = time.time()
    text = " ".join(t for t, _p, _c in ocr.read(matcher.read_image(files[0].path)))
    ok = "nhan" in ocr.norm(text).replace(" ", "")
    return [f"ocr: {'OK' if ok else 'FAIL'} '{text}' {time.time() - t0:.1f}s"]


def _boss_hunt_test(lib):
    """Đọc tọa độ nhiều kiểu chữ + file xlsx tự tạo, tìm nhãn boss giả, có đủ ảnh nhãn đi kèm."""
    import tempfile
    import zipfile
    from features.boss_hunt import bosses as B, catalog, labels
    lines = []
    found = B.parse_text("Lv.3 Excellent Bayar Knight X:698 Y:551\n382 878  Yêu tinh Vàng\n"
                         "Người Đá cấp 4 X:12 Y:13\nrác")
    got = [(b.category, b.level, b.xy) for b in found]
    want = [("Bayard Knight", 3, (698, 551)), ("Golden Goblin", None, (382, 878)), ("Golem", 4, (12, 13))]
    lines.append(f"boss_hunt parse: {'OK' if got == want else 'FAIL ' + str(got)}")
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    with tempfile.TemporaryDirectory() as d:
        x = os.path.join(d, "t.xlsx")
        with zipfile.ZipFile(x, "w") as z:
            z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{ns}"><si><t>boss</t></si><si><t>x</t></si><si><t>y</t></si><si><t>Hydra</t></si></sst>')
            z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{ns}"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
                       f'<c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row><row r="2"><c r="A2" t="s"><v>3</v></c>'
                       f'<c r="B2"><v>111</v></c><c r="C2"><v>222</v></c></row></sheetData></worksheet>')
        rows = [(b.category, b.xy) for b in B.read_file(x)]
    lines.append(f"boss_hunt xlsx: {'OK' if rows == [('Hydra', (111, 222))] else 'FAIL ' + str(rows)}")
    lines.append(f"boss_hunt label: {'OK' if labels.synthetic_ok() else 'FAIL'}")
    n = sum(1 for c, lvs in catalog.CATALOG for lv in lvs if lib.files("boss_hunt", catalog.label_name(c, lv), "vi", fallback=False))
    lines.append(f"boss_hunt label images (vi): {n}")
    return lines


def run():
    from core.context import AppContext
    paths.ensure_dirs()
    out = [f"{APP_NAME} {VERSION}", f"frozen={paths.FROZEN} python={sys.version.split()[0]}",
           f"windows={platform.platform()}", f"data={paths.DATA_DIR}", f"bundle={paths.BUNDLE_DIR}", ""]
    ok = True
    try:
        ctx = AppContext()
        set_language(ctx.settings["ui_lang"])
        names = {f: len(ctx.lib.names(f)) for f in ("core", "boss_hunt", "viking", "daily_vip", "rallies", "greet", "tavern", "black_market", "bubble")}
        out.append(f"templates: {names}")
        out += _synthetic_matcher_test(ctx.lib)
        out += _ocr_test(ctx.lib)
        out += _boss_hunt_test(ctx.lib)
        ok = all("FAIL" not in line for line in out)
        out.append("")
        for c in ctx.run_checks(detect_language=True):
            out.append(f"[{c.state.upper()}] {c.title}: {c.detail}")
    except Exception:
        ok = False
        out.append(traceback.format_exc())
    out.append("")
    out.append("RESULT: " + ("OK" if ok else "FAIL"))
    path = os.path.join(paths.LOG_DIR, "selftest.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    return 0 if ok else 1
