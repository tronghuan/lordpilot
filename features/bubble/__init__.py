"""
Theo dõi bong bóng (Thỏa thuận Đình chiến) trên MỌI cửa sổ game đang mở.

  - Icon con chim cạnh icon buff (dưới avatar): 8 giờ (nền tím), 1 ngày (cam), 3 ngày (vàng).
    3 icon cùng hình (khớp chéo 0.93-0.99) -> tìm "con chim" bằng hình, phân loại bằng MÀU (Lab).
  - Kiểm tra định kỳ KHÔNG dùng chuột: chụp ngầm cửa sổ, icon còn không.
    Thấy icon buff (đang ở màn hình chính) mà không có con chim -> KHÔNG CÓ BÓNG.
  - Đọc thời gian còn lại (có bấm chuột, ít khi): bấm con chim (không có thì bấm icon buff) -> bảng
    chi tiết -> OCR "23:58:57" / "2d 23:59:59" -> bấm Back. Chỉ đọc khi chưa biết giờ, icon đổi loại,
    đã qua giờ hết mà icon vẫn còn, trước mỗi lần nhắc, hoặc người dùng bấm "Đọc lại".
    Đang có bot khác dùng chuột -> hoãn đọc, vẫn kiểm tra ngầm.
  - Cảnh báo (âm thanh + Telegram): còn < N giờ, bóng 8 giờ (luôn cảnh báo), không có bóng,
    bóng mất trước giờ hết (có thể bị phá bóng). Nhắc lại mỗi M phút tới khi thay bóng.
  - Tự mở game để kiểm tra (tùy chọn): tài khoản ở "Mở game nhiều tài khoản" mà game đang tắt -> tới hạn
    thì mở (tối đa N game cùng lúc), chờ vào màn hình chính (đóng quảng cáo như Quà VIP), đọc giờ, TẮT game.
    Tới hạn = 6 giờ sau lần kiểm tra gần nhất (mở tay hay tự mở đều tính), lúc bắt đầu vào ngưỡng cảnh báo,
    ngay sau giờ hết; nút "Kiểm tra ngay" (tất cả / từng game) làm lúc nào cũng được, đếm lại 6 giờ từ đó.
    Game đang mở sẵn (người dùng / bot khác) -> chỉ kiểm tra, không tắt.
Giờ hết bóng lưu ở DATA/bubble/state.json theo user Windows -> app tắt mở lại vẫn đếm tiếp.
"""

import json
import logging
import math
import os
import re
import threading
import time

import cv2
import numpy as np

from core import capture, input as inp, jobs, notify, ocr, paths, windows
from core import settings as settings_mod
from core.i18n import L
from features.common import Session, Stopped, Tagged, WindowGone, game_label

log = logging.getLogger("bubble")
FEATURE = "bubble"
JOB_NAME = "bubble"
DEFAULTS = {"warn_hours": 12, "check_min": 2, "remind_min": 30, "auto_start": False,
            "auto_open": False, "every_h": 6, "max_games": 1, "accounts": {}}     # accounts: user thường -> tự mở?
STATE_FILE = os.path.join(paths.DATA_DIR, "bubble", "state.json")

KINDS = ("8hours", "1day", "3days")
ICON_T, BUFF_T, NOBUB_T, BACK_T = 0.85, 0.80, 0.80, 0.80
# bảng chi tiết khác nhau theo cỡ cửa sổ (chữ xuống dòng, thanh tiến độ, nút "Tăng lực Thành")
# -> không so ảnh mẫu, đọc chữ vùng dưới icon: thấy giờ / chữ "Thỏa thuận Đình chiến" = bảng đang mở
PANEL_WORDS = ("thoa thuan", "dinh chien", "truce")
# chữ trên các nút luôn có ở màn hình chính (bỏ dấu, bỏ cách) - dùng khi icon buff không khớp (mỗi tài khoản 1 kiểu buff)
EXIT_WORDS = ("thoat", "exit", "quit")       # hộp thoại thoát game (ESC ở màn hình chính không có popup)
ESC_AFTER = 25               # game load quá bấy nhiêu giây mà chưa thấy màn hình chính -> thử ESC (popup che)
MAX_ESC = 4
MAIN_WORDS = ("nhiem", "ienminh", "alliance", "quest", "mail")    # OCR hay mất chữ: "Nhiem", "ienminh"
READ_TIMEOUT = 4
LOAD_TIMEOUT = 150           # tự mở game: chờ vào màn hình chính tối đa
LAUNCH_GAP = 3               # giây giữa 2 lần mở game
RETRY_MIN = 30               # tự mở lỗi -> thử lại sau
TIME_RE = re.compile(r"(?:(\d+)\s*[dDnN][^\d:]*?\s*)?(\d{1,2})\s*[:：]\s*(\d{2})(?:\s*[:：]\s*(\d{2}))?")

current = None
_force_read = threading.Event()
_forced = set()              # user (chữ thường) cần kiểm tra ngay; "*" = tất cả
_lock = threading.Lock()
_ref_hue = {}


# ======================================================================== cấu hình / trạng thái
def cfg(ctx):
    return settings_mod.feature(ctx.settings, FEATURE, DEFAULTS)


def running():
    return bool(jobs.running(JOB_NAME))


def start(ctx):
    global current
    if running():
        return None
    current = BubbleBot(ctx)
    return jobs.start(JOB_NAME, current.run)


def stop():
    for j in jobs.running(JOB_NAME):
        j.stop()


def check_now(user=None):
    """Nút "Kiểm tra ngay": game đang mở -> đọc lại giờ; game tắt -> tự mở kiểm tra (đếm lại 6 giờ từ đó)."""
    _forced.add((user or "*").lower())
    _force_read.set()


def next_due(e, every_h, warn_hours):
    """Lúc cần kiểm tra lại 1 game (giây epoch): 6 giờ sau lần gần nhất, lúc vào ngưỡng cảnh báo, ngay sau giờ hết."""
    last = e.get("checked", 0)
    due = last + every_h * 3600
    exp = e.get("expires") if e.get("state") == "on" else None
    if exp:
        warn_at = exp - warn_hours * 3600
        if warn_at > last:
            due = min(due, warn_at)
        if exp + 60 > last:
            due = min(due, exp + 60)
    return due


def find_entry(state, user):
    """Khóa trong state của user (không phân biệt hoa thường)."""
    low = user.lower()
    return next((k for k in state if k.lower() == low), user)


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_FILE)


def parse_time(text):
    """"23:58:57" / "2d 23:59:59" -> số giây, None nếu không đọc được."""
    m = TIME_RE.search(text.replace(" ", " "))
    if not m:
        return None
    d, h, mi, s = (int(v) if v else 0 for v in m.groups())
    if mi > 59 or s > 59:
        return None
    return ((d * 24 + h) * 60 + mi) * 60 + s


def fmt_left(seconds):
    """Thời gian còn lại dạng "1 ngày 04:12:33"."""
    seconds = max(0, int(seconds))
    d, rest = divmod(seconds, 86400)
    h, rest = divmod(rest, 3600)
    m, s = divmod(rest, 60)
    hms = f"{h:02d}:{m:02d}:{s:02d}"
    return (L(f"{d} ngày ", f"{d}d ") + hms) if d else hms


def kind_name(kind):
    return {"8hours": L("8 giờ", "8 hours"), "1day": L("1 ngày", "1 day"), "3days": L("3 ngày", "3 days")}.get(kind, "?")


def level(entry, warn_hours, now=None):
    """Mức của 1 game: ok / warn (sắp hết hoặc bóng 8 giờ) / none (không có bóng) / unknown."""
    now = now or time.time()
    st = entry.get("state")
    if st == "none":
        return "none"
    if st != "on":
        return "unknown"
    exp = entry.get("expires")
    if exp and exp <= now:
        return "none"
    if entry.get("kind") == "8hours" or (exp and exp - now < warn_hours * 3600):
        return "warn"
    return "ok" if exp else "unknown"


def summary_lines(ctx):
    """Dòng tóm tắt mỗi game (cho Telegram /status)."""
    c, out, now = cfg(ctx), [], time.time()
    for user, e in sorted(load_state().items()):
        lv = level(e, c["warn_hours"], now)
        icon = {"ok": "🟢", "warn": "🟡", "none": "🔴"}.get(lv, "⚪")
        if lv == "none":
            text = L("KHÔNG CÓ BÓNG", "NO TRUCE")
        elif e.get("expires"):
            text = f"{kind_name(e.get('kind'))} — {L('còn', 'left')} {fmt_left(e['expires'] - now)}"
        else:
            text = L("chưa đọc được giờ", "time not read yet")
        out.append(f"{icon} {user}: {text}")
    return out


# ======================================================================== nhận diện
def hue(img):
    """
    Góc màu (độ, mặt phẳng a-b của Lab) của nửa số điểm đậm màu nhất trong icon. Không đổi khi màn bị
    làm tối (bảng chi tiết mở) hay icon to / nhỏ theo cỡ cửa sổ. Đo: 8 giờ -37, 1 ngày 65, 3 ngày 89.
    """
    lab = cv2.cvtColor(cv2.resize(img, (34, 34), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2LAB)
    lab = lab.reshape(-1, 3).astype(float)
    a, b = lab[:, 1] - 128, lab[:, 2] - 128
    keep = np.hypot(a, b) >= np.percentile(np.hypot(a, b), 50)
    return math.degrees(math.atan2(b[keep].mean(), a[keep].mean()))


def classify(ctx, crop):
    """Loại bóng theo góc màu của vùng icon: (loại, lệch góc so với ảnh mẫu)."""
    if not _ref_hue:
        for k in KINDS:
            imgs = ctx.vision.images(FEATURE, k)
            if imgs:
                _ref_hue[k] = hue(imgs[0][0])
    h = hue(crop)
    diff = {k: abs((v - h + 180) % 360 - 180) for k, v in _ref_hue.items()}
    kind = min(diff, key=diff.get)
    return kind, diff[kind]


class Watch(Session):
    """1 cửa sổ game: tìm icon, đọc giờ."""

    def park_mouse(self):
        """
        Chuột đang ở trong vùng chơi (vd còn ở chỗ icon bóng của game trước, các game mở cùng 1 chỗ) -> đưa lên
        thanh tiêu đề cửa sổ, để icon không bị hiệu ứng rê chuột làm đổi hình.
        """
        try:
            x, y = inp.cursor()
            if inp.inside(self.gw, x, y):
                inp.move(self.gw.left + self.gw.width // 2, max(0, self.gw.top - 12))
                time.sleep(0.2)
        except Exception:
            pass

    parking = False          # True: game do bot tự mở, hoặc bot vừa bấm chuột -> được dời chuột khỏi vùng chơi

    def shot(self):
        if self.parking:
            self.park_mouse()
        return super().shot()

    def click(self, pos, what, wait=0.8):
        super().click(pos, what, wait)
        self.parking = True

    def dismiss(self, ads, screen):
        """Popup có nút đóng (Close / Back của Quà VIP, back.png) -> bấm. True nếu đã bấm."""
        if ads.close_popup(screen):
            return True
        m, _b, _s = self.match("back", BACK_T, screen)
        if m:
            self.click(self.vision.to_screen(self.gw, m), L("nút Quay lại (popup)", "Back button (popup)"), wait=1.2)
            return True
        return False

    def esc(self):
        """
        ESC để thoát popup không có nút đóng. Không có popup thì ESC mở hộp thoại thoát game -> thấy chữ
        "thoát / exit" ở giữa màn hình thì ESC lần nữa đóng nó. Trả về False nếu thực ra không có popup.
        """
        self.press("esc", L("thoát popup", "close the popup"), wait=1.5)
        screen = self.shot()
        H, W = screen.shape[:2]
        text = ocr.norm(" ".join(t for t, _p, _c in ocr.read(screen[int(0.25 * H):int(0.75 * H), int(0.25 * W):int(0.75 * W)])))
        if any(w in text for w in EXIT_WORDS):
            self.press("esc", L("đóng hộp thoại thoát game", "close the exit dialog"), wait=1.2)
            return False
        return True

    def find_bird(self, screen):
        """(loại, Match) của icon con chim, (None, None) nếu không có."""
        best = None
        for k in KINDS:
            m = self.vision.find(self.gw, screen, FEATURE, k, ICON_T)
            if m and m.score >= ICON_T and (best is None or m.score > best.score):
                best = m
        if best is None:
            return None, None
        kind, _dist = classify(self.ctx, screen[best.y:best.y + best.h, best.x:best.x + best.w])
        return kind, best

    def on_main(self, screen):
        """Đang ở màn hình chính? Icon buff khớp, hoặc đọc được chữ nút luôn có ("Liên minh", "Nhiệm vụ"…)."""
        if self.match("buff", BUFF_T, screen)[0]:
            return True
        H, W = screen.shape[:2]
        for crop in (screen[int(0.15 * H):int(0.45 * H), 0:int(0.12 * W)],     # cột trái: "Nhiệm vụ"
                     screen[int(0.55 * H):int(0.95 * H), int(0.85 * W):W]):    # cột phải: "Liên minh", "Thư"
            text = ocr.norm(" ".join(t for t, _p, _c in ocr.read(crop))).replace(" ", "")
            if any(w in text for w in MAIN_WORDS):
                return True
        return False

    def look(self):
        """Kiểm tra ngầm: ("on", loại, Match) / ("none", None, None) / ("away", None, None)."""
        screen = self.shot()
        kind, m = self.find_bird(screen)
        if m:
            return "on", kind, m
        return ("none" if self.on_main(screen) else "away"), None, None

    def _region(self, screen, bird):
        """Vùng có bảng chi tiết: dưới icon con chim (bảng thả xuống), hoặc nửa trái màn hình (trang buff)."""
        H, W = screen.shape[:2]
        if bird is not None:
            return screen[max(0, bird.y - int(0.02 * H)):min(H, bird.y + int(0.22 * H)), 0:int(0.30 * W)]
        return screen[:, 0:int(0.7 * W)]

    def panel(self, screen, bird):
        """Đọc bảng chi tiết: (đang mở?, số giây còn lại hoặc None)."""
        texts = [t for t, _p, _c in ocr.read(self._region(screen, bird))]
        joined = " ".join(texts)
        secs = parse_time(joined)
        named = any(k in ocr.norm(joined) for k in PANEL_WORDS)
        if bird is None and not named:          # trang buff: vùng rộng, có thể dính đồng hồ sự kiện
            secs = None
        return named or secs is not None, secs, joined

    def read(self, bird):
        """
        Bấm con chim (không có thì icon buff) -> đọc bảng -> đóng bảng.
        Trả về ("on", giây còn lại) / ("none", None) / (None, None) nếu không đọc được.
        """
        if bird is not None:
            target, what = self.vision.to_screen(self.gw, bird), L("icon bóng", "truce icon")
        else:
            target, what = self.find("buff", BUFF_T), L("icon buff", "buff icon")
            if target is None:
                return None, None
        before = self.shot()
        result, opened, text, screen = (None, None), False, "", None
        for attempt in range(2):                # lần bấm đầu có thể chỉ để chọn cửa sổ -> bấm lại 1 lần
            self.click(target, what + (L(" (lần 2)", " (again)") if attempt else ""), wait=1.2)
            end = time.time() + READ_TIMEOUT
            while time.time() < end:
                screen = self.shot()
                if self.match("no-bubble", NOBUB_T, screen)[0]:
                    opened, result = True, ("none", None)
                    break
                opened, secs, text = self.panel(screen, bird)
                if secs is not None:
                    result = ("on", secs)
                    break
                self.sleep(0.5)
            if opened:
                break
        if not opened:
            self.log.warning(L("Bấm rồi mà không thấy bảng chi tiết bóng.", "Clicked but no truce details appeared."))
            self.save_debug("no_detail", screen)
            return result
        if result[0] is None:
            self.log.warning(L(f"Bảng chi tiết mở nhưng đọc không ra giờ: {text!r}", f"Details open but no time found: {text!r}"))
            self.save_debug("no_time", screen)
        self.close(target, before)
        return result

    @staticmethod
    def same_view(a, b):
        """Màn hình đã về như trước khi bấm? (bảng chi tiết làm tối cả màn hình -> khác rất rõ)."""
        if a is None or b is None or a.shape != b.shape:
            return False
        sa = cv2.resize(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), (320, 180))
        sb = cv2.resize(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), (320, 180))
        return float(cv2.absdiff(sa, sb).mean()) < 12

    def close(self, target, before):
        """Đóng bảng: nút Back -> ESC -> bấm lại icon; sau mỗi bước so với ảnh trước khi bấm (không đọc chữ lại)."""
        for step in ("back", "esc", "icon"):
            screen = self.shot()
            if self.same_view(screen, before):
                return True
            if step == "back":
                m, _b, _s = self.match("back", BACK_T, screen)
                if m:
                    self.click(self.vision.to_screen(self.gw, m), L("nút Quay lại", "Back button"), wait=1.0)
            elif step == "esc":
                self.press("esc", L("đóng bảng chi tiết", "close the details"))
            else:
                self.click(target, L("icon (đóng bảng)", "icon (close the details)"), wait=1.0)
        screen = self.shot()
        if not self.same_view(screen, before):
            self.log.warning(L("Màn hình chưa về như trước khi bấm - có thể bảng chi tiết chưa đóng.",
                               "The screen is not back to how it was - the details may still be open."))
            self.save_debug("not_closed", screen)
            return False
        return True


# ======================================================================== bot
class BubbleBot:
    def __init__(self, ctx):
        self.ctx = ctx
        self.cfg = cfg(ctx)
        self.state = load_state()
        self.job = None
        self.notes = {}          # user -> ghi chú ngắn đang hiện (vd "chờ bot khác nhả chuột")
        self.misses = {}         # user -> số lần liền không thấy icon
        self.opening = set()     # user (chữ thường) đang được tự mở để kiểm tra

    def snapshot(self):
        return dict(self.notes)

    def _save(self):
        with _lock:
            save_state(self.state)

    def entry(self, user):
        return self.state.setdefault(find_entry(self.state, user), {})

    def alert(self, user, kind, text, s=None):
        """Gửi cảnh báo (âm thanh + Telegram), nhắc lại tối đa mỗi remind_min phút cho cùng 1 loại."""
        e = self.entry(user)
        last = e.get("alerted", {})
        now = time.time()
        if now - last.get(kind, 0) < self.cfg["remind_min"] * 60:
            return
        last[kind] = now
        e["alerted"] = last
        (s.log if s else log).warning(text)
        photo = None
        if kind in ("none", "lost") and s is not None:
            try:
                photo = capture.save_shot(s.shot(), f"bubble_{user}")
            except (Stopped, WindowGone):
                raise
            except Exception:
                photo = None
        notify.send(self.ctx.settings, text, photo, sound="alert")
        self._save()

    def warn_text(self, user, e):
        left = fmt_left(e["expires"] - time.time()) if e.get("expires") else L("chưa đọc được giờ", "time not read")
        if e.get("kind") == "8hours":
            return "⚠️ " + L(f"{user}: đang dùng bóng 8 giờ (còn {left}) - nên thay bóng dài hơn.",
                            f"{user}: 8-hour truce in use ({left} left) - consider a longer one.")
        return "⚠️ " + L(f"{user}: bóng {kind_name(e.get('kind'))} còn {left} (< {self.cfg['warn_hours']} giờ) - thay bóng mới!",
                        f"{user}: {kind_name(e.get('kind'))} truce has {left} left (< {self.cfg['warn_hours']} h) - renew it!")

    def _mouse_free(self):
        return jobs.mouse_conflict(JOB_NAME) is None

    def retry_later(self, user):
        """Tự mở lỗi -> thử lại sau RETRY_MIN phút (không mở lại liên tục mỗi lượt)."""
        e = self.entry(user)
        e["retry_at"] = time.time() + RETRY_MIN * 60
        self._save()

    @staticmethod
    def _forced(user):
        return "*" in _forced or user.lower() in _forced

    # ------------------------------------------------------------------ 1 cửa sổ đang mở
    def visit(self, gw, force, own=False):
        """Kiểm tra 1 cửa sổ game. True nếu đã kiểm tra được. own: game do bot tự mở (được dời chuột)."""
        user = game_label(gw)
        s = Watch(self.ctx, FEATURE, gw, self.job, log)
        s.parking = own
        e = self.entry(user)
        now = time.time()
        seen, kind, bird = s.look()
        if seen == "away":
            self.notes[user] = L("game không ở màn hình chính -> chưa kiểm tra được", "game not on the main screen -> not checked")
            return False
        if seen == "none":
            self.misses[user] = self.misses.get(user, 0) + 1
            if self.misses[user] < 2:          # nhìn lại sau vài giây cho chắc (icon có thể nhấp nháy)
                s.sleep(3)
                seen, kind, bird = s.look()
            if seen == "none" and (force or e.get("state") != "none") and self._mouse_free():
                # lần đầu thấy mất icon: bấm icon buff xem bảng cho chắc (tránh báo nhầm khi icon không nhận ra)
                st, secs = s.read(None)
                if st == "on":
                    s.log.warning(L("Không nhận ra icon bóng nhưng bảng chi tiết có giờ -> vẫn có bóng (nên chụp lại ảnh icon).",
                                    "Truce icon not recognised but the details show a time -> truce is on (recapture the icon image)."))
                    e.update(state="on", expires=time.time() + secs, read_at=time.time(), seen=now, checked=now)
                    self.notes[user] = L("không nhận ra icon - chụp lại ảnh mẫu", "icon not recognised - recapture the template")
                    self._save()
                    return True
            if seen == "none":
                was_on = e.get("state") == "on" and e.get("expires", 0) > now + 60
                left = e.get("expires", 0) - now
                e.update(state="none", kind=None, seen=now, checked=now)
                self.notes[user] = ""
                self._save()
                if was_on:
                    self.alert(user, "lost", "🚨 " + L(f"{user}: BÓNG BIẾN MẤT trước giờ hết (lẽ ra còn {fmt_left(left)}) - có thể đã bị phá bóng!",
                                                     f"{user}: TRUCE GONE before it should end ({fmt_left(left)} left) - it may have been broken!"), s)
                else:
                    self.alert(user, "none", "🚨 " + L(f"{user}: KHÔNG CÓ BÓNG - thành có thể bị đánh!",
                                                     f"{user}: NO TRUCE - the city can be attacked!"), s)
                return True
            if seen == "away":
                return False
        self.misses[user] = 0
        # có bóng: cần đọc giờ không?
        need = (force or e.get("state") != "on" or not e.get("expires") or e.get("kind") != kind
                or e["expires"] <= now)
        lv = level({**e, "state": "on", "kind": kind}, self.cfg["warn_hours"], now)
        remind_due = lv == "warn" and now - e.get("alerted", {}).get("warn", 0) >= self.cfg["remind_min"] * 60
        if remind_due and now - e.get("read_at", 0) > 300:
            need = True                         # đọc lại trước khi nhắc (có thể vừa thay bóng)
        if e.get("kind") != kind and e.get("kind"):
            s.log.info(L(f"Icon đổi từ bóng {kind_name(e['kind'])} sang {kind_name(kind)}.",
                         f"Icon changed from {kind_name(e['kind'])} to {kind_name(kind)}."))
        e.update(state="on", kind=kind, seen=now, checked=now)
        if need:
            if not self._mouse_free():
                self.notes[user] = L(f"chờ bot {jobs.mouse_conflict(JOB_NAME)} xong để bấm đọc giờ",
                                     f"waiting for {jobs.mouse_conflict(JOB_NAME)} to finish before reading the time")
            else:
                st, secs = s.read(bird)
                if st == "on":
                    e.update(expires=time.time() + secs, read_at=time.time())
                    e.get("alerted", {}).pop("none", None)
                    e.get("alerted", {}).pop("lost", None)
                    s.log.info(L(f"Bóng {kind_name(kind)}: còn {fmt_left(secs)}.", f"{kind_name(kind)} truce: {fmt_left(secs)} left."))
                    self.notes[user] = ""
                elif st == "none":
                    e.update(state="none", kind=None, expires=None, read_at=time.time())
                    self.notes[user] = ""
                    self._save()
                    self.alert(user, "none", "🚨 " + L(f"{user}: KHÔNG CÓ BÓNG - thành có thể bị đánh!",
                                                     f"{user}: NO TRUCE - the city can be attacked!"), s)
                    return True
                else:
                    self.notes[user] = L("chưa đọc được giờ (xem log)", "could not read the time (see log)")
        self._save()
        lv = level(e, self.cfg["warn_hours"])
        if lv == "warn":
            self.alert(user, "warn", self.warn_text(user, e), s)
        elif lv == "ok":
            e.get("alerted", {}).pop("warn", None)
            self._save()
        return True

    # ------------------------------------------------------------------ game đang tắt
    def remind_offline(self, open_users):
        """Game đang tắt: vẫn nhắc theo giờ đã biết (sắp hết / đã hết giờ / không có bóng)."""
        now = time.time()
        for user, e in list(self.state.items()):
            if user.lower() in open_users or user.lower() in self.opening:
                continue
            lv = level(e, self.cfg["warn_hours"], now)
            if lv == "warn" and e.get("expires"):
                self.alert(user, "warn", self.warn_text(user, e))
            elif lv == "none":
                if e.get("state") == "on":
                    text = L(f"{user}: bóng ĐÃ HẾT GIỜ - thành có thể bị đánh!", f"{user}: the truce has ENDED - the city can be attacked!")
                else:
                    text = L(f"{user}: KHÔNG CÓ BÓNG - thành có thể bị đánh!", f"{user}: NO TRUCE - the city can be attacked!")
                self.alert(user, "none", "🚨 " + text)

    def due_accounts(self, open_users):
        """Tài khoản (dòng ở Mở game nhiều tài khoản) đang tắt game và tới hạn kiểm tra."""
        import features.launcher as lc
        out, now = [], time.time()
        for acc in lc.all_rows(self.ctx):
            user = acc["user"] or windows.current_user()
            picked = self.cfg["accounts"].get(user.lower(), True) or user.lower() in _forced   # bấm Kiểm tra đúng dòng đó
            if user.lower() in open_users or not picked:
                continue
            if not (lc.is_me(acc["user"]) or acc.get("pw")):
                continue
            e = self.state.get(find_entry(self.state, user), {})
            due = now >= max(next_due(e, self.cfg["every_h"], self.cfg["warn_hours"]), e.get("retry_at", 0))
            if self._forced(user) or (self.cfg["auto_open"] and due):
                out.append(acc)
        return out

    def wait_main(self, user, gw):
        """
        Game vừa mở: chờ vào màn hình chính (thấy icon buff, không còn quảng cáo).
        Game hay đổi cửa sổ (màn chờ -> game) -> cửa sổ cũ mất thì tìm cửa sổ mới của user, phóng to, chờ tiếp.
        Trả về cửa sổ (có thể là cửa sổ mới) hoặc None.
        """
        from features.daily_vip import Claimer
        tag = Tagged(log, user)
        end = time.time() + LOAD_TIMEOUT
        next_log, best, screen, saved = time.time() + 20, 0.0, None, False
        escs, last_esc, no_popup = 0, 0.0, False
        s = ads = None
        while time.time() < end:
            if s is None or s.gw.hwnd != gw.hwnd:
                s = Watch(self.ctx, FEATURE, gw, self.job, log)
                s.parking = True
                ads = Claimer(self.ctx, "daily_vip", gw, self.job, log)
            try:
                screen = s.shot()
            except WindowGone:
                s.check()
                new = windows.find_window_of_user(user)
                if new is None or new.hwnd == gw.hwnd:
                    s.sleep(2)
                    continue
                tag.info(L(f"Game đổi cửa sổ ({gw.width}x{gw.height} -> {new.width}x{new.height}) -> theo cửa sổ mới.",
                           f"The game switched windows ({gw.width}x{gw.height} -> {new.width}x{new.height}) -> following it."))
                if windows.on_window_ready is not None:
                    try:
                        windows.on_window_ready(new)
                    except Exception:
                        pass
                gw = windows.refresh(new) or new
                continue
            if s.dismiss(ads, screen):
                continue
            score = s.match("buff", BUFF_T, screen)[1]
            best = max(best, score)
            if s.find_bird(screen)[1] is not None:
                s.sleep(2)                      # quảng cáo hay hiện ngay sau khi vào
                if not s.dismiss(ads, s.shot()):
                    return s.gw
                continue
            loaded = time.time() - (end - LOAD_TIMEOUT)
            if s.on_main(screen):
                # màn hình chính mà không thấy icon bóng: popup che, hoặc thật sự không có bóng -> thử ESC
                if escs < MAX_ESC and not no_popup:
                    escs += 1
                    no_popup = not s.esc()
                    continue
                return s.gw
            if loaded > ESC_AFTER and escs < MAX_ESC and not no_popup and time.time() - last_esc > 8:
                escs, last_esc = escs + 1, time.time()       # popup không có nút đóng che màn hình
                no_popup = not s.esc()
                continue
            if not saved and time.time() - (end - LOAD_TIMEOUT) > 30:
                saved = True                    # ảnh để xem vì sao chưa nhận ra màn hình chính
                s.save_debug("waiting_main", screen)
            self.notes[user] = L(f"đang chờ game load ({int(time.time() - end + LOAD_TIMEOUT)}s)…",
                                 f"waiting for the game to load ({int(time.time() - end + LOAD_TIMEOUT)}s)…")
            if time.time() >= next_log:
                next_log = time.time() + 20
                tag.info(L(f"Đang chờ game vào màn hình chính… (cửa sổ {s.gw.width}x{s.gw.height}, icon buff khớp cao nhất {best:.2f})",
                           f"Waiting for the main screen… (window {s.gw.width}x{s.gw.height}, best buff match {best:.2f})"))
            s.sleep(2)
        tag.warning(L(f"Hết {LOAD_TIMEOUT}s mà game chưa vào màn hình chính (icon buff khớp cao nhất {best:.2f}).",
                      f"No main screen after {LOAD_TIMEOUT}s (best buff match {best:.2f})."))
        if s is not None and screen is not None:
            s.save_debug("not_main", screen)
        return None

    def check_opened(self, acc):
        """Game vừa được tự mở: chờ cửa sổ + màn hình chính, kiểm tra (đọc giờ), tắt game."""
        user = acc["user"] or windows.current_user()
        tag = Tagged(log, user)
        self.notes[user] = L("đang mở game để kiểm tra…", "opening the game to check…")
        gw = windows.wait_window_of_user(user, 120, 5, lambda: self.job.stopped)
        if gw is None:
            if not self.job.stopped:
                tag.warning(L("Không thấy cửa sổ game sau 120 giây.", "No game window after 120 s."))
                self.notes[user] = L("tự mở: không thấy cửa sổ game", "auto-open: no game window")
                self.retry_later(user)
            return
        tag.info(L(f"Thấy cửa sổ game {gw.width}x{gw.height}, chờ vào màn hình chính…",
                   f"Game window {gw.width}x{gw.height} found, waiting for the main screen…"))
        try:
            main = self.wait_main(user, gw)
            if main is not None:
                gw = main
                self.notes[user] = L("đang đọc giờ bóng…", "reading the truce time…")
                if self.visit(gw, True, own=True):
                    self.notes[user] = ""
                else:
                    tag.warning(L("Vào game rồi nhưng không thấy icon buff -> chưa kiểm tra được.",
                                  "In game but no buff icon -> not checked."))
                    self.retry_later(user)
            else:
                self.notes[user] = L("tự mở: không vào được màn hình chính", "auto-open: main screen not reached")
                self.retry_later(user)
        except WindowGone:
            tag.warning(L("Cửa sổ game bị đóng giữa chừng.", "The game window closed midway."))
            self.notes[user] = L("cửa sổ game bị đóng", "game window closed")
            self.retry_later(user)
        finally:
            tag.info(L("Kiểm tra xong -> tắt game.", "Check done -> closing the game."))
            gone = windows.find_window_of_user(user)
            try:
                windows.close_game(gone or gw)
            except Exception as e:
                tag.warning(f"close: {e}")

    def auto_round(self, open_users):
        """Tự mở các game tới hạn (tối đa max_games cùng lúc), kiểm tra, tắt. Trả về số game đã kiểm tra."""
        import features.launcher as lc
        from features.daily_vip import keep_awake, screen_locked
        todo = self.due_accounts(open_users)
        if not todo:
            return 0
        other = jobs.mouse_conflict(JOB_NAME)
        if other:
            for a in todo:
                self.notes[a["user"] or windows.current_user()] = L(f"tới hạn kiểm tra - chờ bot {other} xong",
                                                                     f"check due - waiting for {other}")
            return 0
        if screen_locked():
            log.warning(L("Màn hình Windows đang KHÓA -> chưa tự mở game kiểm tra được.",
                          "Windows is LOCKED -> cannot auto-open games to check."))
            return 0
        inst = self.ctx.install or self.ctx.refresh_install()
        if not inst:
            log.warning(L("Không tìm thấy game để tự mở.", "Game not found, cannot auto-open."))
            return 0
        n_max = max(1, int(self.cfg["max_games"]))
        log.info(L(f"Tự mở {len(todo)} game để kiểm tra bóng (tối đa {n_max} game cùng lúc): ",
                   f"Auto-opening {len(todo)} games to check the truce (max {n_max} at once): ")
                 + ", ".join(a["user"] or windows.current_user() for a in todo))
        queue, active, checked = list(todo), [], 0
        for a in todo:
            self.notes[a["user"] or windows.current_user()] = L("chờ tới lượt kiểm tra…", "waiting for its turn…")
        keep_awake(True)
        try:
            while (queue or active) and not self.job.stopped:
                while queue and len(active) < n_max and not self.job.stopped:
                    acc = queue.pop(0)
                    user = acc["user"] or windows.current_user()
                    _forced.discard(user.lower())
                    try:
                        pid = lc.launch(inst, acc)
                    except OSError as e:
                        msg = L("sai user Windows hoặc mật khẩu", "wrong Windows user or password") \
                            if e.args and e.args[0] == 1326 else str(e)
                        Tagged(log, user).warning(L("Không mở được game: ", "Could not open the game: ") + msg)
                        self.notes[user] = L("tự mở lỗi: ", "auto-open failed: ") + msg
                        self.retry_later(user)
                        continue
                    Tagged(log, user).info(L(f"Đã mở game (PID {pid}).", f"Game opened (PID {pid})."))
                    self.notes[user] = L("đã mở game, chờ cửa sổ…", "game opened, waiting for the window…")
                    self.opening.add(user.lower())
                    active.append(acc)
                    if queue and len(active) < n_max:
                        self.job.wait(LAUNCH_GAP)
                if not active:
                    break
                acc = active.pop(0)
                try:
                    self.check_opened(acc)
                    checked += 1
                finally:
                    self.opening.discard((acc["user"] or windows.current_user()).lower())
        finally:
            for acc in active:                  # bị dừng giữa chừng: tắt các game đã tự mở
                user = acc["user"] or windows.current_user()
                gw = windows.find_window_of_user(user)
                if gw is not None:
                    windows.close_game(gw)
                self.opening.discard(user.lower())
            keep_awake(False)
            _forced.discard("*")
        if checked:
            notify.send(self.ctx.settings, "🕊 " + L(f"Kiểm tra bóng xong {checked} game:", f"Truce check done, {checked} games:")
                        + "\n" + "\n".join(summary_lines(self.ctx)))
        return checked

    # ------------------------------------------------------------------ vòng lặp
    def run(self, job):
        self.job = job
        c = self.cfg
        extra_vi = f"; tự mở game kiểm tra mỗi {c['every_h']} giờ, tối đa {c['max_games']} game cùng lúc" if c["auto_open"] else ""
        extra_en = f"; auto-open games every {c['every_h']} h, max {c['max_games']} at once" if c["auto_open"] else ""
        log.info(L(f"THEO DÕI BÓNG - BẮT ĐẦU (cảnh báo khi còn < {c['warn_hours']} giờ, bóng 8 giờ luôn cảnh báo{extra_vi})",
                   f"TRUCE WATCH - STARTED (warn below {c['warn_hours']} h, 8-hour truces always warn{extra_en})"))
        try:
            while not job.stopped:
                _force_read.clear()
                wins = windows.find_windows()
                open_users = {game_label(gw).lower() for gw in wins}
                for gw in wins:
                    user = game_label(gw)
                    try:
                        self.visit(gw, self._forced(user))
                    except WindowGone:
                        pass
                    _forced.discard(user.lower())
                self.remind_offline(open_users)
                self.auto_round(open_users)
                _forced.discard("*")
                self._save()
                # nhanh hơn khi người dùng bấm "Kiểm tra ngay"
                end = time.time() + c["check_min"] * 60
                while time.time() < end and not _force_read.is_set():
                    if job.wait(1):
                        raise Stopped()
        except Stopped:
            pass
        finally:
            log.info(L("ĐÃ DỪNG THEO DÕI BÓNG", "TRUCE WATCH STOPPED"))
