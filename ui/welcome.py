"""
welcome.py - hướng dẫn lần đầu mở app (từng bước, bỏ qua được; mở lại ở Cài đặt):
  1. ngôn ngữ  2. tìm game  3. thống kê ẩn danh  4. 1 hay nhiều tài khoản  5. chức năng dùng trước  6. nhóm cộng đồng
Xong -> mở thẳng trang đã chọn (nhiều tài khoản -> Mở game nhiều tài khoản trước) + bảng hướng dẫn của trang đó.
"""

import tkinter.messagebox as mb
import webbrowser
from tkinter import filedialog

import customtkinter as ctk

from core import telemetry
from core.i18n import LANGUAGES, L, set_language, tr
from features import catalog
from ui import guide, widgets as W
from version import APP_NAME

STEPS = ("lang", "game", "consent", "accounts", "feature", "community")


class WelcomeWizard(ctk.CTkToplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.ctx = app, app.ctx
        self.i = 0
        self.consent = ctk.StringVar(value="yes" if self.ctx.settings.get("telemetry") is not False else "no")
        self.multi = ctk.StringVar(value="one")
        self.pick = ctk.StringVar(value="boss_hunt")
        self.title(APP_NAME)
        self.geometry("640x520")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.skip)
        self.head = ctk.CTkLabel(self, text="", font=W.font(19, True), anchor="w")
        self.head.pack(fill="x", padx=22, pady=(18, 2))
        self.dots = ctk.CTkLabel(self, text="", font=W.font(12), text_color=W.MUTED, anchor="w")
        self.dots.pack(fill="x", padx=22)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=22, pady=10)
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", side="bottom", padx=22, pady=16)
        self.skip_btn = ctk.CTkButton(bar, text="", width=90, fg_color="gray40", command=self.skip)
        self.skip_btn.pack(side="left")
        self.next_btn = ctk.CTkButton(bar, text="", width=150, fg_color=W.GREEN, hover_color=W.GREEN_HOVER, command=self.next)
        self.next_btn.pack(side="right")
        self.back_btn = ctk.CTkButton(bar, text="", width=100, fg_color="gray40", command=self.back)
        self.back_btn.pack(side="right", padx=8)
        self.transient(app)
        self.render()
        self.after(60, lambda: (self.grab_set(), self.lift(), self.focus_force()))

    # ------------------------------------------------------------------ điều hướng
    def render(self):
        for w in self.body.winfo_children():
            w.destroy()
        step = STEPS[self.i]
        self.dots.configure(text=L(f"Bước {self.i + 1}/{len(STEPS)}", f"Step {self.i + 1}/{len(STEPS)}")
                            + "   " + " ".join("●" if j <= self.i else "○" for j in range(len(STEPS))))
        self.skip_btn.configure(text=L("Bỏ qua", "Skip"))
        self.back_btn.configure(text=L("‹ Quay lại", "‹ Back"), state="normal" if self.i else "disabled")
        last = self.i == len(STEPS) - 1
        self.next_btn.configure(text=L("Bắt đầu dùng ✓", "Get started ✓") if last else L("Tiếp ›", "Next ›"))
        getattr(self, f"_step_{step}")()

    def next(self):
        if STEPS[self.i] == "consent":
            telemetry.set_consent(self.consent.get() == "yes")
        if self.i == len(STEPS) - 1:
            self.finish()
            return
        self.i += 1
        self.render()

    def back(self):
        self.i = max(0, self.i - 1)
        self.render()

    def skip(self):
        self.ctx.settings["welcome_done"] = True
        self.ctx.save()
        self.destroy()
        if self.ctx.settings.get("telemetry") is None:
            self.app.after(300, self.app.ask_consent)

    def finish(self):
        self.ctx.settings["welcome_done"] = True
        self.ctx.save()
        self.destroy()
        target = "launcher" if self.multi.get() == "many" else self.pick.get()
        if target:
            self.app.show(f"feature:{target}")
            self.app.after(400, lambda: guide.open_guide(self.app, target))

    # ------------------------------------------------------------------ các bước
    def _text(self, t, muted=False, size=13):
        ctk.CTkLabel(self.body, text=t, font=W.font(size), text_color=W.MUTED if muted else None,
                     wraplength=590, justify="left", anchor="w").pack(fill="x", pady=4)

    def _step_lang(self):
        self.head.configure(text=L(f"Chào mừng đến {APP_NAME}!", f"Welcome to {APP_NAME}!"))
        self._text(L("Vài bước ngắn để cài đặt app cho máy của bạn (khoảng 1 phút). Bạn có thể bỏ qua và xem lại "
                     "ở Cài đặt → Hướng dẫn mở đầu.",
                     "A few short steps to set the app up for your PC (about a minute). You can skip and reopen this "
                     "from Settings → Welcome guide."))
        self._text(L("Ngôn ngữ giao diện:", "Interface language:"), size=14)
        menu = ctk.CTkOptionMenu(self.body, width=200, values=list(LANGUAGES.values()), command=self._set_lang)
        menu.set(LANGUAGES[self.ctx.settings["ui_lang"]])
        menu.pack(anchor="w", pady=6)

    def _set_lang(self, label):
        code = next(k for k, v in LANGUAGES.items() if v == label)
        if code != self.ctx.settings["ui_lang"]:
            self.ctx.settings["ui_lang"] = code
            self.ctx.save()
            set_language(code)
            self.app.build()
            self.lift()
            self.render()

    def _step_game(self):
        self.head.configure(text=L("Tìm game Evony trên máy", "Find Evony on this PC"))
        self._text(L("App cần biết file evony.exe để mở game cho các tài khoản và nhận diện cửa sổ game.",
                     "The app needs evony.exe to open the game for your accounts and recognise game windows."))
        self.game_lbl = ctk.CTkLabel(self.body, text=L("Đang tìm…", "Searching…"), font=W.font(13, True),
                                     wraplength=590, justify="left", anchor="w")
        self.game_lbl.pack(fill="x", pady=8)
        ctk.CTkButton(self.body, text=tr("fix_choose_exe"), width=180, command=self._choose_exe).pack(anchor="w")
        self.app.run_bg(self.ctx.refresh_install, self._found, lambda e: self._found(None))

    def _found(self, inst):
        if not getattr(self, "game_lbl", None) or not self.game_lbl.winfo_exists():
            return
        if inst:
            self.game_lbl.configure(text="✔  " + inst.exe, text_color=W.GREEN)
        else:
            self.game_lbl.configure(text=L("✖  Chưa tìm thấy game - bấm nút dưới để chọn file evony.exe (hoặc launcher.exe).",
                                           "✖  Game not found - click below to choose evony.exe (or launcher.exe)."),
                                    text_color=W.RED)

    def _choose_exe(self):
        path = filedialog.askopenfilename(parent=self, title=tr("fix_choose_exe"),
                                          filetypes=[("evony.exe / launcher.exe", "*.exe"), ("*", "*.*")])
        if path and not self.ctx.set_manual_exe(path):
            mb.showerror(APP_NAME, tr("exe_invalid"), parent=self)
            return
        if path:
            self.app.last_checks = None
            self.app.run_bg(self.ctx.refresh_install, self._found, lambda e: self._found(None))

    def _step_consent(self):
        self.head.configure(text=L("Giúp app tốt hơn", "Help improve the app"))
        self._text(tr("consent_text"))
        for val, text in (("yes", tr("consent_yes")), ("no", tr("consent_no"))):
            ctk.CTkRadioButton(self.body, text=text, variable=self.consent, value=val).pack(anchor="w", pady=4)
        self._text(L("Đổi lại được bất cứ lúc nào ở Cài đặt.", "You can change this any time in Settings."), muted=True, size=12)

    def _step_accounts(self):
        self.head.configure(text=L("Bạn chơi mấy tài khoản?", "How many accounts do you play?"))
        ctk.CTkRadioButton(self.body, text=L("1 tài khoản (trên user Windows đang dùng)", "One account (on this Windows user)"),
                           variable=self.multi, value="one").pack(anchor="w", pady=6)
        ctk.CTkRadioButton(self.body, text=L("Nhiều tài khoản cùng lúc", "Several accounts at once"),
                           variable=self.multi, value="many").pack(anchor="w", pady=6)
        self._text(L("Game chỉ cho 1 tài khoản trên 1 user Windows, nên mỗi tài khoản phụ cần 1 user Windows riêng. "
                     "Chọn \"Nhiều tài khoản\" thì app mở trang Mở game nhiều tài khoản trước: tạo user, thêm nhiều user "
                     "1 lần, mở game cho tất cả bằng 1 nút.",
                     "The game allows one account per Windows user, so each extra account needs its own Windows user. "
                     "With \"Several accounts\" the app opens the Multi-account launcher first: create users, add many "
                     "at once, open every game with one click."), muted=True, size=12)

    def _step_feature(self):
        self.head.configure(text=L("Bạn muốn dùng chức năng nào trước?", "Which feature do you want first?"))
        grid = ctk.CTkFrame(self.body, fg_color="transparent")
        grid.pack(fill="x", pady=4)
        feats = [f for f in catalog.in_menu() if f.ready and f.id != "launcher"]
        for n, f in enumerate(feats):
            mark = "  📖" if guide.guides.feature(f.id) else ""
            ctk.CTkRadioButton(grid, text=f"{f.icon}  {tr(f.name_key)}{mark}", variable=self.pick,
                               value=f.id).grid(row=n // 2, column=n % 2, sticky="w", padx=(0, 30), pady=4)
        ctk.CTkRadioButton(grid, text=L("Chưa biết, để sau", "Not sure yet"), variable=self.pick,
                           value="").grid(row=(len(feats) + 1) // 2, column=0, sticky="w", pady=4)
        self._text(L("📖 = có hướng dẫn từng bước. Xong bước này app mở trang đó kèm hướng dẫn.",
                     "📖 = has a step-by-step guide. The app then opens that page with its guide."), muted=True, size=12)

    def _step_community(self):
        self.head.configure(text=L("Sẵn sàng!", "All set!"))
        self._text(L("Mỗi trang chức năng có nút 📖 Hướng dẫn. Trang chủ tự kiểm tra máy và chỉ chỗ cần sửa. "
                     "Bấm phím dừng khẩn cấp (mặc định F12) để dừng mọi bot ngay.",
                     "Every feature page has a 📖 Guide button. The Home page checks your PC and points at what to fix. "
                     "Press the emergency stop key (F12 by default) to stop every bot at once."))
        links = self.app.remote.links() if hasattr(self.app, "remote") else []
        if links:
            self._text(L("Tham gia cộng đồng để hỏi đáp, báo lỗi và nhận tin bản mới:",
                         "Join the community to ask questions, report bugs and hear about new versions:"), size=14)
            box = ctk.CTkFrame(self.body, fg_color="transparent")
            box.pack(anchor="w", pady=6)
            for it in links:
                ctk.CTkButton(box, text=f"{it['icon']}  {it['text']}", fg_color="#0068ff", hover_color="#0050c8",
                              command=lambda u=it["url"]: webbrowser.open(u)).pack(side="left", padx=(0, 6))
