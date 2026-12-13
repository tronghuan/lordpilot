"""
context.py
==========
Trạng thái dùng chung của app (cài đặt, thư viện ảnh mẫu, game đã tìm thấy, ngôn ngữ game)
+ bộ KIỂM TRA MÁY (hướng dẫn lần đầu ở Trang chủ, và --selftest).
UI và mọi tính năng nhận 1 đối tượng AppContext.
"""

import logging
import os
import threading
import time
from dataclasses import dataclass, field

from core import capture, game_lang, game_locator, paths, settings as settings_mod, windows
from core.i18n import tr
from core.templates import Library
from core.vision import DEFAULT_REF_H, Vision
from features import catalog

log = logging.getLogger(__name__)


@dataclass
class Check:
    id: str
    state: str                  # ok / warn / fail / info
    title: str
    detail: str = ""
    fix: str = ""               # hành động UI: choose_exe / launch_game / restore / templates / settings
    extra: dict = field(default_factory=dict)


class AppContext:
    def __init__(self):
        self.settings = settings_mod.load()
        self.lib = Library()
        self.vision = Vision(self.lib, self.game_lang)
        self.install = None
        self.detected_lang = {}          # hwnd -> LangResult
        self._lock = threading.RLock()

    # ------------------------------------------------------------------ cài đặt
    def save(self):
        settings_mod.save(self.settings)

    # ------------------------------------------------------------------ game
    def refresh_install(self):
        installs = self.all_installs()
        return installs[0] if installs else None

    def all_installs(self):
        g = self.settings["game"]
        installs = game_locator.find_installs(g["exe"], g.get("last_seen", ""))
        best = installs[0] if installs else None
        if best and "running" in best.sources and g.get("last_seen") != best.root:
            g["last_seen"] = best.root         # nhớ bộ cài đang chơi cho lần mở app sau
            self.save()
        with self._lock:
            self.install = best
        return installs

    def windows(self):
        return windows.find_windows()

    def game_lang(self):
        """Ngôn ngữ game đang dùng để chọn ảnh mẫu: cài đặt tay > tự nhận > 'vi'."""
        lang = self.settings["game"]["lang"]
        if lang in ("vi", "en"):
            return lang
        with self._lock:
            for res in self.detected_lang.values():
                if res.lang:
                    return res.lang
        return self.settings["game"].get("detected") or "vi"

    def detect_lang(self, gw, screen=None):
        screen = screen if screen is not None else capture.capture(gw)
        res = game_lang.detect(self.vision, gw, screen)
        if res.lang:
            with self._lock:
                self.detected_lang[gw.hwnd] = res
            if self.settings["game"].get("detected") != res.lang:
                self.settings["game"]["detected"] = res.lang
                self.save()
        return res

    def estimated_scale(self, gw):
        """Tỉ lệ giao diện game so với ảnh mẫu đi kèm (đoán theo chiều cao cửa sổ)."""
        k = self.vision.book.factor(gw.hwnd) or 1.0
        return k * gw.height / DEFAULT_REF_H

    # ------------------------------------------------------------------ kiểm tra máy
    def run_checks(self, detect_language=True):
        out = []

        # 1. game đã cài
        inst = self.refresh_install()
        if inst:
            out.append(Check("installed", "ok", tr("chk_installed"),
                             tr("chk_installed_ok", path=inst.exe, build=inst.build or "?",
                                source=tr(f"src_{inst.best_source}"))))
        else:
            out.append(Check("installed", "fail", tr("chk_installed"), tr("chk_installed_fail"), "choose_exe"))

        # 2. cửa sổ game
        wins = []
        try:
            wins = self.windows()
        except Exception as e:
            log.exception("find_windows")
            out.append(Check("running", "fail", tr("chk_running"), str(e)))
        if wins:
            lines = [tr("chk_window_line", user=w.user or "?", w=w.width, h=w.height,
                        mon=w.monitor.replace("\\\\.\\", ""), dpi=round(w.dpi_scale * 100))
                     + (" — " + tr("chk_minimized") if w.minimized else "") for w in wins]
            state = "warn" if any(w.minimized for w in wins) else "ok"
            out.append(Check("running", state, tr("chk_running"),
                             tr("chk_running_ok", n=len(wins)) + "\n" + "\n".join(lines),
                             "restore" if state == "warn" else "", {"windows": wins}))
        elif not any(c.id == "running" for c in out):
            out.append(Check("running", "warn", tr("chk_running"), tr("chk_running_none"),
                             "launch_game" if inst else ""))

        live = [w for w in wins if not w.minimized and w.height > 0]
        gw = max(live, key=lambda w: w.width * w.height) if live else None
        screen = capture.capture(gw) if gw else None
        if gw and screen is None:
            out.append(Check("capture", "fail", tr("chk_capture"), tr("chk_capture_fail")))

        # 3. kích thước / tỉ lệ
        if gw:
            small = gw.height < 600
            sc = self.estimated_scale(gw)
            probe = None
            if screen is not None:
                for feature, name in self.lib.probes():
                    if self.lib.files(feature, name, self.game_lang(), fallback=False):
                        m = self.vision.find(gw, screen, feature, name, 0.80)
                        if m and m.score >= 0.80:
                            probe = m
                            sc = self.estimated_scale(gw)
                            break
            detail = tr("chk_scale_est", pct=round(sc * 100))
            detail += "\n" + (tr("chk_scale_probe", score=f"{probe.score:.2f}") if probe else tr("chk_scale_noprobe"))
            if small:
                detail += "\n" + tr("chk_window_small")
            out.append(Check("scale", "warn" if small else ("ok" if probe else "info"), tr("chk_scale"), detail,
                             "" if probe else "templates_core"))

        # 4. ngôn ngữ game
        setting = self.settings["game"]["lang"]
        if setting in ("vi", "en"):
            out.append(Check("lang", "ok", tr("chk_lang"), tr("chk_lang_manual", lang=tr(f"lang_{setting}"))))
        elif gw and screen is not None and detect_language:
            t0 = time.time()
            res = self.detect_lang(gw, screen)
            if res.lang:
                out.append(Check("lang", "ok", tr("chk_lang"),
                                 tr("chk_lang_auto", lang=tr(f"lang_{res.lang}"), method=res.method,
                                    vi=res.vi, en=res.en, sec=f"{time.time() - t0:.1f}")))
            else:
                out.append(Check("lang", "warn", tr("chk_lang"), tr("chk_lang_unsure"), "settings"))
        else:
            out.append(Check("lang", "info", tr("chk_lang"), tr("chk_lang_wait")))

        # 5. ảnh mẫu cho ngôn ngữ game hiện tại
        lang = self.game_lang()
        missing = {}
        for f in catalog.with_templates():
            if f.id == "core":          # ảnh nhận diện không bắt buộc (xem mục tỉ lệ)
                continue
            n = len(self.lib.missing(f.id, lang))
            if n:
                missing[f.id] = n
        if missing:
            detail = tr("chk_tpl_missing", lang=tr(f"lang_{lang}"), n=sum(missing.values())) + "\n" + \
                ", ".join(f"{tr(f'feat_{k}')}: {v}" for k, v in missing.items())
            out.append(Check("templates", "warn", tr("chk_templates"), detail, "templates", {"missing": missing}))
        else:
            out.append(Check("templates", "ok", tr("chk_templates"), tr("chk_tpl_ok", lang=tr(f"lang_{lang}"))))

        # 6. thư mục dữ liệu
        out.append(Check("data", "ok", tr("chk_data"), paths.DATA_DIR))
        return out

    def launch_game(self):
        inst = self.install or self.refresh_install()
        if not inst:
            raise FileNotFoundError(tr("chk_installed_fail"))
        return windows.launch_for_current_user(inst)

    def set_manual_exe(self, path):
        inst = game_locator.resolve_install(path)
        if not inst:
            return None
        self.settings["game"]["exe"] = inst.root     # lưu thư mục gốc: game cập nhật bản mới vẫn tìm ra
        self.save()
        self.install = inst
        return inst


def data_dir_label():
    return os.path.normpath(paths.DATA_DIR)
