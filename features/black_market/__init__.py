"""
Chợ Đen: làm mới và mua các món người dùng chọn.

Định vị 6 ô hàng (3 cột x 2 hàng) theo nút "Làm mới" của Chợ Đen (người dùng chụp 1 lần): vị trí
ô hàng so với nút đo trên cửa sổ 2560x1369 (tool cũ), nhân tỉ lệ giao diện của cửa sổ hiện tại.
Mỗi vòng:
  1. Với từng ô: so ảnh icon món hàng (items/icons/*) với vùng icon, ảnh ô giá (items/prices/*) với
     vùng giá -> khớp 1 ảnh đang bật = mua ô đó.
  2. Mua: bấm vào ô giá -> chờ popup -> bấm nút xác nhận (BuyConfirm). Không có popup = hết hàng.
  3. Không còn ô nào để mua -> bấm Làm mới (tối đa N lần mỗi lượt chạy).
Mặc định CHỈ THỬ (không mua thật) cho tới khi người dùng tắt.
"""

import csv
import datetime as dt
import logging
import os
import time

from core import capture, input as inp, jobs, matcher, notify, paths, rescue, windows
from core import settings as settings_mod
from core.i18n import L
from features.common import Stopped, WindowGone

log = logging.getLogger("black_market")
FEATURE = "black_market"
JOB_NAME = "black_market"
HISTORY = os.path.join(paths.DATA_DIR, "black_market", "history.csv")
DEFAULTS = {"dry_run": True, "max_refresh": 20, "max_buys": 10, "refresh_wait": 1.5, "thresh": 0.85,
            "user": "", "items": {}}

GEOM_H = 1369                       # chiều cao cửa sổ lúc đo vị trí ô hàng
SLOTS = {                           # (x, y, w, h) so với TÂM nút Làm mới, ở cửa sổ cao 1369
    i: {"icon": (ix - 343, iy - 1029, 300, 300), "price": (px - 343, py - 1029, 160, 55)}
    for i, ((ix, iy), (px, py)) in enumerate([((55, 422), (62, 617)), ((262, 426), (268, 617)),
                                              ((467, 428), (474, 617)), ((55, 698), (62, 888)),
                                              ((265, 699), (267, 888)), ((468, 699), (474, 888))])
}
MARGIN = 15
REFRESH_T, CONFIRM_T = 0.80, 0.80

current = None


def cfg(ctx):
    return settings_mod.feature(ctx.settings, FEATURE, DEFAULTS)


def item_names(lib):
    """Ảnh món / giá đang có: ['items/icons/stamina-3000', 'items/prices/gold-1763000', ...]."""
    return [n for n in lib.names(FEATURE) if n.startswith(("items/icons/", "items/prices/"))]


def enabled(c, name):
    return c["items"].get(name, True)


def running():
    return bool(jobs.running(JOB_NAME))


def start(ctx):
    global current
    if running():
        return None
    current = MarketBot(ctx)
    return jobs.start(JOB_NAME, current.run)


def stop():
    for j in jobs.running(JOB_NAME):
        j.stop()


def record(item, slot, dry):
    os.makedirs(os.path.dirname(HISTORY), exist_ok=True)
    new = not os.path.exists(HISTORY)
    with open(HISTORY, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "item", "slot", "dry_run"])
        w.writerow([dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), item, slot, int(dry)])


class Halt(Exception):
    pass


class MarketBot:
    def __init__(self, ctx):
        self.ctx = ctx
        self.vision = ctx.vision
        self.cfg = cfg(ctx)
        self.job = None
        self.gw = None
        self.refreshes = self.buys = 0
        self.run_items = []
        self.status = ""

    def sleep(self, s):
        if self.job.wait(s):
            raise Stopped()

    def window(self):
        user = self.cfg["user"]
        gw = windows.find_window_of_user(user) if user else None
        if gw is None:
            wins = [w for w in windows.find_windows() if not w.minimized]
            gw = max(wins, key=lambda w: w.width * w.height) if wins else None
        if gw is None:
            raise Halt(L("Không thấy cửa sổ game.", "No game window found."))
        self.gw = gw

    def shot(self):
        if self.job.stopped:
            raise Stopped()
        gw = windows.refresh(self.gw)
        if gw is None:
            raise WindowGone()
        self.gw = gw
        img = capture.capture(gw)
        if img is None:
            raise Halt(L("Không chụp được cửa sổ game.", "Could not capture the game window."))
        return img

    def click(self, pos, what):
        if self.job.stopped:
            raise Stopped()
        log.info(f"  click -> {what}")
        inp.click(self.gw, self.gw.left + int(pos[0]), self.gw.top + int(pos[1]))

    def find(self, screen, name, thresh):
        m = self.vision.find(self.gw, screen, FEATURE, name, thresh)
        if m and m.score >= thresh:
            return m
        # không khớp ở tỉ lệ đã học -> dò lại tỉ lệ / chữ + màu nút (tối đa 1 lần / 2 phút)
        pos, mm = rescue.find(self.vision, self.gw, screen, FEATURE, name, thresh, log)
        if pos is None:
            return None
        return mm or matcher.Match(thresh, int(pos[0]) - 1, int(pos[1]) - 1, 2, 2, 1.0, 0)

    def open_market(self):
        """(Không bắt buộc) chưa thấy Chợ Đen: bấm icon Chợ rồi nút Chợ Đen nếu có ảnh."""
        for name in ("Market", "BlackMarket"):
            if not self.vision.images(FEATURE, name):
                return False
            m = self.find(self.shot(), name, 0.75)
            if not m:
                return False
            self.click(m.center, name)
            self.sleep(2.5)
        return True

    # ------------------------------------------------------------------ ô hàng
    def slot_boxes(self, refresh_m, screen):
        s = self.vision.base_scale(self.gw, screen.shape[0], GEOM_H)
        cx, cy = refresh_m.center
        out = {}
        for i, regions in SLOTS.items():
            out[i] = {k: (int(cx + x * s), int(cy + y * s), int(w * s), int(h * s)) for k, (x, y, w, h) in regions.items()}
        return out, s

    def scan(self, screen, boxes):
        """{ô: (tên món, độ khớp)} các ô có món đang bật."""
        H, W = screen.shape[:2]
        found = {}
        for name in item_names(self.ctx.lib):
            if not enabled(self.cfg, name):
                continue
            kind = "icon" if name.startswith("items/icons/") else "price"
            for img, ref in self.vision.images(FEATURE, name):
                sc = self.vision.base_scale(self.gw, H, ref)
                for i, b in boxes.items():
                    x, y, w, h = b[kind]
                    m_ = int(MARGIN * sc)
                    crop = screen[max(0, y - m_):min(H, y + h + m_), max(0, x - m_):min(W, x + w + m_)]
                    m = matcher.find(crop, [img], self.cfg["thresh"], [sc], True, sc * 0.92, sc * 1.08)
                    if m and m.score >= self.cfg["thresh"] and (i not in found or m.score > found[i][1]):
                        found[i] = (name.split("/")[-1], m.score)
        return found

    def buy(self, slot, item, boxes, s):
        x, y, w, h = boxes[slot]["price"]
        if self.cfg["dry_run"]:
            log.info(L(f"[CHỈ THỬ] Sẽ mua ô {slot + 1}: {item}", f"[DRY RUN] Would buy slot {slot + 1}: {item}"))
            record(item, slot + 1, True)
            return True
        self.click((x + int(20 * s), y + h // 2), L(f"giá ô {slot + 1} ({item})", f"price of slot {slot + 1} ({item})"))
        self.sleep(0.5)
        end = time.time() + 3
        while time.time() < end:
            m = self.find(self.shot(), "BuyConfirm", CONFIRM_T)
            if m:
                self.sleep(0.5)
                self.click(m.center, L("xác nhận mua", "confirm purchase"))
                self.sleep(1.5)
                self.buys += 1
                record(item, slot + 1, False)
                self.run_items.append(item)
                msg = L(f"✅ Đã mua ô {slot + 1}: {item} (tổng {self.buys})", f"✅ Bought slot {slot + 1}: {item} (total {self.buys})")
                log.info(msg)
                notify.send(self.ctx.settings, "🛒 " + msg)
                return True
            self.sleep(0.3)
        log.warning(L(f"Ô {slot + 1}: không có popup mua (hết hàng / đã mua?).", f"Slot {slot + 1}: no buy popup (sold out / bought?)."))
        return False

    # ------------------------------------------------------------------ chạy
    def run(self, job):
        self.job = job
        c = self.cfg
        mode = L("CHỈ THỬ, không mua thật", "DRY RUN, no real purchase") if c["dry_run"] else L("MUA THẬT", "REAL PURCHASES")
        log.info(L(f"CHỢ ĐEN - {mode}", f"BLACK MARKET - {mode}"))
        reason = L("đã dừng", "stopped")
        try:
            if not [n for n in item_names(self.ctx.lib) if enabled(c, n)]:
                raise Halt(L("Chưa chọn món nào để mua.", "No item selected to buy."))
            self.window()
            attempted = set()          # ô đã thử mua từ lần làm mới gần nhất
            opened = False
            while not job.stopped:
                screen = self.shot()
                ref = self.find(screen, "Refresh", REFRESH_T)
                if not ref:
                    if not opened and self.open_market():
                        opened = True
                        continue
                    raise Halt(L("Không thấy nút Làm mới của Chợ Đen - mở Chợ Đen trước (và chụp ảnh nút Làm mới ở trang này).",
                                 "Black Market Refresh button not found - open the Black Market first (and capture the Refresh button on this page)."))
                boxes, s = self.slot_boxes(ref, screen)
                todo = {i: v for i, v in self.scan(screen, boxes).items() if i not in attempted}
                if todo:
                    for i, (item, score) in sorted(todo.items()):
                        if c["max_buys"] and self.buys >= c["max_buys"]:
                            raise Halt(L(f"Đã mua đủ {self.buys} lần (giới hạn).", f"Bought {self.buys} times (limit)."))
                        log.info(L(f"Ô {i + 1}: {item} (khớp {score:.2f})", f"Slot {i + 1}: {item} (match {score:.2f})"))
                        attempted.add(i)
                        self.buy(i, item, boxes, s)
                    continue
                if self.refreshes >= c["max_refresh"]:
                    raise Halt(L(f"Đã làm mới {self.refreshes} lần (giới hạn).", f"Refreshed {self.refreshes} times (limit)."))
                self.status = L(f"làm mới lần {self.refreshes + 1}", f"refresh #{self.refreshes + 1}")
                self.click(ref.center, L("Làm mới", "Refresh"))
                self.refreshes += 1
                attempted.clear()
                self.sleep(float(c["refresh_wait"]))
        except Halt as h:
            reason = str(h)
        except (Stopped, WindowGone):
            pass
        except Exception as e:
            log.exception("black_market")
            reason = f"{type(e).__name__}: {e}"
        summary = L(f"làm mới {self.refreshes} lần, mua {self.buys} lần", f"{self.refreshes} refreshes, {self.buys} purchases")
        self.status = reason
        log.info(L("ĐÃ DỪNG CHỢ ĐEN: ", "BLACK MARKET STOPPED: ") + f"{reason} ({summary})")
        notify.send(self.ctx.settings, f"🛒 {reason} ({summary})", sound="stop")
