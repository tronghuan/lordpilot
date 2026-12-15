"""
client.py
=========
1 tài khoản = 1 cửa sổ game: mọi thao tác tìm ảnh / click để đánh 1 boss.

Luồng đánh 1 boss:
  Step1 (thanh tọa độ) -> Step2 (popup) -> ô X / ô Y (vị trí lấy bên trong ảnh Step2)
  -> Step5 (Tiến hành) -> nhãn boss (còn không?) -> bấm boss -> Step7 (Tấn công)
  -> Step8 (Tấn công solo) -> MarchN (chọn đạo) -> ô tướng (đạo đã về?) -> Step11 (Hành quân)
  -> Step12 (xác nhận, nếu có) -> Step13 (về bản đồ)
Mọi khoảng cách / vùng tính ở cửa sổ chuẩn cao 991 px rồi nhân theo tỉ lệ giao diện.
Log song ngữ qua L(vi, en).
"""

import logging
import re
import time

import cv2

from core import capture, input as inp, matcher, ocr, rescue, windows
from core.i18n import L
from core.vision import DEFAULT_REF_H
from features.boss_hunt import catalog

log = logging.getLogger("boss_hunt")
FEATURE = "boss_hunt"

THRESH = {"Step1": 0.55, "Step13": 0.75, "hq4": 0.80}   # còn lại 0.85
DEFAULT_THRESH = 0.85
LEARN_STEPS = {"Step1", "Step2", "Step5", "Step11", "Step13"}   # Step8 đổi chỗ theo loại boss -> không học

UI_DELAY = 0.8
MAP_LOAD = 3.0
AFTER_CONFIRM = 3.0
CITY_TOGGLE_DELAY = 3.0
BATTLE_SECONDS = 8
MARCH_BUFFER = 5
DEFAULT_ROUNDTRIP = 300          # không đọc được thời gian hành quân -> coi 1 lượt mất bấy nhiêu giây
BOSS_OFFSET = (0, -30)           # bấm vào boss: giữa cửa sổ + lệch (px ở cửa sổ chuẩn)
LABEL_AREA = (700, 450)          # vùng tìm nhãn boss quanh giữa màn hình (px ở cửa sổ chuẩn)
LABEL_ZOOM = (0.70, 1.30)        # zoom bản đồ mỗi cửa sổ khác nhau
LABEL_CONF, LEVEL_CONF, RIVAL_MARGIN = 0.60, 0.60, 0.10
ARMY_STATE_CONF = 0.80
MARCH_PANEL = (600, 650)         # bảng "Hành quân" góc trên-trái (px ở cửa sổ chuẩn)
MARCH_HEADER = (0, 120, 320, 190)  # dòng tiêu đề "Hành quân 2/5" (x0, y0, x1, y1 ở cửa sổ chuẩn)
COUNT_RE = re.compile(r"(\d+)\s*/\s*(\d+)")
LABEL_WIDE = (0.45, 1.80)        # chưa khớp nhãn nào ở cửa sổ này -> dò rộng (zoom lạ / màn hình khác)

# Ảnh mẫu không khớp ở tỉ lệ đã học -> core/rescue.py (dò lại tỉ lệ, chữ + màu nút).
FAIL_SHOT_EVERY = 600            # lưu ảnh chụp lỗi mỗi bước tối đa 1 lần / bấy nhiêu giây
OCR_AREA = {                     # vùng đọc chữ của nút (y0, y1, x0, x1 theo tỉ lệ cửa sổ)
    "Step5": (0.30, 0.90, 0.20, 0.80),
    "Step11": (0.50, 1.00, 0.20, 1.00),
    "Step12": (0.25, 0.90, 0.15, 0.85),
}

# kết quả đánh 1 boss
SENT, GONE, FAILED, BUSY = "sent", "gone", "failed", "busy"

# tên hiển thị của từng ảnh mẫu (vi, en)
DESC = {
    "Step1": ("thanh tọa độ (Step1)", "coordinate bar (Step1)"),
    "Step2": ("popup nhập tọa độ (Step2)", "coordinate popup (Step2)"),
    "Step3": ("ô X", "X field"),
    "Step4": ("ô Y", "Y field"),
    "Step5": ("nút Tiến hành (Step5)", "Go button (Step5)"),
    "Step7": ("nút Tấn công (Step7)", "Attack button (Step7)"),
    "Step8": ("nút Tấn công solo (Step8)", "solo Attack button (Step8)"),
    "Step11": ("nút Hành quân (Step11)", "March button (Step11)"),
    "Step12": ("popup xác nhận (Step12)", "confirm popup (Step12)"),
    "Step13": ("nút về bản đồ (Step13)", "back-to-map button (Step13)"),
    "Back": ("nút Quay lại", "Back button"),
}


def desc(name):
    if name.startswith("March"):
        return L(f"ô đạo quân {name[5:]}", f"army slot {name[5:]}")
    vi, en = DESC.get(name, (name, name))
    return L(vi, en)


class Stopped(Exception):
    """Người dùng bấm Dừng / phím dừng."""


class _Prefixed(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        return f"[{self.extra}] {msg}", kwargs


def extract_seconds(text):
    """'HH:MM:SS' / 'MM:SS' / 'SS' -> giây."""
    parts = [p for p in re.sub(r"[^0-9:]", "", text or "").split(":") if p]
    if not 1 <= len(parts) <= 3:
        return None
    sec = 0
    for p in parts:
        sec = sec * 60 + int(p)
    return sec


class GameClient:
    def __init__(self, engine, account, gw):
        self.engine = engine
        self.ctx = engine.ctx
        self.vision = engine.ctx.vision
        self.store = engine.store
        self.acc = account
        self.gw = gw
        self.log = _Prefixed(log, account.name)
        self.positions = engine.positions
        self.army_busy_until = {n: 0.0 for n in (1, 2, 3, 4)}
        self.march_time = None
        self.failed_step = None
        self.gone_reason = None
        self.label_scales = {}
        self.popup = None            # (tâm Step2 trên màn hình, tỉ lệ hoặc None, chỉ số ảnh)
        self._warned = set()
        self._inner = {}
        self._rescued = {}           # (ảnh, kích thước cửa sổ) -> lần dò lại gần nhất
        self._fail_shots = {}
        self.army_scales = {}        # (đạo, Ready/Waiting) -> tỉ lệ đã khớp
        self.label_zoom = None       # tỉ lệ nhãn boss / tỉ lệ giao diện đã khớp ở cửa sổ này

    # ------------------------------------------------------------------ cơ bản
    def _check(self):
        if self.engine.stopping:
            raise Stopped()

    def sleep(self, seconds):
        if self.engine.wait(seconds):
            raise Stopped()

    def refresh_window(self):
        gw = windows.find_window_of_user(self.acc.user)
        if gw is None:
            return False
        if gw.minimized:
            gw = windows.restore(gw)
        self.gw = gw
        return gw.width > 0 and gw.height > 0

    @property
    def s(self):
        """Tỉ lệ giao diện so với cửa sổ chuẩn (991 px)."""
        return self.vision.base_scale(self.gw, self.gw.height, DEFAULT_REF_H)

    def shot(self):
        self._check()
        gw = windows.refresh(self.gw)
        if gw is not None:
            self.gw = gw
        img = capture.capture(self.gw)
        if img is None:
            windows.activate(self.gw)
            time.sleep(0.3)
            img = capture.capture(self.gw)
        return img

    @staticmethod
    def _thresh(name):
        return THRESH.get(name, DEFAULT_THRESH)

    def match(self, name, thresh=None, screen=None):
        """(Match đạt ngưỡng hoặc None, độ khớp tốt nhất, ảnh chụp)."""
        thresh = self._thresh(name) if thresh is None else thresh
        screen = self.shot() if screen is None else screen
        m = self.vision.find(self.gw, screen, FEATURE, name, thresh)
        best = m.score if m else 0.0
        return (m if m and m.score >= thresh else None), best, screen

    def find(self, name, attempts=3, delay=0.8, thresh=None, quiet=False):
        """Tọa độ màn hình của ảnh mẫu (thử vài lần chờ UI, rồi dò lại theo tầng), None nếu không thấy."""
        thresh = self._thresh(name) if thresh is None else thresh
        best = 0.0
        for i in range(attempts):
            m, score, _ = self.match(name, thresh)
            best = max(best, score)
            if m:
                return self.vision.to_screen(self.gw, m)
            if i + 1 < attempts:
                self.sleep(delay)
        pos, _m = self.rescue(name, thresh, best)
        if pos:
            return pos
        if not quiet:
            self.log.warning(L(f"Không thấy {desc(name)} (khớp cao nhất {best:.2f}, cần {thresh}).",
                               f"{desc(name)} not found (best match {best:.2f}, need {thresh})."))
            self.save_fail(name)
        return None

    def expected_scale(self, ref_h=None):
        """Tỉ lệ ảnh mẫu đoán theo chiều cao cửa sổ (chưa tính hệ số đã học)."""
        return self.gw.height / (ref_h or DEFAULT_REF_H)

    def rescue(self, name, thresh, best=0.0):
        """
        Ảnh mẫu không khớp ở tỉ lệ đã học -> core/rescue.py: dò lại tỉ lệ, rồi chữ + màu nút (vùng OCR_AREA).
        Trả về (tọa độ màn hình, Match hoặc None); không thấy -> (None, None).
        """
        pos, m = rescue.find(self.vision, self.gw, self.shot, FEATURE, name, thresh, self.log, OCR_AREA.get(name))
        if pos is None:
            return None, None
        return (self.gw.left + int(pos[0]), self.gw.top + int(pos[1])), m

    def save_fail(self, what, screen=None):
        """Lưu ảnh chụp khi 1 bước lỗi (mỗi bước tối đa 1 lần / FAIL_SHOT_EVERY giây) để xem lại / gửi đi."""
        if time.time() - self._fail_shots.get(what, 0.0) < FAIL_SHOT_EVERY:
            return None
        self._fail_shots[what] = time.time()
        try:
            img = screen if screen is not None else self.shot()
            user = re.sub(r"[^\w.-]", "_", self.acc.user or windows.current_user())
            path = capture.save_shot(img, f"boss_hunt_{user}_{what}_{img.shape[1]}x{img.shape[0]}")
            self.log.info(L("  Đã lưu ảnh chụp: ", "  Screenshot saved: ") + path)
            return path
        except Stopped:
            raise
        except Exception as e:
            self.log.warning(f"save_fail: {e}")
            return None

    def locate(self, name, **kw):
        """Nút cố định: đã học chắc chắn -> click thẳng; chưa -> tìm ảnh rồi học."""
        learn = name in LEARN_STEPS
        if learn:
            pos = self.positions.learned(name, self.gw)
            if pos:
                self.sleep(0.3)
                return pos
        pos = self.find(name, **kw)
        if learn:
            if pos:
                self.positions.record(name, self.gw, pos)
            else:
                self.positions.forget(name, self.gw)
        return pos

    def click(self, pos, what):
        self._check()
        self.log.info(f"  click -> {what} {pos}")
        inp.click(self.gw, pos[0], pos[1])

    def press(self, key, why=""):
        self._check()
        self.log.info(L("  phím ", "  key ") + key.upper() + (f" - {why}" if why else ""))
        inp.press(self.gw, key)

    # ------------------------------------------------------------------ bay tới tọa độ
    def go_to(self, x, y):
        self.log.info(L(f"Tới tọa độ X:{x} Y:{y}", f"Going to X:{x} Y:{y}"))
        bar = self.locate("Step1")
        if not bar:
            self.log.warning(L("Game có đang ở bản đồ thế giới không?", "Is the game on the world map?"))
            return False
        self.click(bar, desc("Step1"))
        self.sleep(UI_DELAY)
        if not self._wait_popup():
            return False
        return self._input("Step3", x) and self._input("Step4", y) and self._confirm_search()

    def _wait_popup(self):
        learned = self.positions.learned("Step2", self.gw)
        if learned:
            self.sleep(0.3)
            self.popup = (learned, None, 0)
            return True
        best = 0.0
        for _ in range(5):
            m, score, _ = self.match("Step2")
            best = max(best, score)
            if m:
                pos = self.vision.to_screen(self.gw, m)
                self.positions.record("Step2", self.gw, pos)
                self.popup = (pos, m.scale, m.index)
                return True
            self.sleep(0.8)
        pos, m = self.rescue("Step2", self._thresh("Step2"), best)
        if pos and m:
            self.positions.record("Step2", self.gw, pos)
            self.popup = (pos, m.scale, m.index)
            return True
        self.positions.forget("Step2", self.gw)
        self.log.warning(L(f"Popup nhập tọa độ (Step2) không hiện ra (khớp cao nhất {best:.2f}).",
                           f"Coordinate popup (Step2) did not appear (best match {best:.2f})."))
        self.save_fail("Step2")
        return False

    def _inner_offset(self, field, index):
        """Độ lệch tâm ô nhập so với tâm ảnh Step2 (px ảnh mẫu): tìm ô BÊN TRONG ảnh Step2."""
        key = (field, index, self.ctx.game_lang())
        if key not in self._inner:
            pops = self.vision.images(FEATURE, "Step2")
            fields = self.vision.images(FEATURE, field)
            off = None
            if pops and fields:
                pop, ref = pops[min(index, len(pops) - 1)]
                tpl = fields[min(index, len(fields) - 1)][0]
                score, loc = matcher.match_at(matcher.gray(pop), matcher.gray(tpl))
                if loc is not None and score >= 0.9:
                    off = (loc[0] + tpl.shape[1] / 2 - pop.shape[1] / 2,
                           loc[1] + tpl.shape[0] / 2 - pop.shape[0] / 2, ref)
            self._inner[key] = off
        return self._inner[key]

    def _input(self, field, value):
        pos, scale, index = self.popup
        off = self._inner_offset(field, index)
        if off:
            if scale is None:
                scale = self.vision.base_scale(self.gw, self.gw.height, off[2])
            at = (int(pos[0] + off[0] * scale), int(pos[1] + off[1] * scale))
        else:
            at = self.find(field, thresh=0.7)
            if not at:
                self.failed_step = desc(field)
                return False
        self.log.info(f"{desc(field)} = {value}")
        self.click(at, desc(field))
        self.sleep(0.3)
        inp.type_text(self.gw, value)
        self.sleep(UI_DELAY)
        return True

    def _confirm_search(self):
        btn = self.locate("Step5")
        if not btn:
            return False
        self.click(btn, desc("Step5"))
        self.sleep(MAP_LOAD)
        return True

    # ------------------------------------------------------------------ boss còn không
    def _label_images(self, boss):
        """(tên ảnh nhãn, [(ảnh, ref_h)], [(tên, ảnh) của level khác cùng loại])."""
        if boss.level is None:
            return None, [], []
        name = catalog.label_name(boss.category, boss.level)
        own = self.vision.images(FEATURE, name)
        stem = name.rsplit("_", 1)[0]
        siblings, seen = [], {name}
        for cat in catalog.CATEGORIES:
            if catalog.label_name(cat, 1).rsplit("_", 1)[0] != stem:
                continue
            for lv in catalog.LEVELS[cat]:
                other = catalog.label_name(cat, lv)
                if other in seen:
                    continue
                seen.add(other)
                siblings += [(other, img) for img, _ref in self.vision.images(FEATURE, other)]
        return name, own, siblings

    def has_label(self, boss):
        return bool(self._label_images(boss)[1])

    def verify_boss(self, boss):
        """True = boss còn (hoặc không kiểm tra được) -> bấm vào; False = không còn."""
        if not self.store.cfg["label_check"]:
            return True
        from features.boss_hunt import labels
        name, own, siblings = self._label_images(boss)
        if not own:
            key = (boss.category, boss.level)
            if key not in self._warned:
                self._warned.add(key)
                self.log.info(L(f"Chưa có ảnh nhãn {boss.category} Lv.{boss.level} ({name}) -> không kiểm tra, bấm thẳng vào boss.",
                                f"No label image for {boss.category} Lv.{boss.level} ({name}) -> not checked, clicking the boss."))
            return True
        lo_z, hi_z = LABEL_ZOOM
        best, rival = (0.0, 0.0, 1.0), None
        for attempt in range(2):
            screen = self.shot()
            if screen is None:
                return True
            crop, _x0, _y0 = labels.center_crop(screen, LABEL_AREA[0] * self.s, LABEL_AREA[1] * self.s)
            g = matcher.gray(crop)
            for img, ref in own:
                base = self.vision.base_scale(self.gw, screen.shape[0], ref)
                ranges = []
                known = self.label_scales.get(name)
                if known:
                    ranges.append((max(base * lo_z, known - 0.03), min(base * hi_z, known + 0.03)))
                elif self.label_zoom:
                    z = base * self.label_zoom
                    ranges.append((z - 0.03, z + 0.03))
                ranges.append((base * lo_z, base * hi_z))
                if not self.label_zoom and attempt == 1:
                    ranges.append((base * LABEL_WIDE[0], base * LABEL_WIDE[1]))
                for lo, hi in ranges:
                    m = labels.match_label(g, img, lo, hi, siblings, LABEL_CONF, LEVEL_CONF, RIVAL_MARGIN)
                    if m.tpl is None:
                        continue
                    best = max(best, (m.score, m.badge, m.scale))
                    rival = m.rival or rival
                    if m.ok:
                        self.label_scales[name] = m.scale
                        self.label_zoom = m.scale / base
                        self.log.info(L(f"Thấy nhãn {name} (khớp {m.score:.2f}, vòng số {m.badge:.2f}) -> boss còn.",
                                        f"Label {name} found (match {m.score:.2f}, badge {m.badge:.2f}) -> boss is there."))
                        return True
            if attempt == 0:
                self.sleep(0.8)
        if not self.label_zoom:
            self.save_fail("label")
        if rival:
            self.log.warning(L(f"Nhãn giống {name} nhưng vòng số giống {rival[0]} hơn ({rival[1]:.2f} > {best[1]:.2f}) -> khác level, bỏ qua.",
                               f"Label looks like {name} but the badge matches {rival[0]} better ({rival[1]:.2f} > {best[1]:.2f}) -> other level, skip."))
        else:
            self.log.warning(L(f"Không thấy nhãn {name} (khớp cao nhất {best[0]:.2f}, vòng số {best[1]:.2f}) -> boss không còn.",
                               f"Label {name} not found (best {best[0]:.2f}, badge {best[1]:.2f}) -> boss is gone."))
        return False

    # ------------------------------------------------------------------ đánh
    def _boss_pos(self):
        g = self.gw
        return (g.left + g.width // 2 + int(BOSS_OFFSET[0] * self.s), g.top + g.height // 2 + int(BOSS_OFFSET[1] * self.s))

    def attack_menu(self):
        """Bấm vào boss tới khi menu có nút Tấn công (Step7) rồi bấm. False = không có -> boss mất."""
        pos = self._boss_pos()
        for i in range(4):
            self.click(pos, L(f"con boss ({i + 1}/4)", f"the boss ({i + 1}/4)"))
            self.sleep(1)
            btn = self.find("Step7", attempts=2, quiet=True)
            if btn:
                self.click(btn, desc("Step7"))
                self.sleep(UI_DELAY)
                return True
        self.log.warning(L("Bấm vào boss 4 lần không thấy nút Tấn công -> boss không còn.",
                           "Clicked the boss 4 times, no Attack button -> boss is gone."))
        return False

    def army_state(self, n):
        """Sau khi bấm MarchN: ready (thấy tướng) / waiting (ô trống '+') / unknown / no_images."""
        ready = matcher.read_image(self.acc.army_image(n, "Ready"))
        waiting = matcher.read_image(self.acc.army_image(n, "Waiting"))
        if ready is None or waiting is None:
            return "no_images"
        self.sleep(1.0)
        r = w = 0.0
        for attempt in range(2):
            screen = self.shot()
            if screen is None:
                return "unknown"
            res = []
            for img, kind in ((ready, "Ready"), (waiting, "Waiting")):
                known = self.army_scales.get((n, kind))
                ref = self.store.army_ref(self.acc, n, kind)
                sc = known or self.vision.base_scale(self.gw, screen.shape[0], ref[1] if ref else None)
                m = matcher.find(screen, [img], ARMY_STATE_CONF, [sc], True, sc * 0.85, sc * 1.15)
                if not known and (not m or m.score < ARMY_STATE_CONF):
                    # ảnh chụp ở màn hình / kích thước khác (hoặc không rõ lúc chụp) -> dò mọi tỉ lệ
                    wide = matcher.find(screen, [img], ARMY_STATE_CONF, (), True)
                    if wide and (not m or wide.score > m.score):
                        m = wide
                if m and m.score >= ARMY_STATE_CONF:
                    self.army_scales[(n, kind)] = m.scale
                res.append(m.score if m else 0.0)
            r, w = res
            if r >= ARMY_STATE_CONF:
                return "ready"
            if w < ARMY_STATE_CONF:
                break
            if attempt == 0:
                self.sleep(0.8)
        if w >= ARMY_STATE_CONF:
            self.log.info(L(f"Đạo {n} chưa về: ô tướng trống (Waiting {w:.2f}, Ready {r:.2f}).",
                            f"Army {n} not back: empty general slot (Waiting {w:.2f}, Ready {r:.2f})."))
            return "waiting"
        self.log.warning(L(f"Không nhận ra ô tướng đạo {n} (Ready {r:.2f}, Waiting {w:.2f}).",
                           f"Army {n} general slot not recognised (Ready {r:.2f}, Waiting {w:.2f})."))
        self.save_fail(f"army{n}", screen)
        return "unknown"

    def read_march_time(self):
        """Thời gian hành quân 1 chiều (giây) đọc cạnh icon đồng hồ trên nút Hành quân."""
        try:
            m, _b, screen = self.match("hq4")
            if not m:
                return None
            x = m.x + m.w // 2 + int(5 * m.scale)
            y = m.y + m.h // 2 - int(15 * m.scale)
            crop = screen[max(0, y):y + int(30 * m.scale), max(0, x):x + int(100 * m.scale)]
            if crop.size == 0:
                return None
            big = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
            texts = [t for t, _p, _c in ocr.read(big)]
            if not texts:
                return None
            text = max(texts, key=lambda t: (t.count(":"), len(t)))
            sec = extract_seconds(text)
            if sec:
                self.log.info(L(f"Hành quân 1 chiều: {sec}s", f"One-way march: {sec}s") + f" ('{text}')")
            return sec
        except Stopped:
            raise
        except Exception as e:
            self.log.warning(L("Lỗi đọc thời gian hành quân: ", "Could not read the march time: ") + str(e))
            return None

    def hunt(self, boss, army):
        """Đánh 1 boss: SENT / GONE (gone_reason) / BUSY / FAILED (failed_step)."""
        self.failed_step = self.gone_reason = None
        self.march_time = None
        if not self.go_to(boss.x, boss.y):
            self.failed_step = self.failed_step or L("bay tới tọa độ (Step1-5)", "going to the coordinates (Step1-5)")
            return FAILED
        if not self.verify_boss(boss):
            self.gone_reason = "label"
            return GONE
        if not self.attack_menu():
            self.gone_reason = "no_attack"
            return GONE
        for name in ("Step8", f"March{army}"):
            pos = self.find(name)
            if not pos:
                self.failed_step = desc(name)
                return FAILED
            self.click(pos, desc(name))
            self.sleep(UI_DELAY)
        state = self.army_state(army)
        if state == "waiting":
            return BUSY
        if state == "no_images" and ("army", army) not in self._warned:
            self._warned.add(("army", army))
            self.log.info(L(f"Chưa chụp ô tướng Ready/Waiting của đạo {army} -> không kiểm tra đạo đã về.",
                            f"No Ready/Waiting images for army {army} -> not checking whether it is back."))
        btn = self.locate("Step11")
        if not btn:
            self.failed_step = desc("Step11")
            return FAILED
        self.march_time = self.read_march_time()
        self.click(btn, desc("Step11"))
        self.sleep(UI_DELAY)
        self.log.info(L("Đã xuất quân.", "March sent."))
        ok = self.find("Step12", attempts=3, quiet=True)
        if ok:
            self.click(ok, desc("Step12"))
            self.sleep(UI_DELAY)
        return SENT

    def after_march(self):
        """Step13: về bản đồ chính trước khi sang boss mới."""
        self.sleep(AFTER_CONFIRM)
        btn = self.locate("Step13", attempts=3)
        if btn:
            self.click(btn, desc("Step13"))
            self.sleep(UI_DELAY)
        return bool(btn)

    def mark_sent(self, army):
        t = self.march_time
        busy = (2 * t + BATTLE_SECONDS + MARCH_BUFFER) if t else DEFAULT_ROUNDTRIP
        self.army_busy_until[army] = time.time() + busy
        self.log.info(L(f"Đạo {army} bận khoảng {busy:.0f}s.", f"Army {army} busy for about {busy:.0f}s."))

    # ------------------------------------------------------------------ về bản đồ / zoom
    def on_world_map(self):
        m, _b, _s = self.match("Step1")
        return m is not None

    def back_to_map(self):
        """Đóng các màn hình đang mở tới khi thấy thanh tọa độ: Back -> Esc -> Esc -> M -> Step13."""
        tries = (["back"] if self.vision.images(FEATURE, "Back") else []) + ["esc", "esc", "m", "step13"]
        for how in [None] + tries:
            if how == "back":
                pos = self.find("Back", attempts=1, quiet=True)
                if pos:
                    self.click(pos, desc("Back"))
            elif how == "esc":
                self.press("esc", L("đóng màn hình đang mở", "close the open screen"))
            elif how == "m":
                self.press("m", L("ra bản đồ (nếu đang trong thành)", "go to the map (if inside the city)"))
                self.sleep(CITY_TOGGLE_DELAY)
            elif how == "step13":
                btn = self.find("Step13", attempts=1, quiet=True)
                if btn:
                    self.click(btn, desc("Step13"))
            if how:
                self.sleep(UI_DELAY)
            if self.on_world_map():
                if how:
                    self.log.info(L("Đã về bản đồ thế giới.", "Back on the world map."))
                return True
        self.log.warning(L("Không về được bản đồ thế giới (không thấy Step1).", "Could not get back to the world map (no Step1)."))
        return False

    def reset_zoom(self):
        """Đưa zoom bản đồ về mặc định: M vào thành, M ra bản đồ."""
        if not self.back_to_map():
            return False
        self.log.info(L("Đưa zoom bản đồ về mặc định (M vào thành, M ra).", "Resetting the map zoom (M into the city, M out)."))
        self.press("m", L("vào thành", "into the city"))
        self.sleep(CITY_TOGGLE_DELAY)
        if self.on_world_map():
            self.log.warning(L("Nhấn M vẫn ở bản đồ -> chưa đưa được zoom về mặc định.",
                               "Still on the map after M -> zoom not reset."))
            return False
        for _ in range(3):
            self.press("m", L("ra bản đồ", "back to the map"))
            self.sleep(CITY_TOGGLE_DELAY)
            if self.on_world_map():
                self.label_scales.clear()
                self.label_zoom = None
                return True
            self.press("esc", L("đóng popup trong thành", "close a popup in the city"))
            self.sleep(UI_DELAY)
        self.log.warning(L("Không ra được bản đồ thế giới sau khi vào thành.", "Could not leave the city to the world map."))
        return False

    def read_march_status(self):
        """
        Bảng Hành quân góc trên-trái: bộ đếm "Hành quân x/y" (OCR) và icon ▶▶ / « (nếu có ảnh).
        Bảng báo 0 đạo đang đi -> mọi đạo đã về. Trả về (đang đi, tối đa) hoặc None.
        """
        screen = self.shot()
        if screen is None:
            return None
        s = self.s
        panel = screen[:int(MARCH_PANEL[1] * s), :int(MARCH_PANEL[0] * s)]
        count = None
        x0, y0, x1, y1 = (int(v * s) for v in MARCH_HEADER)
        rows = []
        for part in (screen[y0:y1, x0:x1], panel):       # tiêu đề (~0.5 s) trước, cả bảng (~4 s) sau
            try:
                rows = ocr.read(part)
            except Exception:
                rows = []
            if any(COUNT_RE.search(t) for t, _p, _c in rows):
                break
        for text, (_x, y), _c in rows:
            n = ocr.norm(text)
            if "quan" in n or "march" in n:
                m = COUNT_RE.search(text)
                if not m:
                    m = next((COUNT_RE.fullmatch(t.strip()) for t, (_x2, y2), _c2 in rows
                              if abs(y2 - y) < 20 * s and COUNT_RE.fullmatch(t.strip())), None)
                if m:
                    count = (int(m.group(1)), int(m.group(2)))
                    break
        icons = None
        for name in ("march_return", "march_recall"):
            imgs = [i for i, _r in self.vision.images(FEATURE, name)]
            if imgs:
                sc = self.vision.base_scale(self.gw, screen.shape[0])
                icons = (icons or 0) + len(matcher.find_all(panel, imgs, 0.85, sc))
        if count:
            used, total = max(count[0], icons or 0), count[1]
        elif icons is not None:
            used, total = icons, 6
        else:
            return None
        if used == 0 and any(t > time.time() for t in self.army_busy_until.values()):
            self.log.info(L("Bảng Hành quân trống -> mọi đạo đã về.", "March panel empty -> all armies are back."))
            self.army_busy_until = {n: 0.0 for n in self.army_busy_until}
        return used, total
