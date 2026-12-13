"""
Tự chào Mỹ Nhân trên MỌI cửa sổ game đang mở (mở sẵn màn hình Mỹ Nhân ở từng game).

Mỗi lượt:
  1. Lần lượt từng game: thấy tiêu đề "Mỹ Nhân" + icon Chào sẵn sàng -> nhấn tới khi icon đổi
     (game mở hội thoại Mỹ Nhân - Đế Vương, icon bị ẩn).
  2. Rồi quay lại từng game vừa chào: nhấn click-location cho hội thoại chạy tiếp tới khi icon Chào
     hiện lại (thường là đếm ngược).
  3. Cứ 10 giây xem lại. Game thấy "Chào 10/10" thì xong; xong hết thì dừng.
Bất kỳ lúc nào thấy popup lên cấp -> nhấn "Xác nhận".
Icon sẵn sàng / đếm ngược / 10/10 khớp chéo nhau khá cao -> lấy cái khớp NHẤT trong 3 ảnh.
"""

import logging
import time

from core import jobs, matcher, windows
from core import settings as settings_mod
from core.i18n import L
from features.common import Session, Stopped, WindowGone, game_label

log = logging.getLogger("greet")
FEATURE = "greet"
JOB_NAME = "greet"
DEFAULTS = {"interval": 10}

TITLE = ("my-nhan-title", 0.85)
STATES = (("ready", "greet", 0.85, None), ("countdown", "greet7-coutdown", 0.85, 80), ("done", "hoan-thanh", 0.90, None))
CLICK_LOC = ("click-location", 0.85)
POPUPS = ("Screenshot_4", "Screenshot_5", "Screenshot_6", "Screenshot_7")
POPUP_T = 0.75
CONFIRM = ("Screenshot_2", 0.70)
STEP_TIMEOUT = 60
MAX_GREET_CLICKS = 5
GREET_SETTLE = 1.5
TALK_TIMEOUT = 120
MAX_LOC_CLICKS = 30
MAX_POPUP_CLICKS = 5
UI_WAIT = 1.5

current = None


def cfg(ctx):
    return settings_mod.feature(ctx.settings, FEATURE, DEFAULTS)


def running():
    return bool(jobs.running(JOB_NAME))


def start(ctx):
    global current
    if running():
        return None
    current = GreetBot(ctx)
    return jobs.start(JOB_NAME, current.run)


def stop():
    for j in jobs.running(JOB_NAME):
        j.stop()


class Greeter(Session):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.done = False
        self.gone = False
        self.greets = 0
        self.status = ""

    @property
    def active(self):
        return not (self.done or self.gone)

    def say(self, text, level=logging.INFO):
        if text != self.status:
            self.log.log(level, text)
            self.status = text

    def _pos(self, name, thresh, screen):
        m, _b, _s = self.match(name, thresh, screen)
        return self.vision.to_screen(self.gw, m) if m else None

    def state(self, screen):
        """(ready / countdown / done hoặc None, tọa độ màn hình, độ khớp)."""
        best = (None, None, 0.0)
        for st, name, thresh, rows in STATES:
            if rows:
                m = None
                for img, ref in self.vision.images(FEATURE, name):
                    sc = self.vision.base_scale(self.gw, screen.shape[0], ref)
                    mm = matcher.find(screen, [img[:rows]], thresh, [sc], True, sc * 0.8, sc * 1.25)
                    if mm and (m is None or mm.score > m.score):
                        m = mm
            else:
                m = self.vision.find(self.gw, screen, FEATURE, name, thresh)
            if m and m.score >= thresh and m.score > best[2]:
                best = (st, self.vision.to_screen(self.gw, m), m.score)
        return best

    def clear_popups(self, screen):
        for _ in range(MAX_POPUP_CLICKS):
            if not any(self.match(p, POPUP_T, screen)[0] for p in POPUPS):
                return screen
            ok = self._pos(*CONFIRM, screen)
            if ok is None:
                self.log.warning(L('Thấy popup nhưng không thấy nút "Xác nhận".', 'Popup seen but no "Confirm" button.'))
                self.save_debug("popup", screen)
                return screen
            self.click(ok, L('"Xác nhận" (popup)', '"Confirm" (popup)'), wait=UI_WAIT)
            screen = self.shot()
        return screen

    def visit(self):
        """True nếu game đang hội thoại (vừa chào / đang dở) -> cần bước nhấn click-location."""
        screen = self.clear_popups(self.shot())
        if not self._pos(*TITLE, screen):
            self.say(L('Không thấy tiêu đề "Mỹ Nhân" -> game không ở màn hình Mỹ Nhân, bỏ qua.',
                       'No "Beauty" title -> the game is not on the Beauty screen, skipped.'), logging.WARNING)
            return False
        st, pos, score = self.state(screen)
        if st == "done":
            self.done = True
            self.log.info(L(f'Thấy "Chào 10/10" ({score:.2f}) -> HOÀN THÀNH.', f'"Greet 10/10" seen ({score:.2f}) -> DONE.'))
            return False
        if st == "countdown":
            self.say(L("Icon Chào đang đếm ngược -> chờ.", "Greet icon is counting down -> waiting."))
            return False
        if st is None:
            if self._pos(*CLICK_LOC, screen):
                self.status = ""
                self.log.info(L("Đang hội thoại dở -> làm tiếp.", "Dialogue in progress -> continuing."))
                return True
            self.say(L("Không nhận ra icon Chào -> bỏ qua lượt này.", "Greet icon not recognised -> skipping this round."), logging.WARNING)
            return False
        self.status = ""
        self.log.info(L(f"Icon Chào sẵn sàng ({score:.2f}) -> chào.", f"Greet icon ready ({score:.2f}) -> greeting."))
        return self.greet()

    def greet(self):
        start, clicks = time.time(), 0
        while time.time() - start < STEP_TIMEOUT:
            screen = self.clear_popups(self.shot())
            st, pos, _score = self.state(screen)
            if st == "done":
                self.done = True
                return False
            if st != "ready":
                self.greets += 1
                self.log.info(L(f"  Đã chào sau {clicks} lần nhấn.", f"  Greeted after {clicks} clicks."))
                return True
            if clicks >= MAX_GREET_CLICKS:
                break
            clicks += 1
            self.click(pos, L(f"icon Chào (lần {clicks})", f"greet icon (click {clicks})"), wait=UI_WAIT)
            self.sleep(GREET_SETTLE)
        self.log.warning(L(f"  Nhấn icon Chào {clicks} lần mà vẫn sẵn sàng -> lượt sau thử lại.",
                           f"  Greet icon still ready after {clicks} clicks -> retry next round."))
        self.save_debug("greet_failed")
        return False

    def talk(self):
        start, clicks = time.time(), 0
        while time.time() - start < TALK_TIMEOUT:
            screen = self.clear_popups(self.shot())
            st, _pos, score = self.state(screen)
            if st is not None:
                if st == "done":
                    self.done = True
                self.log.info(L(f"  Hội thoại xong sau {clicks} lần nhấn (icon: {st}).", f"  Dialogue finished after {clicks} clicks (icon: {st})."))
                return True
            pos = self._pos(*CLICK_LOC, screen)
            if pos is None:
                self.sleep(0.5)
                continue
            if clicks >= MAX_LOC_CLICKS:
                break
            clicks += 1
            self.click(pos, f"click-location ({clicks})", wait=UI_WAIT)
        self.log.warning(L("  Hội thoại chưa xong -> lượt sau làm tiếp.", "  Dialogue not finished -> continuing next round."))
        self.save_debug("talk_unfinished")
        return False


class GreetBot:
    def __init__(self, ctx):
        self.ctx = ctx
        self.cfg = cfg(ctx)
        self.sessions = []
        self.job = None

    def snapshot(self):
        return [(game_label(s.gw), s.greets, L("xong", "done") if s.done else s.status) for s in self.sessions]

    def run(self, job):
        self.job = job
        wins = windows.find_windows()
        self.sessions = [Greeter(self.ctx, FEATURE, gw, job, log) for gw in wins]
        if not self.sessions:
            log.error(L("Không có game nào đang mở.", "No game is open."))
            return
        log.info(L(f"CHÀO MỸ NHÂN: {len(self.sessions)} game", f"GREET BEAUTY: {len(self.sessions)} games"))
        try:
            while not job.stopped and any(s.active for s in self.sessions):
                talking = []
                for s in [s for s in self.sessions if s.active]:
                    try:
                        if s.visit():
                            talking.append(s)
                    except WindowGone:
                        s.gone = True
                for s in talking:
                    if s.active:
                        try:
                            s.talk()
                        except WindowGone:
                            s.gone = True
                if job.wait(self.cfg["interval"]):
                    break
            if not any(s.active for s in self.sessions):
                log.info(L("Mọi game đã chào xong 10/10.", "All games finished 10/10."))
        except Stopped:
            pass
        finally:
            log.info(L("ĐÃ DỪNG CHÀO MỸ NHÂN", "GREET BEAUTY STOPPED"))
