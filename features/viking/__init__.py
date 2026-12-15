"""
Solo Viking cho nhiều tài khoản (dùng chung danh sách tài khoản + ảnh ô tướng với Săn boss).

Mỗi tài khoản, lần lượt:
  1. Thấy nút Triệu hồi -> bấm, kiểm tra nút đã biến mất (bấm được thật).
  2. Chờ 2 giây, bấm con Viking -> Tấn công -> Tấn công (thể lực) -> Đạo 1.
  3. Xem ô tướng đạo 1: chưa về -> bấm Quay lại, 5 giây sau bấm lại con Viking (tối đa 10 phút);
     không nhận ra -> DỪNG tài khoản (đi đánh khi không có tướng = quân bị thương).
  4. Hành quân => xong 1 level: "level đánh tiếp" + 1 và lưu lại.
  5. Cứ 10 giây tìm lại nút Triệu hồi.
Đánh xong level tối đa -> tài khoản dừng. Bot KHÔNG đọc level trên màn hình mà tự đếm.
Lỗi giữa chừng -> nút Triệu hồi sẽ không hiện lại -> dừng tài khoản, giữ nguyên màn hình.
"""

import logging
import time

from core import jobs, matcher, windows
from core import settings as settings_mod
from core.i18n import L
from features.common import Session, Stopped, Tagged, WindowGone

log = logging.getLogger("viking")
FEATURE = "viking"
JOB_NAME = "viking"
MODES = ("easy", "normal", "hard", "hell")
MAX_LEVEL = 50
DEFAULTS = {"accounts": {}, "army_wait_max": 600}

THRESH = 0.80
MONSTER_THRESH = 0.70        # hình con Viking động / lẫn nền bản đồ
AFTER_SUMMON = 2.0
RECHECK = 10                 # sau Hành quân / chưa thấy Triệu hồi: bao lâu tìm lại
ARMY_RETRY = 5               # đạo chưa về: bấm Quay lại rồi bao lâu thử lại
ARMY_CONF = 0.80
STEPS = (("TanCong", ("nút Tấn công", "Attack button"), 1.5),
         ("TanCongAction", ("nút Tấn công (thể lực)", "Attack (stamina) button"), 2.0),
         ("March1", ("đạo quân 1", "army 1"), 1.5))
SENT, WAITING, ERROR = "sent", "waiting", "error"

current = None


def cfg(ctx):
    return settings_mod.feature(ctx.settings, FEATURE, DEFAULTS)


def acc_cfg(c, acc):
    """Cài đặt Viking của 1 tài khoản: on, mode, levels {chế độ: [level đánh tiếp, level tối đa]}."""
    v = c["accounts"].setdefault(acc.id, {"on": False, "mode": "hard", "levels": {}})
    for m in MODES:
        v["levels"].setdefault(m, [1, MAX_LEVEL])
    if v.get("mode") not in MODES:
        v["mode"] = "hard"
    return v


def levels(v):
    return v["levels"][v["mode"]]


def running():
    return bool(jobs.running(JOB_NAME))


def start(ctx):
    global current
    if running():
        return None
    from features.boss_hunt import get_store
    current = VikingBot(ctx, get_store(ctx))
    return jobs.start(JOB_NAME, current.run)


def stop():
    for j in jobs.running(JOB_NAME):
        j.stop()


class _Runner:
    def __init__(self, acc, v):
        self.acc, self.v = acc, v
        self.log = Tagged(log, acc.name)
        self.session = None
        self.next_at = 0.0
        self.wait_since = None       # đã triệu hồi, đang chờ đạo 1 về
        self.done = False
        self.status = "…"


class VikingBot:
    def __init__(self, ctx, store):
        self.ctx = ctx
        self.store = store
        self.cfg = cfg(ctx)
        self.runners = [_Runner(a, acc_cfg(self.cfg, a)) for a in store.accounts if acc_cfg(self.cfg, a)["on"]]
        self.job = None
        self.levels_done = 0

    def snapshot(self):
        return {r.acc.id: r.status for r in self.runners}

    def _sleep(self, seconds):
        if self.job.wait(seconds):
            raise Stopped()

    # ------------------------------------------------------------------ vòng lặp
    def run(self, job):
        self.job = job
        log.info("=" * 50)
        log.info("SOLO VIKING")
        if not self.runners:
            log.error(L("Chưa bật tài khoản nào cho Viking.", "No account is enabled for Viking."))
            return
        for r in self.runners:
            nxt, mx = levels(r.v)
            r.log.info(L(f"Chế độ {r.v['mode'].capitalize()}: đánh từ level {nxt} tới {mx}.",
                         f"{r.v['mode'].capitalize()} mode: levels {nxt} to {mx}."))
            if nxt > mx:
                r.done, r.status = True, L(f"đã xong (tối đa {mx})", f"done (max {mx})")
            elif matcher.read_image(r.acc.army_image(1, "Ready")) is None:
                r.done = True
                r.status = L("thiếu ảnh ô tướng Ready đạo 1 -> không chạy", "no army 1 Ready image -> not running")
                r.log.warning(L("Chưa chụp ô tướng Ready của đạo 1 (Săn boss > Tài khoản & đạo quân) -> không biết "
                                "đạo đã về chưa, KHÔNG chạy để tránh quân bị thương.",
                                "Army 1 Ready image not captured (Boss hunting > Accounts & armies) -> cannot tell "
                                "if the army is back, NOT running to avoid wounded troops."))
        try:
            while not job.stopped and any(not r.done for r in self.runners):
                for r in self.runners:
                    if job.stopped:
                        break
                    if not r.done and time.time() >= r.next_at:
                        try:
                            self._step(r)
                        except WindowGone:
                            r.session = None
                            r.status = L("cửa sổ game đã đóng", "game window closed")
                self._sleep(1)
        except Stopped:
            pass
        finally:
            log.info(L("ĐÃ DỪNG SOLO VIKING", "SOLO VIKING STOPPED"))

    def _step(self, r):
        r.next_at = time.time() + RECHECK
        if r.session is None:
            gw = windows.find_window_of_user(r.acc.user)
            if gw is None:
                r.status = L("không thấy game của tài khoản", "game window not found")
                return
            r.session = Session(self.ctx, FEATURE, gw, self.job, log, THRESH)
            r.session.log = r.log
        nxt, mx = levels(r.v)
        if nxt > mx:
            r.done, r.status = True, L(f"đã xong (tối đa {mx})", f"done (max {mx})")
            return
        if r.wait_since is None:
            if not self._summon(r, nxt):
                return
            self._sleep(AFTER_SUMMON)
        result = self._attack(r)
        if result == WAITING:
            r.wait_since = r.wait_since or time.time()
            waited = time.time() - r.wait_since
            if waited > self.cfg["army_wait_max"]:
                self._fail(r, nxt, L(f"đạo 1 chờ {waited / 60:.0f} phút vẫn chưa về", f"army 1 not back after {waited / 60:.0f} min"))
                return
            r.status = L(f"level {nxt}: đạo 1 chưa về ({waited:.0f}s)", f"level {nxt}: army 1 not back ({waited:.0f}s)")
            if not self._back_to_viking(r):
                self._fail(r, nxt, L("bấm Quay lại không về được chỗ thấy con Viking", "Back did not return to the Viking"))
                return
            r.next_at = time.time() + ARMY_RETRY
            return
        if result == ERROR:
            self._fail(r, nxt, L("không thấy nút / không nhận ra ô tướng (xem log)", "button not found / general slot not recognised (see log)"))
            return
        r.wait_since = None
        levels(r.v)[0] = nxt + 1
        self.levels_done += 1
        self.ctx.save()
        r.log.info(L(f"Đã xuất quân đánh Viking level {nxt}.", f"Marched at Viking level {nxt}."))
        if nxt >= mx:
            r.done = True
            r.status = L(f"đã đánh tới level tối đa {mx}", f"reached max level {mx}")
        else:
            r.status = L(f"đã đánh level {nxt}, chờ nút Triệu hồi", f"level {nxt} sent, waiting for Summon")

    def _summon(self, r, level):
        s = r.session
        btn = s.find("TrieuHoi")
        if not btn:
            r.status = L(f"chờ nút Triệu hồi (level {level})", f"waiting for Summon (level {level})")
            return False
        for i in range(3):
            s.click(btn, L(f"nút Triệu hồi (level {level})", f"Summon button (level {level})"), wait=1.0)
            again = s.find("TrieuHoi")
            if not again:
                r.status = L(f"đã triệu hồi level {level}", f"summoned level {level}")
                return True
            btn = again
        r.done = True
        r.status = L("bấm Triệu hồi 3 lần không được -> đã dừng", "Summon clicked 3 times without effect -> stopped")
        r.log.warning(r.status)
        return False

    @staticmethod
    def _fail(r, level, why):
        r.done = True
        r.status = L(f"LỖI ở level {level} -> đã dừng: {why}", f"ERROR at level {level} -> stopped: {why}")
        r.log.warning(r.status + L(". Tự xử lý trong game, sửa 'Level đánh tiếp' nếu cần rồi chạy lại.",
                                   ". Fix it in the game, adjust 'Next level' if needed, then start again."))

    def _army_state(self, r):
        """ready / waiting / unknown: so ô tướng đạo 1 với ảnh Ready (tài khoản) và Waiting."""
        s = r.session
        self._sleep(1.0)
        ready = matcher.read_image(r.acc.army_image(1, "Ready"))
        waits = []
        own = matcher.read_image(r.acc.army_image(1, "Waiting"))
        if own is not None:
            ref = self.store.army_ref(r.acc, 1, "Waiting")
            waits.append((own, ref[1] if ref else None))
        waits += self.ctx.vision.images(FEATURE, "March1/Waiting")
        ref_r = self.store.army_ref(r.acc, 1, "Ready")
        rs = ws = 0.0
        for attempt in range(2):
            screen = s.shot()
            sc = self.ctx.vision.base_scale(s.gw, screen.shape[0], ref_r[1] if ref_r else None)
            m = matcher.find(screen, [ready], ARMY_CONF, [sc], True, sc * 0.85, sc * 1.15)
            rs = m.score if m else 0.0
            if rs >= ARMY_CONF:
                return "ready"
            ws = 0.0
            for img, ref in waits:
                sc = self.ctx.vision.base_scale(s.gw, screen.shape[0], ref)
                m = matcher.find(screen, [img], ARMY_CONF, [sc], True, sc * 0.85, sc * 1.15)
                ws = max(ws, m.score if m else 0.0)
            if ws < ARMY_CONF:
                break
            if attempt == 0:
                self._sleep(0.8)
        if ws >= ARMY_CONF:
            return "waiting"
        r.log.warning(L(f"Không nhận ra ô tướng đạo 1 (Ready {rs:.2f}, Waiting {ws:.2f}).",
                        f"Army 1 general slot not recognised (Ready {rs:.2f}, Waiting {ws:.2f})."))
        return "unknown"

    def _attack(self, r):
        s = r.session
        monster = s.find("VikingMonster", MONSTER_THRESH, attempts=4)
        if not monster:
            r.log.warning(L("Không thấy con Viking.", "Viking not found."))
            return ERROR
        s.click(monster, L("con Viking", "the Viking"), wait=1.5)
        for name, (vi, en), wait in STEPS:
            pos = s.find(name, attempts=3)
            if not pos:
                r.log.warning(L(f"Không thấy {vi}.", f"{en} not found."))
                return ERROR
            s.click(pos, L(vi, en), wait=wait)
        state = self._army_state(r)
        if state == "waiting":
            return WAITING
        if state != "ready":
            return ERROR
        pos = s.find("HanhQuan", attempts=3)
        if not pos:
            r.log.warning(L("Không thấy nút Hành quân.", "March button not found."))
            return ERROR
        s.click(pos, L("nút Hành quân", "March button"), wait=1.5)
        return SENT

    def _back_to_viking(self, r):
        s = r.session
        for _ in range(3):
            back = s.find("Back", attempts=2)
            if not back:
                return False
            s.click(back, L("nút Quay lại (đạo chưa về)", "Back button (army not back)"), wait=1.5)
            if s.find("VikingMonster", MONSTER_THRESH):
                return True
        return False
