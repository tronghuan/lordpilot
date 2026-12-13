"""
Tự tham gia rally boss của liên minh (màn "Chiến Tranh > Chiến Tranh Quái Vật") trên MỌI cửa sổ
game đang mở: lần lượt từng cửa sổ, tham gia hết rally có thể rồi sang cửa sổ khác.

  - nút xanh "Tham gia" -> nhấn -> "Hành quân" -> game tự về danh sách (thẻ thành xám "Đã tham gia")
  - nhấn "Tham gia" mà game không mở màn chọn quân -> đủ đường hành quân -> chờ rồi thử lại
  - hết nút "Tham gia" ở phần đang thấy -> cuộn xuống tìm tiếp; cuối danh sách -> cuộn về đầu
  - màn chiến tranh bị đóng (thấy icon chiến tranh ở màn hình chính) -> nhấn icon mở lại
  - chế độ SvS (tùy chọn): chỉ vào rally của người tổ chức có ảnh trong danh sách (tự chụp)
Nút xanh / xám cùng hình -> phân biệt bằng độ bão hòa màu (xanh ~187, xám ~9).
"""

import logging
import os
import time

import cv2

from core import jobs, matcher, paths, windows
from core import settings as settings_mod
from core.i18n import L
from features.common import Session, Stopped, WindowGone, game_label

log = logging.getLogger("rallies")
FEATURE = "rallies"
JOB_NAME = "rallies"
DEFAULTS = {"svs": False, "max_marches": 5, "poll": 20, "full_wait": 20}
RALLIER_DIR = os.path.join(paths.DATA_DIR, "rallies", "ralliers")

JOIN_T, JOINED_T, MARCH_T, BACK_T, ICON_T = 0.75, 0.80, 0.85, 0.85, 0.60
MIN_SATURATION = 80
RALLIER_T = 0.80
RALLIER_REGION = (-350, -190, -170, -45)   # vùng avatar + tên người tổ chức so với nút Tham gia (px chuẩn)
ICON_EVERY = 60
SCROLL_FROM, SCROLL_TO = (0.334, 0.79), (0.334, 0.49)
SCROLL_MOVED = 0.05
MAX_PAGES = 20
MARCH_TIMEOUT = 3
RETURN_TIMEOUT = 5
FAILED_SKIP = 60
JOINED, FULL, ERROR = "joined", "full", "error"

current = None


def cfg(ctx):
    return settings_mod.feature(ctx.settings, FEATURE, DEFAULTS)


def running():
    return bool(jobs.running(JOB_NAME))


def start(ctx):
    global current
    if running():
        return None
    current = RallyBot(ctx)
    return jobs.start(JOB_NAME, current.run)


def stop():
    for j in jobs.running(JOB_NAME):
        j.stop()


def ralliers():
    """{tên: ảnh} người tổ chức (SvS)."""
    out = {}
    if os.path.isdir(RALLIER_DIR):
        for f in sorted(os.listdir(RALLIER_DIR)):
            if f.lower().endswith(".png"):
                img = matcher.read_image(os.path.join(RALLIER_DIR, f))
                if img is not None:
                    out[f[:-4]] = img
    return out


def save_rallier(name, img):
    os.makedirs(RALLIER_DIR, exist_ok=True)
    safe = "".join(c for c in name if c.isalnum() or c in " _-").strip() or "rallier"
    matcher.write_image(os.path.join(RALLIER_DIR, safe + ".png"), img)


def saturation(screen, m):
    crop = screen[m.y:m.y + m.h, m.x:m.x + m.w]
    return float(cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)[..., 1].mean()) if crop.size else 0.0


def changed_ratio(a, b, px=40):
    if a.shape != b.shape:
        return 1.0
    d = cv2.absdiff(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b, cv2.COLOR_BGR2GRAY))
    return float((d > px).mean())


class _Win:
    """Trạng thái của 1 cửa sổ game."""

    def __init__(self, pid):
        self.pid = pid
        self.joined = 0
        self.failed = {}
        self.page = 0
        self.next_check = 0.0
        self.next_icon = 0.0
        self.status = ""


class RallyBot:
    def __init__(self, ctx):
        self.ctx = ctx
        self.cfg = cfg(ctx)
        self.wins = {}
        self.job = None
        self.s = None           # Session của cửa sổ đang xử lý
        self.w = None
        self.ralliers = ralliers() if self.cfg["svs"] else {}

    def snapshot(self):
        return [(game_label(gw), self.wins.get(gw.pid, _Win(0)).joined, self.wins.get(gw.pid, _Win(0)).status)
                for gw in windows.find_windows()]

    def _status(self, text, level=logging.INFO):
        if text != self.w.status:
            self.s.log.log(level, text)
            self.w.status = text

    # ------------------------------------------------------------------ danh sách
    def scan(self, screen):
        """(Match các nút xanh "Tham gia", số nút "Đã tham gia")."""
        joins = [m for m in self.s.find_all("Thamgia", JOIN_T, screen) if saturation(screen, m) >= MIN_SATURATION]
        joined = len(self.s.find_all("Dathamgia", JOINED_T, screen))
        return joins, joined

    def on_list(self, timeout):
        end = time.time() + timeout
        while True:
            joins, joined = self.scan(self.s.shot())
            if joins or joined:
                return True
            if time.time() >= end:
                return False
            self.s.sleep(0.4)

    def scroll(self, down=True):
        before = self.s.shot()
        a, b = (SCROLL_FROM, SCROLL_TO) if down else (SCROLL_TO, SCROLL_FROM)
        self.s.drag(a, b)
        self.s.sleep(0.8)
        return changed_ratio(before, self.s.shot()) >= SCROLL_MOVED

    def to_top(self):
        if self.w.page == 0:
            return
        for _ in range(MAX_PAGES):
            if not self.scroll(down=False):
                break
        self.w.page = 0

    def rallier_of(self, screen, m):
        sc = m.scale
        cx, cy = m.center
        x0, y0, x1, y1 = (int(v * sc) for v in RALLIER_REGION)
        H, W = screen.shape[:2]
        crop = screen[max(0, cy + y0):min(H, cy + y1), max(0, cx + x0):min(W, cx + x1)]
        best, name = 0.0, None
        for n, img in self.ralliers.items():
            mm = matcher.find(crop, [img], RALLIER_T, [1.0, round(self.ctx.vision.base_scale(self.s.gw, H), 3)], True, 0.7, 1.4)
            if mm and mm.score > best:
                best, name = mm.score, n
        return name if best >= RALLIER_T else None

    # ------------------------------------------------------------------ tham gia 1 rally
    def go_back(self):
        pos = self.s.find("Back", BACK_T)
        if pos:
            self.s.click(pos, L("nút Quay lại", "Back button"))
        else:
            self.s.press("esc", L("quay lại danh sách", "back to the list"))

    def join(self, m):
        s = self.s
        s.click(s.to_screen(m.center), L('"Tham gia"', '"Join"'))
        march, end = None, time.time() + MARCH_TIMEOUT
        while march is None and time.time() < end:
            march = s.find("Hanhquan", MARCH_T)
            if march is None:
                s.sleep(0.4)
        if march is None:
            if self.on_list(1):
                return FULL
            s.log.warning(L('Không thấy nút "Hành quân" -> quay lại danh sách.', 'No "March" button -> back to the list.'))
            self.go_back()
            return ERROR
        s.click(march, L('"Hành quân"', '"March"'))
        if self.on_list(RETURN_TIMEOUT):
            return JOINED
        s.log.warning(L("Hành quân xong nhưng chưa về danh sách -> quay lại.", "Marched but not back on the list -> going back."))
        self.go_back()
        return ERROR

    def reopen(self):
        """Thấy icon chiến tranh ở màn hình chính (màn chiến tranh đã bị đóng) -> nhấn mở lại."""
        if time.time() < self.w.next_icon or not self.s.has("Rallies"):
            return False
        self.w.next_icon = time.time() + ICON_EVERY
        pos = self.s.find("Rallies", ICON_T)
        if not pos:
            return False
        self.s.log.warning(L("Màn chiến tranh đã đóng -> mở lại.", "The war screen was closed -> reopening."))
        self.s.click(pos, L("icon chiến tranh", "war icon"), wait=2)
        if self.s.has("TabQuaiVat"):
            tab = self.s.find("TabQuaiVat")
            if tab:
                self.s.click(tab, L('tab "Chiến Tranh Quái Vật"', '"Monster War" tab'))
        self.w.page, self.w.status = 0, ""
        return True

    def _done(self, text, wait):
        self._status(text)
        self.to_top()
        self.w.next_check = time.time() + wait

    def process(self):
        w, c = self.w, self.cfg
        while True:
            screen = self.s.shot()
            joins, joined = self.scan(screen)
            if not joins and not joined and w.page == 0:
                self._done(L('Không thấy rally (danh sách trống, hoặc game không ở màn "Chiến Tranh Quái Vật").',
                             'No rally visible (empty list, or the game is not on the "Monster War" screen).'), c["poll"])
                return
            if joined >= c["max_marches"]:
                self._done(L(f"Đủ {c['max_marches']} đạo -> thử lại sau {c['full_wait']}s.",
                             f"All {c['max_marches']} marches used -> retry in {c['full_wait']}s."), c["full_wait"])
                return
            cards = [(m, self.rallier_of(screen, m) if self.ralliers else None) for m in joins]
            if self.ralliers:
                cards = [(m, n) for m, n in cards if n]
            now = time.time()
            todo = [(m, n) for m, n in cards if w.failed.get(self._key(m), 0) <= now]
            if not todo:
                if w.page < MAX_PAGES and self.scroll(down=True):
                    w.page += 1
                    continue
                self._done(L("Chưa có rally mới.", "No new rally."), c["poll"])
                return
            w.status = ""
            m, name = todo[0]
            self.s.log.info(L(f"--- {len(todo)} rally chưa tham gia -> tham gia rally đầu", f"--- {len(todo)} rallies to join -> joining the first")
                            + (f" ({name})" if name else "") + " ---")
            result = self.join(m)
            if result == JOINED:
                w.joined += 1
                self.s.log.info(L(f"Đã tham gia (tổng {w.joined}).", f"Joined (total {w.joined})."))
            elif result == FULL:
                self._done(L(f"Đủ đường hành quân -> thử lại sau {c['full_wait']}s.",
                             f"No free march -> retry in {c['full_wait']}s."), c["full_wait"])
                return
            else:
                w.failed[self._key(m)] = time.time() + FAILED_SKIP

    def _key(self, m):
        return self.w.page, m.center[0] // 100, m.center[1] // 100

    # ------------------------------------------------------------------ vòng lặp
    def run(self, job):
        self.job = job
        log.info(L("THAM GIA RALLY - BẮT ĐẦU", "JOIN RALLIES - STARTED")
                 + (L(f" (SvS: chỉ rally của {', '.join(self.ralliers)})", f" (SvS: only rallies of {', '.join(self.ralliers)})")
                    if self.ralliers else ""))
        try:
            while not job.stopped:
                wins = windows.find_windows()
                if not wins:
                    if job.wait(self.cfg["poll"]):
                        break
                    continue
                now = time.time()

                def due(gw):
                    w = self.wins.get(gw.pid)
                    return 0.0 if w is None else min(w.next_check, w.next_icon if self.ctx.vision.images(FEATURE, "Rallies") else w.next_check)

                ready = [gw for gw in wins if due(gw) <= now]
                if not ready:
                    wake = min(due(gw) for gw in wins)
                    if job.wait(min(max(wake - now, 0.2), self.cfg["poll"])):
                        break
                    continue
                for gw in ready:
                    self.w = self.wins.setdefault(gw.pid, _Win(gw.pid))
                    self.s = Session(self.ctx, FEATURE, gw, job, log)
                    try:
                        if self.reopen() or self.w.next_check <= time.time():
                            self.process()
                    except WindowGone:
                        self.w.next_check = time.time() + self.cfg["poll"]
        except Stopped:
            pass
        finally:
            log.info(L("ĐÃ DỪNG THAM GIA RALLY", "JOIN RALLIES STOPPED"))
