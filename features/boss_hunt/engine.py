"""
engine.py
=========
Điều phối nhiều tài khoản (1 tiến trình, lần lượt từng tài khoản vì dùng chuột thật).

Mỗi lượt: xét các BẬC ưu tiên từ cao xuống (loại ưu tiên #1 level cao nhất -> thấp nhất ->
loại #2 ... -> các loại còn lại). Bậc nào còn đạo RẢNH (ở bất kỳ tài khoản nào) đánh được
thì đọc boss của bậc đó; có boss -> tài khoản có đạo rảnh GẦN boss nhất đánh, xong lượt.
Bậc trên luôn được xét lại trước mỗi lần đánh bậc dưới.

Boss đã có tài khoản bay tới (đánh / boss mất) -> mọi tài khoản bỏ qua `hunted_minutes` phút.
Một bước lỗi (nhận ảnh sai...) -> KHÔNG ghi là đã đánh, về bản đồ làm lại; lỗi 3 lần -> tài
khoản đó tạm bỏ qua boss (tài khoản khác vẫn đánh được).
Lúc mọi đạo đều bận: đọc trước danh sách (evonai) hoặc bay tới kiểm tra nhãn vài boss sắp đánh.
"""

import collections
import logging
import time

from core import windows
from core.i18n import L
from features.boss_hunt import diag
from features.boss_hunt.bosses import distance
from features.boss_hunt.client import BUSY, GONE, SENT, GameClient, Stopped, _Prefixed
from features.boss_hunt.feed import Feed
from features.boss_hunt.store import ARMY_NUMBERS, HuntHistory, PositionMemory

log = logging.getLogger("boss_hunt")

IDLE_SLEEP = 5
PANEL_CHECK_EVERY = 30       # đang chờ đạo quân -> bao lâu xem bảng Hành quân 1 lần
TIER_MAX_AGE = 20            # danh sách 1 bậc đọc trong vòng bấy nhiêu giây -> dùng luôn
VERIFY_TOP = 5               # kiểm tra trước bấy nhiêu boss đầu danh sách sắp đánh
VERIFY_TTL = 180             # boss đã kiểm tra còn -> bấy nhiêu giây sau mới kiểm tra lại
ACCOUNT_RETRY = 30           # không thấy cửa sổ game -> bao lâu tìm lại
MAX_FAIL_STREAK = 5          # lỗi liên tiếp -> tài khoản nghỉ PAUSE_SECONDS
PAUSE_SECONDS = 60
MAX_BOSS_ATTEMPTS = 3
ARMY_BUSY_RETRY = 60         # ô tướng trống -> bấy nhiêu giây sau mới dùng lại đạo đó
PREVIEW_ROWS = 40
MAX_ERRORS = 5               # lỗi bất ngờ liên tiếp -> dừng bot


class Runner:
    def __init__(self, acc):
        self.acc = acc
        self.log = _Prefixed(log, acc.name)
        self.client = None
        self.retry_at = 0.0
        self.panel_check_at = 0.0
        self.fail_streak = 0
        self.boss_fails = {}
        self.given_up = {}
        self.status = "…"

    def set_status(self, text, level=None):
        if level and text != self.status:
            self.log.log(level, text)
        self.status = text

    def free_armies(self):
        """Đạo đã được giao boss và đang rảnh."""
        if not self.client:
            return set()
        now = time.time()
        return {a for a, t in self.client.army_busy_until.items() if t <= now and self.acc.armies.get(a)}


class Engine:
    def __init__(self, ctx, store):
        self.ctx = ctx
        self.store = store
        self.cfg = store.cfg
        self.history = HuntHistory(self.cfg["hunted_minutes"])
        self.positions = PositionMemory()
        self.feed = Feed(store)
        self.runners = [Runner(a) for a in store.accounts if a.enabled]
        self.verified = {}
        self.job = None
        self.sent = 0
        self.killed = collections.Counter()     # "loại level" -> số đạo đã gửi (thống kê)

    # ------------------------------------------------------------------ điều khiển
    @property
    def stopping(self):
        return self.job is not None and self.job.stopped

    def wait(self, seconds):
        if self.job is None:
            time.sleep(seconds)
            return False
        return self.job.wait(seconds)

    def _sleep(self, seconds):
        if self.wait(seconds):
            raise Stopped()

    def snapshot(self):
        """Trạng thái từng tài khoản cho UI."""
        now = time.time()
        known = self.feed.known(self.store.wanted_levels([r.acc for r in self.runners]))
        rows = []
        for r in self.runners:
            busy = ""
            if r.client:
                busy = ", ".join(f"{n}:{int(t - now)}s" for n, t in sorted(r.client.army_busy_until.items()) if t > now)
            rows.append({"name": r.acc.name, "window": r.client is not None,
                         "city": f"{r.acc.city[0]}:{r.acc.city[1]}" if r.acc.city else "?",
                         "busy": busy, "left": sum(1 for b in known if self._available(r, b)), "status": r.status})
        return rows

    # ------------------------------------------------------------------ chọn boss
    def _available(self, r, b):
        if self.history.done_ago(b.x, b.y) is not None or not r.acc.armies_for(b):
            return False
        t = r.given_up.get(b.xy)
        return t is None or time.time() - t >= self.cfg["hunted_minutes"] * 60

    def _ready(self):
        now = time.time()
        return [r for r in self.runners if r.client is not None and now >= r.retry_at]

    def tier_steps(self):
        """[(khóa, {loại: [level]}, ghi chú)] theo thứ tự xét; bậc cuối = các loại ngoài ưu tiên."""
        wanted = self.store.wanted_levels([r.acc for r in self.runners])
        tiers = []
        if self.cfg["priority_on"]:
            tiers = [(c, lv) for c in self.cfg["priority"] for lv in sorted(wanted.get(c, []), reverse=True)]
        steps = [((c, lv), {c: [lv]}, L(f"ưu tiên #{i + 1}: {c} Lv.{lv}", f"priority #{i + 1}: {c} Lv.{lv}"))
                 for i, (c, lv) in enumerate(tiers)]
        done = set(tiers)
        rest = {c: [lv for lv in lvs if (c, lv) not in done] for c, lvs in wanted.items()}
        rest = {c: lvs for c, lvs in rest.items() if lvs}
        if rest:
            steps.append(("rest", rest, L("ngoài danh sách ưu tiên", "not in the priority list") if tiers
                          else L("gần trước", "nearest first")))
        return steps

    def _tier_has_army(self, wanted, busy_ok=False):
        for r in self._ready():
            for a in (ARMY_NUMBERS if busy_ok else r.free_armies()):
                chosen = r.acc.armies.get(a, {})
                if any(set(lv) & set(chosen.get(c, ())) for c, lv in wanted.items()):
                    return True
        return False

    def _pick(self, bosses):
        """(tài khoản, boss, đạo): cặp tài khoản có đạo rảnh - boss gần nhau nhất. None nếu không có."""
        best = None
        for r in self._ready():
            free = r.free_armies()
            if not free:
                continue
            for i, b in enumerate(bosses):
                if not self._available(r, b):
                    continue
                arms = [a for a in r.acc.armies_for(b) if a in free]
                if not arms:
                    continue
                d = distance(r.acc.city, b.xy) if r.acc.city else float("inf")
                key = (d, -(b.level or 0), i)
                if best is None or key < best[0]:
                    best = (key, r, b, arms)
        if best is None:
            return None
        _k, r, b, arms = best
        # nhiều đạo rảnh đánh được -> dùng đạo được giao ít loại boss nhất (giữ đạo "đa năng")
        army = min(arms, key=lambda a: (sum(len(v) for v in r.acc.armies.get(a, {}).values()), a))
        return r, b, army

    def _nearest(self, b, runners=None):
        best = None
        for r in self._ready() if runners is None else runners:
            if self._available(r, b):
                d = distance(r.acc.city, b.xy) if r.acc.city else float("inf")
                if best is None or d < best[0]:
                    best = (d, r)
        return best

    # ------------------------------------------------------------------ vòng lặp
    def run(self, job):
        self.job = job
        log.info("=" * 50)
        log.info(L("SĂN BOSS - BẮT ĐẦU", "BOSS HUNT - STARTED"))
        if not self.runners:
            log.error(L("Không có tài khoản nào được bật.", "No account is enabled."))
            return
        for r in self.runners:
            for n in ARMY_NUMBERS:
                if r.acc.armies.get(n):
                    r.log.info(L(f"Đạo {n}: ", f"Army {n}: ") + r.acc.army_summary(n))
        if self.cfg["priority_on"] and self.cfg["priority"]:
            log.info(L("Ưu tiên: ", "Priority: ") + " > ".join(self.cfg["priority"])
                     + L(", level cao trước, tài khoản gần boss nhất đánh.", ", higher level first, nearest account attacks."))
        else:
            log.info(L("Boss gần trước, tài khoản gần boss nhất đánh.", "Nearest boss first, nearest account attacks."))
        errors = 0
        try:
            while not self.stopping:
                try:
                    if not self._turn():
                        self._sleep(IDLE_SLEEP)
                    errors = 0
                except Stopped:
                    raise
                except Exception:
                    # lỗi bất ngờ (cửa sổ đóng giữa chừng...) -> ghi log, nghỉ rồi chạy tiếp; lỗi liền 5 lần -> dừng
                    errors += 1
                    log.exception(L(f"Lỗi bất ngờ ({errors}/{MAX_ERRORS})", f"Unexpected error ({errors}/{MAX_ERRORS})"))
                    if errors >= MAX_ERRORS:
                        break
                    for r in self.runners:
                        r.client = None          # tìm lại cửa sổ game
                    self._sleep(10)
        except Stopped:
            pass
        finally:
            log.info(L(f"ĐÃ DỪNG SĂN BOSS (đã xuất quân {self.sent} lần).", f"BOSS HUNT STOPPED ({self.sent} marches sent)."))

    def _attach(self, r):
        gw = windows.find_window_of_user(r.acc.user)
        if gw is None:
            user = r.acc.user or windows.current_user()
            r.set_status(L(f"không thấy game của user Windows '{user}'", f"no game window of Windows user '{user}'"), logging.WARNING)
            return False
        if gw.minimized:
            gw = windows.restore(gw)
        r.client = GameClient(self, r.acc, gw)
        mon = diag.monitor_of(gw)
        r.log.info(L("Cửa sổ game", "Game window") + f" {gw.width}x{gw.height} ({gw.user})"
                   + (L(f", màn hình {mon[0]} {mon[1]['w']}x{mon[1]['h']} {mon[1]['scale']}%",
                        f", monitor {mon[0]} {mon[1]['w']}x{mon[1]['h']} {mon[1]['scale']}%") if mon else "")
                   + f", DPI {diag.window_dpi(gw)}.")
        if self.cfg["zoom_reset"]:
            r.set_status(L("đưa zoom bản đồ về mặc định", "resetting the map zoom"))
            r.client.reset_zoom()
        if diag.needs_check(r.acc, r.client.gw):
            r.set_status(L("kiểm tra màn hình (lần đầu ở kích thước cửa sổ này)", "screen check (first time at this window size)"))
            self.screen_check(r, auto=True)
        r.set_status(L("sẵn sàng", "ready"))
        return True

    def screen_check(self, r, auto=False):
        """Kiểm tra màn hình 1 tài khoản (không click), ghi kết quả vào log. Trả về số vấn đề."""
        try:
            problems, lines, _shot = diag.check(r.client, auto)
        except Stopped:
            raise
        except Exception:
            r.log.exception(L("Lỗi kiểm tra màn hình", "Screen check error"))
            return 0
        for level, text in lines:
            r.log.log(level, text)
        return problems

    def check_screens(self):
        """Nút "Kiểm tra màn hình": kiểm tra mọi tài khoản đang bật (không click). Trả về tổng số vấn đề."""
        total = 0
        for r in self.runners:
            gw = windows.find_window_of_user(r.acc.user)
            if gw is None:
                user = r.acc.user or windows.current_user()
                r.log.warning(L(f"Không thấy game của user Windows '{user}' -> bỏ qua.", f"No game window of Windows user '{user}' -> skipped."))
                continue
            if gw.minimized:
                gw = windows.restore(gw)
            total += self._check_one(r, gw)
        return total

    def _check_one(self, r, gw):
        client, r.client = r.client, GameClient(self, r.acc, gw)
        try:
            return self.screen_check(r)
        finally:
            r.client = client

    def _turn(self):
        now = time.time()
        for r in self.runners:
            if r.client is None and now >= r.retry_at and not self._attach(r):
                r.retry_at = now + ACCOUNT_RETRY
        if not self._ready():
            return False
        steps = self.tier_steps()
        if not steps:
            for r in self.runners:
                r.set_status(L("chưa chọn boss cho đạo quân nào", "no boss chosen for any army"))
            return False
        for key, wanted, note in steps:
            if not self._tier_has_army(wanted):
                continue
            picked = self._pick(self.feed.read(key, wanted, TIER_MAX_AGE))
            if picked:
                r, boss, army = picked
                return self._hunt(r, boss, army, note)
        acted = self._prepare(steps)
        for r in self._ready():
            if time.time() >= r.panel_check_at and r.client.refresh_window():
                r.panel_check_at = time.time() + PANEL_CHECK_EVERY
                r.client.read_march_status()
        return acted

    def _set_status_all(self, text):
        for r in self._ready():
            r.set_status(text if not r.free_armies() else L("đạo rảnh chưa có boss hợp; ", "free army has no matching boss; ") + text)

    def _prepare(self, steps):
        """1 việc nhỏ lúc không có gì để đánh: đọc lại bậc cũ nhất (evonai) / kiểm tra trước 1 boss."""
        relevant = [(k, w, n) for k, w, n in steps if self._tier_has_army(w, busy_ok=True)]
        if self.feed.live:
            stale = [(self.feed.age(k), -i, k, w) for i, (k, w, _n) in enumerate(relevant)]
            stale = [s for s in stale if s[0] > TIER_MAX_AGE]
            if stale:
                _a, _i, key, wanted = max(stale, key=lambda s: (s[0], s[1]))
                self._set_status_all(L("các đạo bận -> đọc trước danh sách boss", "armies busy -> reading the boss list ahead"))
                self.feed.read(key, wanted, 0)
                return True
        target = self._next_verify(relevant)
        if target is None:
            wanted = self.store.wanted_levels([r.acc for r in self.runners])
            n = sum(1 for b in self.feed.known(wanted) if self._nearest(b))
            self._set_status_all(L(f"chờ đạo quân về - còn {n} boss", f"waiting for armies - {n} bosses left") if n else
                                 L("chưa có boss hợp (thêm tọa độ ở tab Tọa độ boss)", "no matching boss (add coordinates in the Boss coordinates tab)"))
            return False
        r, b = target
        what = f"{b.label} X:{b.x} Y:{b.y}"
        self._set_status_all(L("các đạo bận -> kiểm tra trước ", "armies busy -> checking ahead ") + what)
        r.log.info(L("Kiểm tra trước (các đạo đang bận): ", "Checking ahead (armies busy): ") + what)
        if not r.client.refresh_window() or not r.client.go_to(b.x, b.y):
            self.verified[b.xy] = time.time()
            return True
        if r.client.verify_boss(b):
            self.verified[b.xy] = time.time()
        else:
            self.history.add(b.x, b.y)
            r.log.info(L(f"{what} đã mất -> loại khỏi danh sách.", f"{what} is gone -> removed from the list."))
        return True

    def _next_verify(self, relevant):
        if not self.cfg["label_check"]:
            return None
        now, shown = time.time(), 0
        for key, wanted, _n in relevant:
            rows = []
            for b in self.feed.read(key, wanted, float("inf")):
                near = self._nearest(b)
                if near:
                    rows.append((near[0], b, near[1]))
            for _d, b, r in sorted(rows, key=lambda x: x[0]):
                if shown >= VERIFY_TOP:
                    return None
                shown += 1
                if now - self.verified.get(b.xy, 0.0) > VERIFY_TTL and r.client.has_label(b):
                    return r, b
        return None

    def _hunt(self, r, boss, army, note=""):
        if not r.client.refresh_window():
            r.log.warning(L("Mất cửa sổ game -> tìm lại sau.", "Game window lost -> will look again later."))
            r.client = None
            return False
        status = r.client.read_march_status()
        if status and status[0] >= status[1]:
            r.set_status(L(f"đủ đường hành quân {status[0]}/{status[1]}, chờ", f"all march slots used {status[0]}/{status[1]}, waiting"))
            r.retry_at = time.time() + IDLE_SLEEP
            return True
        attempt = r.boss_fails.get(boss.xy, 0) + 1
        where = L(f" (cách thành {distance(r.acc.city, boss.xy):.0f} ô)", f" ({distance(r.acc.city, boss.xy):.0f} tiles from the city)") \
            if r.acc.city else ""
        r.set_status(L(f"đánh {boss.label} (đạo {army})", f"attacking {boss.label} (army {army})"))
        r.log.info(f"--- {boss.label} X:{boss.x} Y:{boss.y}{where} -> " + L(f"đạo quân {army}", f"army {army}")
                   + (f" ({note})" if note else "")
                   + (L(f" (lần thử {attempt}/{MAX_BOSS_ATTEMPTS})", f" (try {attempt}/{MAX_BOSS_ATTEMPTS})") if attempt > 1 else "") + " ---")
        result = r.client.hunt(boss, army)

        if result in (SENT, GONE):
            self.history.add(boss.x, boss.y)
            r.boss_fails.pop(boss.xy, None)
            if result == SENT:
                self.sent += 1
                self.killed[f"{boss.category} {boss.level}"] += 1
                r.fail_streak = 0
                r.client.mark_sent(army)
                r.set_status(L(f"đã xuất quân đánh {boss.label} (đạo {army})", f"marched at {boss.label} (army {army})"))
                try:
                    self.store.stats.add(r.acc.name, boss, army)
                except Exception as e:
                    r.log.warning(L("Không ghi được thống kê: ", "Could not save stats: ") + str(e))
                r.client.after_march()
                return True
            r.log.info(L(f"{boss.label} không còn ở X:{boss.x} Y:{boss.y} -> bỏ qua.", f"{boss.label} is no longer at X:{boss.x} Y:{boss.y} -> skipped."))
            r.client.back_to_map()
            if r.client.gone_reason == "no_attack":
                r.fail_streak += 1
                self._pause_if_failing(r, L("boss liền không thấy nút Tấn công (Step7)", "bosses in a row without an Attack button (Step7)"))
            else:
                r.fail_streak = 0
            return True

        if result == BUSY:
            r.client.army_busy_until[army] = time.time() + ARMY_BUSY_RETRY
            r.log.info(L(f"Đạo {army} chưa về -> thử lại sau {ARMY_BUSY_RETRY}s.", f"Army {army} not back -> retry in {ARMY_BUSY_RETRY}s."))
            r.client.back_to_map()
            return True

        r.boss_fails[boss.xy] = attempt
        r.fail_streak += 1
        step = r.client.failed_step
        if attempt < MAX_BOSS_ATTEMPTS:
            r.log.warning(L(f"Lỗi ở bước: {step} -> về bản đồ, đánh lại từ đầu.", f"Step failed: {step} -> back to the map, retry from the start."))
        else:
            r.log.warning(L(f"Lỗi ở bước: {step} ({attempt} lần) -> tạm bỏ qua {boss.label} {self.cfg['hunted_minutes']} phút (không ghi đã đánh).",
                            f"Step failed: {step} ({attempt} times) -> skipping {boss.label} for {self.cfg['hunted_minutes']} min (not marked as hunted)."))
            r.given_up[boss.xy] = time.time()
            r.boss_fails.pop(boss.xy, None)
        r.client.back_to_map()
        self._pause_if_failing(r, L("lần lỗi liên tiếp (game có đang ở bản đồ thế giới?)", "failures in a row (is the game on the world map?)"))
        return True

    @staticmethod
    def _pause_if_failing(r, what):
        if r.fail_streak >= MAX_FAIL_STREAK:
            r.fail_streak = 0
            r.retry_at = time.time() + PAUSE_SECONDS
            r.set_status(f"{MAX_FAIL_STREAK} {what} -> " + L(f"nghỉ {PAUSE_SECONDS}s", f"pausing {PAUSE_SECONDS}s"), logging.WARNING)

    # ------------------------------------------------------------------ xem trước (không click)
    def preview(self):
        """Kế hoạch: từng bậc ưu tiên, mỗi boss -> tài khoản gần nhất đánh được. Trả về chữ."""
        steps = self.tier_steps()
        if not steps:
            return L("Chưa chọn boss cho đạo quân nào (tab Tài khoản).", "No boss chosen for any army (Accounts tab).")
        lines, total = [], 0
        for key, wanted, note in steps:
            rows = []
            for b in self.feed.read(key, wanted, TIER_MAX_AGE):
                near = self._nearest(b, self.runners)
                if near:
                    rows.append((near[0], b, near[1]))
            if not rows:
                continue
            total += len(rows)
            rows.sort(key=lambda x: x[0])
            lines.append(f"\n{note}: {len(rows)} boss")
            for d, b, r in rows[:PREVIEW_ROWS]:
                gap = L(f"cách {d:.0f}", f"{d:.0f} away") if d != float("inf") else L("chưa có tọa độ thành", "city unknown")
                lines.append(f"  X:{b.x} Y:{b.y} | {b.label} -> {r.acc.name} ({gap}, "
                             + L("đạo ", "army ") + ",".join(map(str, r.acc.armies_for(b))) + ")")
            if len(rows) > PREVIEW_ROWS:
                lines.append(L(f"  … và {len(rows) - PREVIEW_ROWS} boss nữa", f"  … and {len(rows) - PREVIEW_ROWS} more"))
        head = L(f"KẾ HOẠCH (không click): {total} boss có tài khoản đánh được",
                 f"PLAN (no clicks): {total} bosses some account can hit")
        if not lines:
            return head + "\n" + L("(không có boss nào hợp - thêm tọa độ / chọn boss cho đạo quân)",
                                   "(no matching boss - add coordinates / choose bosses for the armies)")
        return head + "\n" + "\n".join(lines)
