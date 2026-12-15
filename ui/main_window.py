"""
main_window.py
==============
Cửa sổ chính: thanh trên (tên app, ngôn ngữ, giao diện), menu trái (Trang chủ, các tính
năng, Ảnh mẫu, Cài đặt, Nhật ký), vùng nội dung bên phải.

Việc chậm (tìm game, OCR...) chạy luồng nền qua run_bg(); kết quả quay về luồng UI
qua hàng đợi (tkinter không an toàn khi gọi từ luồng khác).
"""

import logging
import queue
import sys
import threading
import tkinter
import tkinter.messagebox as mb

import customtkinter as ctk

import features.boss_hunt.strings  # noqa: F401  (đăng ký chữ của các tính năng)
import features.black_market.strings  # noqa: F401
import features.bubble as bubble
import features.bubble.strings  # noqa: F401
import features.clicker.strings  # noqa: F401
import features.daily_vip.strings  # noqa: F401
import features.greet.strings  # noqa: F401
import features.launcher.strings  # noqa: F401
import features.rallies.strings  # noqa: F401
import features.tavern.strings  # noqa: F401
import features.viking.strings  # noqa: F401
from core import guides, hotkeys, jobs, layout, paths, remote, report, screen_check, telemetry, updater, windows
from core.i18n import LANGUAGES, L, set_language, tr
from features import catalog
from ui import update_ui, welcome, widgets as W
from ui.pages.boss_hunt import BossHuntPage
from ui.pages.feature_page import FeaturePage
from ui.pages.black_market_page import BlackMarketPage
from ui.pages.bubble_page import BubblePage
from ui.pages.clicker_page import ClickerPage
from ui.pages.daily_vip_page import DailyVipPage
from ui.pages.greet_page import GreetPage
from ui.pages.launcher_page import LauncherPage
from ui.pages.rallies_page import RalliesPage
from ui.pages.tavern_page import TavernPage
from ui.pages.viking_page import VikingPage
from ui.pages.home import HomePage
from ui.pages.log_page import LogPage, drain_to_history
from ui.pages.settings_page import SettingsPage
from ui.pages.templates_page import TemplatesPage
from version import APP_NAME, VERSION

log = logging.getLogger(__name__)

APPEARANCES = ("system", "dark", "light")
PAGES = {"feature:viking": VikingPage, "feature:daily_vip": DailyVipPage, "feature:rallies": RalliesPage,
         "feature:greet": GreetPage, "feature:tavern": TavernPage, "feature:black_market": BlackMarketPage,
         "feature:clicker": ClickerPage, "feature:bubble": BubblePage}


class MainWindow(ctk.CTk):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        set_language(ctx.settings["ui_lang"])
        ctk.set_appearance_mode(ctx.settings["appearance"])
        ctk.set_default_color_theme("blue")
        self._results = queue.Queue()
        self.page = None
        self.page_id = "home"
        self.page_kw = {}
        self.nav_buttons = {}
        self.remote = remote.Remote()
        self._update_dialog = None
        self._block_dialog = None
        self.hotkeys = hotkeys.HotkeyWatcher(self._on_hotkey)
        self.hotkeys.set_keys([ctx.settings["hotkeys"]["stop"]])
        self.hotkeys.start()
        report.install(ctx)
        telemetry.install(ctx)
        layout.install(ctx)
        screen_check.install(ctx)
        try:
            self.iconbitmap(paths.ICON_FILE)
        except Exception:
            pass
        self.geometry("1280x820")
        self.minsize(1040, 680)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.build()
        self.after(100, self._poll)
        self.after(800, self._after_start)
        if not ctx.settings.get("welcome_done") and ctx.settings.get("telemetry") is None:
            self.after(1200, self.open_welcome)          # người dùng mới: hướng dẫn mở đầu (gồm hỏi thống kê)
        elif ctx.settings.get("telemetry") is None:
            self.after(1500, self.ask_consent)
        if bubble.cfg(ctx)["auto_start"]:
            self.after(3000, lambda: (windows.find_windows() or bubble.cfg(ctx)["auto_open"]) and bubble.start(ctx))

    # ------------------------------------------------------------------ khung
    def build(self):
        for w in self.winfo_children():
            if not isinstance(w, ctk.CTkToplevel):       # giữ hộp thoại / bảng hướng dẫn đang mở khi đổi ngôn ngữ
                w.destroy()
        self.title(f"{APP_NAME} {VERSION}")

        head = ctk.CTkFrame(self, corner_radius=0, height=52, fg_color=W.SIDEBAR)
        head.pack(fill="x")
        ctk.CTkLabel(head, text=f"  {APP_NAME}", font=W.font(20, True)).pack(side="left", padx=8, pady=10)
        ctk.CTkLabel(head, text=f"v{VERSION}", font=W.font(12), text_color=W.MUTED).pack(side="left")
        self.update_btn = ctk.CTkButton(head, text="", width=150, fg_color="#d97706", hover_color="#b45309",
                                        command=self.open_update)
        self.links_box = ctk.CTkFrame(head, fg_color="transparent")
        self.links_box.pack(side="left", padx=(14, 0))

        self.appearance_menu = ctk.CTkOptionMenu(
            head, width=110, values=[tr(f"appearance_{a}") for a in APPEARANCES], command=self._set_appearance)
        self.appearance_menu.set(tr(f"appearance_{self.ctx.settings['appearance']}"))
        self.appearance_menu.pack(side="right", padx=(4, 12))
        self.lang_menu = ctk.CTkOptionMenu(head, width=120, values=list(LANGUAGES.values()),
                                           command=self._set_ui_lang)
        self.lang_menu.set(LANGUAGES[self.ctx.settings["ui_lang"]])
        self.lang_menu.pack(side="right", padx=4)
        ctk.CTkLabel(head, text="🌐").pack(side="right")

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)
        side = ctk.CTkScrollableFrame(body, width=220, corner_radius=0, fg_color=W.SIDEBAR)
        side.pack(side="left", fill="y")
        self.content = ctk.CTkFrame(body, fg_color="transparent")
        self.content.pack(side="left", fill="both", expand=True, padx=18, pady=14)

        self.nav_buttons = {}
        self._nav(side, "home", "🏠  " + tr("nav_home"))
        ctk.CTkLabel(side, text=tr("nav_features"), font=W.font(12, True), text_color=W.MUTED,
                     anchor="w").pack(fill="x", padx=12, pady=(14, 2))
        for f in catalog.in_menu():
            self._nav(side, f"feature:{f.id}", f"{f.icon}  {tr(f.name_key)}")
        ctk.CTkLabel(side, text=tr("nav_tools"), font=W.font(12, True), text_color=W.MUTED,
                     anchor="w").pack(fill="x", padx=12, pady=(14, 2))
        self._nav(side, "templates", "🖼  " + tr("nav_templates"))
        self._nav(side, "settings", "⚙  " + tr("nav_settings"))
        self._nav(side, "logs", "📜  " + tr("nav_logs"))

        foot = ctk.CTkFrame(self, corner_radius=0, height=26, fg_color=W.SIDEBAR)
        foot.pack(fill="x", side="bottom")
        self.status = ctk.CTkLabel(foot, text="", font=W.font(12), text_color=W.MUTED, anchor="w")
        self.status.pack(side="left", padx=12)
        ctk.CTkLabel(foot, text=tr("stop_key_hint", key=self.ctx.settings["hotkeys"]["stop"]),
                     font=W.font(12), text_color=W.MUTED).pack(side="right", padx=12)
        self.show(self.page_id, **self.page_kw)
        self._refresh_update()

    # ------------------------------------------------------------------ cập nhật / khoá từ xa
    def _after_start(self):
        update_ui.report_last(self)
        if "--post-update" in sys.argv:          # trình cập nhật chờ dấu hiệu này để biết bản mới chạy được
            updater.mark_started()
        self.remote.start(lambda: (guides.refresh(self.remote.get("guides")), self.call_ui(self._refresh_update)))

    def open_welcome(self):
        w = getattr(self, "_welcome", None)
        if w is not None and w.winfo_exists():
            w.lift()
            return
        self._welcome = welcome.WelcomeWizard(self)

    def _refresh_update(self):
        """Cấu hình từ xa đổi: khoá khẩn cấp / nút "Có bản mới" / bắt buộc cập nhật."""
        msg = self.remote.kill_switch()
        if msg:
            if self._block_dialog is None or not self._block_dialog.winfo_exists():
                jobs.stop_all()
                self._block_dialog = update_ui.BlockDialog(self, msg)
            return
        info = self.remote.update_info()
        try:
            if info:
                self.update_btn.configure(text=L(f"⬆  Có bản mới {info['latest']}", f"⬆  New version {info['latest']}"))
                self.update_btn.pack(side="left", padx=(14, 0), before=self.links_box)
            else:
                self.update_btn.pack_forget()
            links = self.remote.links()
            for w in self.links_box.winfo_children():
                w.destroy()
            update_ui.link_buttons(self.links_box, links, side="left", padx=(0, 6))
            sig = [(it["text"], it["url"]) for it in links]
            if sig != getattr(self, "_links_sig", None):
                changed = hasattr(self, "_links_sig")
                self._links_sig = sig
                if changed and isinstance(self.page, HomePage):      # Trang chủ có dòng "Cộng đồng" -> vẽ lại
                    self.show("home")
        except Exception:
            log.exception("refresh links")
        if info and info["force"]:
            jobs.stop_all()
            self.open_update()
            return
        update_ui.show_popups(self)

    def open_update(self):
        info = self.remote.update_info()
        if not info:
            return
        if self._update_dialog is not None and self._update_dialog.winfo_exists():
            self._update_dialog.lift()
            return
        self._update_dialog = update_ui.UpdateDialog(self, info)

    def check_update_now(self, done=None):
        """Nút "Kiểm tra cập nhật" ở Cài đặt."""
        def finish(ok):
            self._refresh_update()
            if not ok:
                mb.showwarning(APP_NAME, L("Không kết nối được máy chủ cập nhật. Thử lại sau.",
                                           "Could not reach the update server. Try again later."))
            elif self.remote.update_info():
                self.open_update()
            else:
                mb.showinfo(APP_NAME, L(f"Bạn đang dùng bản mới nhất ({VERSION}).", f"You have the latest version ({VERSION})."))
            if done:
                done()
        self.run_bg(self.remote.fetch_once, finish, lambda e: finish(False))

    def _nav(self, parent, page_id, text):
        b = ctk.CTkButton(parent, text=text, anchor="w", height=34, corner_radius=6, font=W.font(14),
                          fg_color="transparent", text_color=("gray10", "gray90"),
                          hover_color=("gray80", "gray25"), command=lambda: self.show(page_id))
        b.pack(fill="x", padx=8, pady=1)
        self.nav_buttons[page_id] = b

    def show(self, page_id, **kw):
        if self.page is not None and hasattr(self.page, "on_hide"):
            self.page.on_hide()
        for w in self.content.winfo_children():
            w.destroy()
        self.page_id, self.page_kw = page_id, kw
        telemetry.page(page_id)
        for pid, b in self.nav_buttons.items():
            b.configure(fg_color=("gray78", "gray28") if pid == page_id else "transparent")
        self.page = None          # trang mới lỗi khi dựng -> không gọi tick() vào trang cũ đã huỷ
        if page_id == "home":
            self.page = HomePage(self.content, self)
        elif page_id == "templates":
            self.page = TemplatesPage(self.content, self, **kw)
        elif page_id == "settings":
            self.page = SettingsPage(self.content, self)
        elif page_id == "logs":
            self.page = LogPage(self.content, self)
        elif page_id == "feature:boss_hunt":
            self.page = BossHuntPage(self.content, self, **kw)
        elif page_id == "feature:launcher":
            self.page = LauncherPage(self.content, self)
        elif page_id in PAGES:
            self.page = PAGES[page_id](self.content, self)
        elif page_id.startswith("feature:"):
            self.page = FeaturePage(self.content, self, catalog.BY_ID[page_id.split(":", 1)[1]])
        self.page.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ tiện ích cho các trang
    def run_bg(self, fn, done=None, err=None):
        """Chạy fn() ở luồng nền; done(kết quả) / err(lỗi) được gọi lại trên luồng UI."""
        def work():
            try:
                res = fn()
                self._results.put((done, res, None))
            except Exception as e:
                log.exception("Việc nền lỗi")
                self._results.put((err, None, e))
        threading.Thread(target=work, daemon=True).start()

    def call_ui(self, fn):
        """Gọi fn() trên luồng UI (dùng từ luồng nền)."""
        self._results.put((lambda _r: fn(), None, None))

    def set_status(self, text):
        try:
            self.status.configure(text=text)
        except Exception:
            pass

    def _poll(self):
        try:
            while True:
                cb, res, e = self._results.get_nowait()
                try:
                    if e is not None:
                        if cb:
                            cb(e)
                        else:
                            mb.showerror(APP_NAME, str(e))
                    elif cb:
                        cb(res)
                except tkinter.TclError as te:
                    if "invalid command name" not in str(te):      # trang đã đóng trước khi việc nền xong -> bỏ qua
                        log.exception("Callback UI lỗi")
                except Exception:
                    log.exception("Callback UI lỗi")
        except queue.Empty:
            pass
        layout.watch()
        if self.page is not None and hasattr(self.page, "tick"):
            try:
                self.page.tick()
            except Exception:
                log.exception("tick")
        if not isinstance(self.page, LogPage):
            drain_to_history()
        self.after(100, self._poll)

    def _on_hotkey(self, key):
        """Phím dừng khẩn cấp (luồng phím tắt): dừng mọi việc đang chạy."""
        n = jobs.stop_all()
        log.warning(tr("log_hotkey_stop", key=key, n=n))

    # ------------------------------------------------------------------ cài đặt giao diện
    def _set_ui_lang(self, label):
        code = next(k for k, v in LANGUAGES.items() if v == label)
        if code == self.ctx.settings["ui_lang"]:
            return
        self.ctx.settings["ui_lang"] = code
        self.ctx.save()
        set_language(code)
        self.build()

    def _set_appearance(self, label):
        code = next(a for a in APPEARANCES if tr(f"appearance_{a}") == label)
        self.ctx.settings["appearance"] = code
        self.ctx.save()
        ctk.set_appearance_mode(code)

    def apply_hotkeys(self):
        self.hotkeys.set_keys([self.ctx.settings["hotkeys"]["stop"]])

    def on_close(self):
        self.quit_app()

    def quit_app(self, force=False):
        if not force and jobs.running() and not mb.askyesno(APP_NAME, tr("confirm_quit_running")):
            return
        jobs.stop_all()
        self.hotkeys.stop()
        telemetry.app_close()
        t = threading.Thread(target=telemetry.flush, kwargs={"timeout": 5}, daemon=True)
        t.start()
        t.join(6)
        self.destroy()

    def ask_consent(self):
        """Lần đầu mở app: hỏi có gửi thống kê ẩn danh không (đổi lại được ở Cài đặt)."""
        win = ctk.CTkToplevel(self)
        win.title(APP_NAME)
        win.transient(self)
        win.resizable(False, False)

        def answer(ok):
            telemetry.set_consent(ok)
            win.destroy()
        win.protocol("WM_DELETE_WINDOW", lambda: answer(False))
        ctk.CTkLabel(win, text=tr("consent_title", app=APP_NAME), font=W.font(18, True)).pack(padx=20, pady=(18, 8))
        ctk.CTkLabel(win, text=tr("consent_text"), wraplength=560, justify="left", anchor="w").pack(padx=20, pady=6, fill="x")
        bar = ctk.CTkFrame(win, fg_color="transparent")
        bar.pack(pady=(8, 18))
        ctk.CTkButton(bar, text=tr("consent_yes"), fg_color="#16a34a", hover_color="#15803d", width=140,
                      command=lambda: answer(True)).pack(side="left", padx=6)
        ctk.CTkButton(bar, text=tr("consent_no"), fg_color="gray40", hover_color="gray30", width=140,
                      command=lambda: answer(False)).pack(side="left", padx=6)
        win.after(50, win.grab_set)
