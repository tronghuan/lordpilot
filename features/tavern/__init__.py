"""
Quay tướng ở Quán rượu (Tuyển mộ Tướng) tới khi tuyển đủ các tướng cần.

Mỗi vòng:
  1. Chụp bảng Tuyển mộ, tìm icon tướng Historic, đọc tên bên cạnh (OCR).
     * tướng cần tuyển (chưa đủ số) -> tự mua: Hủy -> bấm ảnh tướng -> "Buy General Token"
       (tắt tự mua -> dừng, báo để tuyển tay). Mua xong game về bảng nhưng tướng vẫn hiện ("Recruited")
       -> lần sau coi như tướng khác. Trang tướng không có nút Buy (đã tuyển) -> bấm X (Back) về bảng.
     * tướng khác -> có "Xác nhận" thì bấm; chưa có thì bấm Làm mới 1 lần cho popup hiện rồi bấm
     Không có Historic mà có "Xác nhận" (tướng Epic) -> bấm Xác nhận.
  2. Không có gì -> bấm Làm mới `burst` lần liên tiếp. Bảng có tướng Historic/Epic thì game hiện
     cảnh báo và chặn Làm mới, nên các lần bấm thừa không tốn gem (đã thử trong game 2026-12-09).
Mọi khoảng cách đo ở ảnh mẫu (cửa sổ 2560x1369) rồi nhân tỉ lệ khớp của nút Làm mới.
"""

import datetime as dt
import difflib
import logging
import os
import re
import time
import unicodedata

import cv2

from core import capture, input as inp, jobs, matcher, notify, ocr, paths, rescue, windows
from core import settings as settings_mod
from core.i18n import L
from core.settings import read_json, write_json
from features.common import Stopped, WindowGone

log = logging.getLogger("tavern")
FEATURE = "tavern"
JOB_NAME = "tavern"
STATE_FILE = os.path.join(paths.DATA_DIR, "tavern", "state.json")
DEFAULTS = {
    "targets": [{"name": "Queen Boudica", "need": 6}],
    "user": "",                 # user Windows của cửa sổ game ("" = cửa sổ lớn nhất)
    "auto_buy": True,
    "burst": 10,
    "click_gap": 0.5,
    "after_burst": 0.5,
    "after_confirm": 0.8,
    "confirm_wait": 2.0,
    "gem_per_refresh": 50,
    "gem_limit": 0,
    "name_width": 330,
    "thresholds": {"refresh": 0.80, "his_icon": 0.70, "confirm": 0.80, "recruit": 0.80, "name": 0.80},
    "report_minutes": 30,
}
STATE_DEFAULTS = {"recruited": {}, "portrait_offset": [300, -772], "history": [], "totals": {"refreshes": 0, "skipped": 0}}
HISTORY_LIMIT = 500
OCR_HEIGHT = 96

current = None


def cfg(ctx):
    return settings_mod.feature(ctx.settings, FEATURE, DEFAULTS)


def load_state():
    s = read_json(STATE_FILE, {}) or {}
    for k, v in STATE_DEFAULTS.items():
        s.setdefault(k, v if not isinstance(v, (dict, list)) else type(v)(v))
    return s


def save_state(state):
    state["history"] = state["history"][-HISTORY_LIMIT:]
    write_json(STATE_FILE, state)


def running():
    return bool(jobs.running(JOB_NAME))


def start(ctx):
    global current
    if running():
        return None
    current = TavernBot(ctx)
    return jobs.start(JOB_NAME, current.run)


def stop():
    for j in jobs.running(JOB_NAME):
        j.stop()


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s)


def name_matches(text, names, similarity):
    t = norm(text)
    if not t:
        return None
    for name in names:
        n = norm(name)
        if n and (n in t or difflib.SequenceMatcher(None, t, n).ratio() >= similarity):
            return name
    return None


class Halt(Exception):
    """Bot dừng có lý do (hiện cho người dùng + báo Telegram)."""

    def __init__(self, text, kind="error", shot=""):
        super().__init__(text)
        self.text, self.kind, self.shot = text, kind, shot


class TavernBot:
    def __init__(self, ctx):
        self.ctx = ctx
        self.vision = ctx.vision
        self.cfg = cfg(ctx)
        self.state = load_state()
        self.job = None
        self.gw = None
        self.f5 = None                # Match của nút Làm mới (tọa độ client)
        self.refreshes = self.skipped = 0
        self.t0 = time.time()
        self.status = ""
        self.last_report = time.time()
        self.bought = None            # tướng trên bảng hiện tại đã tuyển rồi (bỏ qua tới lần làm mới sau)
        self.run_recruited = []       # tướng tuyển được trong lượt chạy này (thống kê)
        self.end_kind = None

    # ------------------------------------------------------------------ tiện ích
    def th(self, key):
        return float(self.cfg["thresholds"][key])

    @property
    def scale(self):
        return self.f5.scale if self.f5 else 1.0

    def px(self, v):
        return int(round(v * self.scale))

    def gems(self):
        return self.refreshes * int(self.cfg["gem_per_refresh"])

    def targets(self):
        return {str(t["name"]).strip(): int(t.get("need", 1)) for t in self.cfg["targets"] if str(t.get("name", "")).strip()}

    def remaining(self):
        got = self.state["recruited"]
        return {n: need - got.get(n, 0) for n, need in self.targets().items() if got.get(n, 0) < need}

    def stats(self):
        el = time.time() - self.t0
        return {"refreshes": self.refreshes, "gems": self.gems(), "skipped": self.skipped,
                "elapsed": el, "per": el / self.refreshes if self.refreshes else 0.0}

    def sleep(self, seconds):
        if self.job.wait(seconds):
            raise Stopped()

    def add_history(self, name, action, shot=""):
        self.state["history"].append({"t": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "name": name,
                                      "action": action, "shot": shot})
        save_state(self.state)

    def save_shot(self, img, name):
        try:
            return capture.save_shot(img, f"tavern_{name}")
        except Exception:
            return ""

    # ------------------------------------------------------------------ cửa sổ / ảnh
    def window(self):
        user = self.cfg["user"]
        gw = windows.find_window_of_user(user) if user else None
        if gw is None:
            wins = [w for w in windows.find_windows() if not w.minimized]
            gw = max(wins, key=lambda w: w.width * w.height) if wins else None
        if gw is None:
            raise Halt(L("Không thấy cửa sổ game.", "No game window found."))
        if self.gw is not None and (gw.hwnd != self.gw.hwnd or gw.size != self.gw.size):
            self.f5 = None
        self.gw = gw
        windows.activate(gw)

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

    def imgs(self, name):
        return [i for i, _r in self.vision.images(FEATURE, name)]

    def find_in(self, img, x0, y0, name, thresh):
        """Tâm (tọa độ client) của ảnh mẫu trong vùng ảnh `img` bắt đầu ở (x0, y0), None nếu không thấy."""
        m = matcher.find(img, self.imgs(name), thresh, [self.scale], False)
        if m is None or m.score < thresh:
            return None
        return x0 + m.center[0], y0 + m.center[1]

    def crop(self, screen, box):
        H, W = screen.shape[:2]
        x0, y0, x1, y1 = max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3])
        return screen[y0:y1, x0:x1], x0, y0

    def boxes(self):
        fx, fy, fw, fh, p = self.f5.x, self.f5.y, self.f5.w, self.f5.h, self.px
        return {"dialog": (fx - p(400), 0, fx + p(1000), fy + fh + p(80)),
                "names": (fx - p(100), fy - p(450), fx + p(700), fy - p(150)),
                "f5": (fx - p(10), fy - p(10), fx + fw + p(10), fy + fh + p(10))}

    def click_client(self, pos, what, move=0.05):
        if self.job.stopped:
            raise Stopped()
        log.debug(f"click {what} {pos}")
        inp.click(self.gw, self.gw.left + int(pos[0]), self.gw.top + int(pos[1]), move_time=move)

    def f5_center(self):
        return self.f5.center

    def locate_f5(self, timeout=0.0):
        end = time.time() + timeout
        while True:
            screen = self.shot()
            m = self.vision.find(self.gw, screen, FEATURE, "F5", self.th("refresh"))
            if not m or m.score < self.th("refresh"):
                # màn hình / DPI khác -> dò lại tỉ lệ (nút Làm mới là mốc: các vùng khác tính theo nó)
                _pos, mm = rescue.find(self.vision, self.gw, screen, FEATURE, "F5", self.th("refresh"), log, text=False)
                m = mm or m
            if m and m.score >= self.th("refresh"):
                self.f5 = m
                log.info(L(f"Thấy nút Làm mới (khớp {m.score:.2f}, tỉ lệ {m.scale:.2f}).",
                           f"Refresh button found (match {m.score:.2f}, scale {m.scale:.2f})."))
                return
            if time.time() >= end:
                raise Halt(L(f"Không thấy nút Làm mới (khớp {m.score if m else 0:.2f}) - mở bảng Tuyển mộ Tướng trong Quán rượu.",
                             f"Refresh button not found (match {m.score if m else 0:.2f}) - open the Recruit General panel in the Tavern."),
                           shot=self.save_shot(screen, "no_refresh"))
            self.sleep(0.5)
            self.window()

    # ------------------------------------------------------------------ đọc tướng
    def ocr_name(self, crop):
        if crop.size == 0:
            return ""
        f = OCR_HEIGHT / max(1, crop.shape[0])
        big = cv2.resize(crop, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC if f > 1 else cv2.INTER_AREA)
        rows = sorted(ocr.read(big), key=lambda r: r[1][0])
        return " ".join(t for t, _p, _c in rows).strip()

    def historic_names(self, screen):
        area, ax, ay = self.crop(screen, self.boxes()["names"])
        plate = self.imgs("HisGen")
        box_h = int(plate[0].shape[0] * self.scale) if plate else self.px(48)
        width = self.px(int(self.cfg["name_width"]))
        out = []
        for m in matcher.find_all(area, self.imgs("His"), self.th("his_icon"), self.scale):
            cy = m.y + m.h // 2
            y0, y1 = max(0, cy - box_h // 2), min(area.shape[0], cy + box_h // 2)
            text = self.ocr_name(area[y0:y1, m.x + m.w:min(area.shape[1], m.x + m.w + width)])
            log.info(L(f"Tướng Historic (icon {m.score:.2f}): {text!r}", f"Historic general (icon {m.score:.2f}): {text!r}"))
            out.append(text)
        return out

    def find_dialog(self, name, thresh, full=False):
        screen = self.shot()
        img, x0, y0 = (screen, 0, 0) if full else self.crop(screen, self.boxes()["dialog"])
        return self.find_in(img, x0, y0, name, thresh), screen

    def wait_for(self, name, timeout, full=False):
        end = time.time() + timeout
        while True:
            pos, screen = self.find_dialog(name, self.th("recruit"), full)
            if pos:
                return pos
            if time.time() > end:
                log.warning(L(f"Không thấy {name}.", f"{name} not found.") + " " + self.save_shot(screen, f"no_{name}"))
                return None
            self.sleep(0.2)

    # ------------------------------------------------------------------ tuyển
    def portrait_pos(self, screen):
        img, x0, y0 = self.crop(screen, self.boxes()["dialog"])
        pos = self.find_in(img, x0, y0, "Queen", self.th("recruit"))
        if pos:
            off = [round((pos[0] - self.f5.x) / self.scale), round((pos[1] - self.f5.y) / self.scale)]
            if off != self.state["portrait_offset"]:
                self.state["portrait_offset"] = off
                save_state(self.state)
            return pos
        ox, oy = self.state["portrait_offset"]
        return self.f5.x + self.px(ox), self.f5.y + self.px(oy)

    def recruit(self, name, found_shot):
        need = self.targets()[name]
        if not self.cfg["auto_buy"]:
            self.add_history(name, "found", found_shot)
            notify.send(self.ctx.settings, L(f"🎯 Gặp {name} - vào tuyển tay!", f"🎯 {name} found - recruit it manually!"),
                        found_shot, "good")
            raise Halt(L(f"Gặp {name} (tắt tự mua) -> dừng để bạn tuyển tay.", f"{name} found (auto-buy off) -> stopped for manual recruit."),
                       "found", found_shot)
        self.status = L(f"đang tuyển {name}", f"recruiting {name}")
        cancel, screen = self.find_dialog("Cancel", self.th("recruit"))
        if cancel:
            self.click_client(cancel, "Cancel")
            self.sleep(0.8)
            screen = self.shot()
        self.click_client(self.portrait_pos(screen), "portrait")
        self.sleep(1.0)
        pos = self.wait_for("BuyGenToken", 5, full=True)
        if pos is None:
            if self.back_to_panel():
                log.info(L(f"{name} trên bảng này đã tuyển rồi (không còn nút Buy) -> bỏ qua.",
                           f"{name} on this panel is already recruited (no Buy button) -> skipped."))
                self.bought = name
                self.add_history(name, "already")
                return
            self.add_history(name, "found", found_shot)
            raise Halt(L("Không thấy nút Buy General Token.", "No Buy General Token button."), "found", found_shot)
        self.click_client(pos, "Buy General Token")
        self.sleep(1.5)
        full = self.shot()
        shot = self.save_shot(full, "bought")
        if self.find_in(full, 0, 0, "BuyGenToken", self.th("recruit")):
            self.add_history(name, "found", shot)
            raise Halt(L("Bấm mua rồi mà nút Buy vẫn còn (thiếu vàng?).", "Clicked Buy but the button is still there (not enough gold?)."),
                       shot=shot)
        got = self.state["recruited"]
        got[name] = got.get(name, 0) + 1
        self.run_recruited.append(name)
        save_state(self.state)
        self.add_history(name, "recruit", shot)
        msg = L(f"✅ Đã tuyển {name} ({got[name]}/{need})", f"✅ Recruited {name} ({got[name]}/{need})")
        log.info(msg)
        notify.send(self.ctx.settings, msg + "\n" + self.summary(), shot, "good")
        if not self.remaining():
            raise Halt(L("Đã tuyển đủ mọi tướng cần.", "All target generals recruited."), "done", shot)
        self.bought = name
        self.f5 = None
        self.window()
        if not self.back_to_panel():
            self.locate_f5(timeout=5)

    def back_to_panel(self):
        """Đang ở trang chi tiết tướng (có nút X) -> bấm X về bảng Tuyển mộ. True nếu đã bấm."""
        screen = self.shot()
        m = self.vision.find(self.gw, screen, FEATURE, "Back", self.th("recruit"))
        if not m or m.score < self.th("recruit"):
            return False
        log.info(L(f"Bấm X (Back) về bảng Tuyển mộ (khớp {m.score:.2f}).", f"Clicking X (Back) to the recruit panel (match {m.score:.2f})."))
        self.click_client(m.center, "Back")
        self.sleep(1.0)
        self.f5 = None
        self.locate_f5(timeout=5)
        return True

    # ------------------------------------------------------------------ 1 vòng
    def step(self):
        self.window()
        if self.f5 is None:
            self.locate_f5(timeout=2)
        self.status = L("đang xem bảng tuyển mộ", "checking the recruit panel")
        screen = self.shot()
        names = self.historic_names(screen)
        if any(not t for t in names):
            raise Halt(L("Đọc tên tướng Historic bị trống (OCR).", "Historic general name read empty (OCR)."),
                       shot=self.save_shot(screen, "ocr_empty"))
        sim = self.th("name")
        for text in names:
            hit = name_matches(text, self.remaining(), sim)
            if hit and hit == self.bought:
                log.info(L(f"{hit} trên bảng đã tuyển rồi -> làm mới.", f"{hit} on the panel is already recruited -> refresh."))
            elif hit:
                shot = self.save_shot(screen, "found")
                log.info(L(f"🎯 Gặp tướng cần tuyển: {hit} ({text!r})", f"🎯 Target general: {hit} ({text!r})"))
                self.recruit(hit, shot)
                return
        dialog, dx, dy = self.crop(screen, self.boxes()["dialog"])
        cpos = self.find_in(dialog, dx, dy, "Confirm", self.th("confirm"))
        if names:
            label = ", ".join(names)
            self.status = L(f"bỏ qua {label}", f"skipping {label}")
            if cpos is None:
                self.click_client(self.f5_center(), "Refresh")
                cpos = self.wait_confirm()
                if cpos is None:
                    self.bought = None
                    self.refreshes += 1
                    self.skipped += 1
                    self.add_history(label, "skip_noconfirm")
                    self.sleep(float(self.cfg["after_burst"]))
                    return
            self.skipped += 1
            self.refreshes += 1
            self.bought = None
            log.info(L(f"Bỏ qua {label} (đã bỏ {self.skipped}, làm mới {self.refreshes})",
                       f"Skipping {label} (skipped {self.skipped}, refreshes {self.refreshes})"))
            self.add_history(label, "skip")
            self.click_client(cpos, "Confirm")
            self.sleep(float(self.cfg["after_confirm"]))
            return
        if cpos:
            log.info(L("Tướng Epic -> Xác nhận làm mới.", "Epic general -> confirm refresh."))
            self.click_client(cpos, "Confirm")
            self.refreshes += 1
            self.sleep(float(self.cfg["after_confirm"]))
            return
        f5img, _x, _y = self.crop(screen, self.boxes()["f5"])
        if not self.find_in(f5img, 0, 0, "F5", self.th("refresh")):
            log.warning(L("Nút Làm mới đã đổi chỗ -> tìm lại.", "The Refresh button moved -> locating again."))
            self.f5 = None
            self.sleep(0.5)
            return
        limit = int(self.cfg["gem_limit"])
        if limit and self.gems() >= limit:
            raise Halt(L(f"Đã tiêu {self.gems()} gem (giới hạn {limit}).", f"Spent {self.gems()} gems (limit {limit})."), "done")
        self.status = L("đang làm mới", "refreshing")
        gap = float(self.cfg["click_gap"])
        for _ in range(max(1, int(self.cfg["burst"]))):
            self.click_client(self.f5_center(), "Refresh", move=0.02)
            self.refreshes += 1
            self.bought = None
            self.sleep(gap)
            if limit and self.gems() >= limit:
                break
        self.sleep(float(self.cfg["after_burst"]))

    def wait_confirm(self):
        end = time.time() + float(self.cfg["confirm_wait"])
        while time.time() < end:
            self.sleep(0.15)
            pos, _s = self.find_dialog("Confirm", self.th("confirm"))
            if pos:
                return pos
        return None

    # ------------------------------------------------------------------ báo cáo
    def summary(self):
        got = self.state["recruited"]
        lines = [f"• {n}: {got.get(n, 0)}/{need}" for n, need in self.targets().items()]
        s = self.stats()
        lines.append(L(f"Làm mới {s['refreshes']} lần (~{s['gems']} gem), bỏ qua {s['skipped']} tướng, {s['elapsed'] / 60:.0f} phút",
                       f"{s['refreshes']} refreshes (~{s['gems']} gems), {s['skipped']} skipped, {s['elapsed'] / 60:.0f} min"))
        return "\n".join(lines)

    def _report(self):
        every = float(self.cfg.get("report_minutes") or 0)
        if every and time.time() - self.last_report >= every * 60:
            self.last_report = time.time()
            notify.send(self.ctx.settings, L("📊 Quay tướng đang chạy\n", "📊 Tavern bot running\n") + self.summary())

    # ------------------------------------------------------------------ chạy
    def run(self, job):
        self.job = job
        self.t0 = time.time()
        reason, kind, shot = L("đã dừng", "stopped"), "user", ""
        log.info(L(f"QUAY TƯỚNG - cần: {self.remaining()}", f"TAVERN - targets: {self.remaining()}"))
        try:
            if not self.remaining():
                raise Halt(L("Không có tướng nào cần tuyển (đã đủ hoặc chưa nhập).", "No generals left to recruit."), "done")
            notify.send(self.ctx.settings, L("▶ Bắt đầu quay tướng\n", "▶ Tavern bot started\n") + self.summary())
            while not job.stopped:
                self.step()
                self._report()
        except Halt as h:
            reason, kind, shot = h.text, h.kind, h.shot
            self.end_kind = kind
        except (Stopped, WindowGone):
            pass
        except Exception as e:
            log.exception("tavern")
            reason, kind = f"{type(e).__name__}: {e}", "error"
        finally:
            tot = self.state["totals"]
            tot["refreshes"] = tot.get("refreshes", 0) + self.refreshes
            tot["skipped"] = tot.get("skipped", 0) + self.skipped
            save_state(self.state)
        self.status = reason
        (log.warning if kind == "error" else log.info)(L("ĐÃ DỪNG QUAY TƯỚNG: ", "TAVERN STOPPED: ") + reason)
        log.info(self.summary())
        if kind != "found":          # "found" đã báo riêng
            notify.send(self.ctx.settings, ("⏹ " if kind != "done" else "🏁 ") + reason + "\n" + self.summary(), shot or None,
                        "good" if kind == "done" else "stop")
