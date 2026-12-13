"""
feed.py
=======
Gộp các nguồn tọa độ boss cho bot:
  - danh sách đã nhập (tay / file) - luôn dùng, bỏ boss quá hạn (list_max_age phút)
  - evonai.app (nếu bật) - đọc theo từng "bậc" (loại + level) vì trang chỉ liệt kê level
    đang bật trong bộ lọc; mỗi bậc nhớ kết quả, cũ hơn max_age giây thì đọc lại
  - (sau này) server VIP, tọa độ người dùng khác chia sẻ
"""

import logging
import time

from features.boss_hunt import evonai

log = logging.getLogger("boss_hunt")

FILTER_SETTLE = 2       # đổi bộ lọc evonai xong chờ trang cập nhật
TIER_WAIT = 3           # đọc 1 bậc: chờ danh sách hiện ra tối đa (bậc trống thì không có dòng nào)
FAIL_PAUSE = 15         # đọc evonai lỗi -> bấy nhiêu giây sau mới thử lại


def _wanted(b, wanted):
    levels = wanted.get(b.category)
    return levels is not None and (b.level is None or b.level in levels)


class Feed:
    def __init__(self, store):
        self.store = store
        self.cache = {}             # bậc -> (giờ đọc, [Boss]) của evonai
        self.fail_until = 0.0
        self.error = None           # lỗi evonai gần nhất (mã: no_chrome / no_tab / ...)

    @property
    def cfg(self):
        return self.store.cfg

    @property
    def live(self):
        """Có nguồn phải đọc lại định kỳ (evonai) không."""
        return bool(self.cfg["evonai"]["on"])

    def manual(self, wanted=None):
        items = self.store.bosses.valid(self.cfg["list_max_age"])
        return items if wanted is None else [b for b in items if _wanted(b, wanted)]

    def age(self, key):
        hit = self.cache.get(key)
        return time.time() - hit[0] if hit else float("inf")

    def read(self, key, wanted, max_age):
        """Boss thuộc `wanted` ({loại: [level]}) từ mọi nguồn, bỏ tọa độ trùng."""
        out = self.manual(wanted)
        if self.live:
            seen = {b.xy for b in out}
            out += [b for b in self._evonai(key, wanted, max_age) if b.xy not in seen]
        return out

    def _evonai(self, key, wanted, max_age):
        hit = self.cache.get(key)
        now = time.time()
        if hit and now - hit[0] <= max_age:
            return hit[1]
        if now < self.fail_until:
            return hit[1] if hit else []
        port = int(self.cfg["evonai"].get("port") or 9222)
        try:
            clicks, _state, _left = evonai.set_filter(port, wanted, apply=True)
            if clicks:
                time.sleep(FILTER_SETTLE)
            found = [b for b in evonai.fetch(port, wait=TIER_WAIT) if _wanted(b, wanted)]
        except Exception as e:
            code = getattr(e, "code", type(e).__name__)
            if code != self.error:
                log.warning(f"evonai.app: không đọc được ({e}).")
            self.error = code
            self.fail_until = now + FAIL_PAUSE
            return hit[1] if hit else []
        if self.error:
            log.info("evonai.app: đọc lại được.")
        self.error = None
        if hit:
            old, new = {b.xy for b in hit[1]}, {b.xy for b in found}
            if old != new:
                log.info(f"evonai {self._name(key)}: {len(found)} boss (mất {len(old - new)}, mới {len(new - old)})")
        self.cache[key] = (time.time(), found)
        return found

    @staticmethod
    def _name(key):
        return key if isinstance(key, str) else f"{key[0]} Lv.{key[1]}"

    def known(self, wanted):
        """Mọi boss đang biết (không đọc lại) - để hiện số boss còn chờ trên UI."""
        out = self.manual(wanted)
        seen = {b.xy for b in out}
        for _t, items in self.cache.values():
            for b in items:
                if b.xy not in seen and _wanted(b, wanted):
                    seen.add(b.xy)
                    out.append(b)
        return out
