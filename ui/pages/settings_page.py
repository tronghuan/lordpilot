"""
settings_page.py
================
Cài đặt chung: game (đường dẫn tự tìm / chọn tay, ngôn ngữ trong game), phím dừng,
thư mục dữ liệu, thông tin phiên bản. Đổi là lưu ngay, không cần bấm Lưu.
"""

import tkinter.messagebox as mb
from tkinter import filedialog

import customtkinter as ctk

from core import hotkeys, layout, notify, paths, telemetry
from core.i18n import L, tr
from ui import widgets as W
from version import APP_NAME, VERSION

GAME_LANGS = ("auto", "vi", "en")


class SettingsPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.ctx = app.ctx
        s = self.ctx.settings
        W.title(self, tr("nav_settings"), tr("settings_sub")).pack(fill="x")
        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, pady=(10, 0))

        # --- game
        g = self._section(body, tr("set_game"))
        row = ctk.CTkFrame(g, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(row, text=tr("set_game_path"), width=170, anchor="w").pack(side="left")
        self.exe_label = ctk.CTkLabel(row, text="…", anchor="w", justify="left", wraplength=560)
        self.exe_label.pack(side="left", fill="x", expand=True)
        btns = ctk.CTkFrame(g, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkButton(btns, text=tr("set_autodetect"), width=150,
                      command=lambda: self.autodetect(clear_manual=True)).pack(side="left", padx=(170, 6))
        ctk.CTkButton(btns, text=tr("fix_choose_exe"), width=150, command=self.choose_exe).pack(side="left")
        self.installs_label = ctk.CTkLabel(g, text="", font=W.font(12), text_color=W.MUTED, anchor="w",
                                           justify="left", wraplength=800)
        self.installs_label.pack(fill="x", padx=(184, 14), pady=(0, 6))

        row = ctk.CTkFrame(g, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(4, 12))
        ctk.CTkLabel(row, text=tr("set_game_lang"), width=170, anchor="w").pack(side="left")
        self.lang_menu = ctk.CTkOptionMenu(row, width=200, values=[tr(f"game_lang_{x}") for x in GAME_LANGS],
                                           command=self._set_game_lang)
        self.lang_menu.set(tr(f"game_lang_{s['game']['lang']}"))
        self.lang_menu.pack(side="left")
        ctk.CTkLabel(row, text=tr("set_game_lang_hint"), font=W.font(12), text_color=W.MUTED,
                     wraplength=520, justify="left").pack(side="left", padx=10)
        self.max_var = ctk.BooleanVar(value=s["game"].get("auto_maximize", True))
        ctk.CTkSwitch(g, text=tr("set_auto_maximize"), variable=self.max_var, command=self._set_maximize).pack(
            anchor="w", padx=14, pady=(0, 2))
        try:
            mons = "; ".join(layout.describe())
        except Exception as e:
            mons = str(e)
        ctk.CTkLabel(g, text=tr("set_monitors", list=mons), font=W.font(12), text_color=W.MUTED, anchor="w",
                     justify="left", wraplength=800).pack(fill="x", padx=14, pady=(0, 12))

        # --- phím tắt
        k = self._section(body, tr("set_hotkeys"))
        row = ctk.CTkFrame(k, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(4, 12))
        ctk.CTkLabel(row, text=tr("set_stop_key"), width=170, anchor="w").pack(side="left")
        self.key_menu = ctk.CTkOptionMenu(row, width=120, values=hotkeys.KEY_NAMES, command=self._set_stop_key)
        self.key_menu.set(s["hotkeys"]["stop"])
        self.key_menu.pack(side="left")
        ctk.CTkLabel(row, text=tr("set_stop_key_hint"), font=W.font(12), text_color=W.MUTED).pack(side="left", padx=10)

        # --- thông báo
        n = self._section(body, tr("set_notify"))
        nc = s["notify"]
        tg = nc["telegram"]
        self.sound_var = ctk.BooleanVar(value=nc["sound"])
        ctk.CTkSwitch(n, text=tr("set_sound"), variable=self.sound_var,
                      command=lambda: self._set_notify("sound", bool(self.sound_var.get()))).pack(anchor="w", padx=14, pady=4)
        self.tg_var = ctk.BooleanVar(value=tg["enabled"])
        ctk.CTkSwitch(n, text=tr("set_tg"), variable=self.tg_var,
                      command=lambda: self._set_tg("enabled", bool(self.tg_var.get()))).pack(anchor="w", padx=14, pady=4)
        ctk.CTkLabel(n, text=tr("set_tg_hint"), font=W.font(12), text_color=W.MUTED, anchor="w", justify="left",
                     wraplength=880).pack(fill="x", padx=14)
        row = ctk.CTkFrame(n, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(row, text="Bot token", width=170, anchor="w").pack(side="left")
        self.token_var = ctk.StringVar(value=tg["token"])
        ctk.CTkEntry(row, textvariable=self.token_var, width=420, show="•").pack(side="left")
        self.token_var.trace_add("write", lambda *_a: self._set_tg("token", self.token_var.get().strip()))
        row = ctk.CTkFrame(n, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(4, 12))
        ctk.CTkLabel(row, text="Chat ID", width=170, anchor="w").pack(side="left")
        self.chat_var = ctk.StringVar(value=tg["chat_id"])
        ctk.CTkEntry(row, textvariable=self.chat_var, width=180).pack(side="left")
        self.chat_var.trace_add("write", lambda *_a: self._set_tg("chat_id", self.chat_var.get().strip()))
        ctk.CTkButton(row, text=tr("set_tg_detect"), width=150, command=self._tg_detect).pack(side="left", padx=6)
        ctk.CTkButton(row, text=tr("set_tg_test"), width=110, command=self._tg_test).pack(side="left")
        self.tg_status = ctk.CTkLabel(row, text="", font=W.font(12), anchor="w")
        self.tg_status.pack(side="left", padx=8)
        rep = nc["report"]
        ctk.CTkLabel(n, text=tr("set_rep_title"), font=W.font(13, True), anchor="w").pack(fill="x", padx=14, pady=(4, 0))
        for key in ("start_stop", "errors", "commands"):
            v = ctk.BooleanVar(value=rep[key])
            ctk.CTkCheckBox(n, text=tr(f"set_rep_{key}"), variable=v,
                            command=lambda k=key, v=v: self._set_report(k, bool(v.get()))).pack(anchor="w", padx=24, pady=3)
        row = ctk.CTkFrame(n, fg_color="transparent")
        row.pack(fill="x", padx=24, pady=(3, 12))
        ctk.CTkLabel(row, text=tr("set_rep_every"), anchor="w").pack(side="left")
        self.every_var = ctk.StringVar(value=str(rep["every_min"]))
        ctk.CTkEntry(row, textvariable=self.every_var, width=60).pack(side="left", padx=8)
        self.every_var.trace_add("write", lambda *_a: self._set_every())

        # --- thống kê ẩn danh
        self.tel_var = ctk.BooleanVar(value=s.get("telemetry") is True)
        ctk.CTkSwitch(n, text=tr("set_telemetry"), variable=self.tel_var,
                      command=lambda: telemetry.set_consent(bool(self.tel_var.get()))).pack(anchor="w", padx=14, pady=(8, 2))
        ctk.CTkLabel(n, text=tr("set_machine_code", code=telemetry.machine_code()), font=W.font(12), text_color=W.MUTED,
                     anchor="w").pack(fill="x", padx=14, pady=(0, 12))

        # --- dữ liệu
        d = self._section(body, tr("set_data"))
        row = ctk.CTkFrame(d, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(4, 12))
        ctk.CTkLabel(row, text=paths.DATA_DIR, anchor="w").pack(side="left", fill="x", expand=True)
        ctk.CTkButton(row, text=tr("open_folder"), width=150,
                      command=lambda: paths.open_folder(paths.DATA_DIR)).pack(side="right")

        # --- giới thiệu
        a = self._section(body, tr("set_about"))
        ctk.CTkLabel(a, text=tr("set_about_text", app=APP_NAME, ver=VERSION), anchor="w", justify="left",
                     wraplength=880).pack(fill="x", padx=14, pady=(4, 4))
        self.upd_btn = ctk.CTkButton(a, text="⬆  " + tr("set_check_update"), width=190, command=self._check_update)
        self.upd_btn.pack(anchor="w", padx=14, pady=(0, 6))
        ctk.CTkButton(a, text="👋  " + L("Xem lại hướng dẫn mở đầu", "Show the welcome guide again"), width=190,
                      fg_color="gray40", command=self.app.open_welcome).pack(anchor="w", padx=14, pady=(0, 12))

        self.autodetect()

    def _check_update(self):
        self.upd_btn.configure(state="disabled", text=tr("searching"))

        def done():
            try:
                self.upd_btn.configure(state="normal", text="⬆  " + tr("set_check_update"))
            except Exception:
                pass
        self.app.check_update_now(done)

    def _section(self, parent, text):
        box = W.card(parent)
        box.pack(fill="x", pady=6)
        ctk.CTkLabel(box, text=text, font=W.font(15, True), anchor="w").pack(fill="x", padx=14, pady=(12, 4))
        return box

    # ------------------------------------------------------------------ game
    def autodetect(self, clear_manual=False):
        if clear_manual:
            self.ctx.settings["game"]["exe"] = ""
            self.ctx.save()
        self.exe_label.configure(text=tr("searching"))
        self.app.run_bg(self.ctx.all_installs, self._show_installs)

    def _show_installs(self, installs):
        if not self.winfo_exists():
            return
        self.ctx.install = installs[0] if installs else None
        if not installs:
            self.exe_label.configure(text=tr("chk_installed_fail"), text_color=W.RED)
            self.installs_label.configure(text="")
            return
        best = installs[0]
        self.exe_label.configure(text=f"{best.exe}   ({tr('src_' + best.best_source)}, {tr('build')} {best.build or '?'})",
                                 text_color=("gray10", "gray90"))
        others = [f"• {i.exe} ({', '.join(tr('src_' + s) for s in i.sources)})" for i in installs[1:]]
        self.installs_label.configure(text=(tr("set_other_installs") + "\n" + "\n".join(others)) if others else "")

    def choose_exe(self):
        path = filedialog.askopenfilename(title=tr("fix_choose_exe"),
                                          filetypes=[("evony.exe / launcher.exe", "*.exe"), ("*", "*.*")])
        if not path:
            return
        if not self.ctx.set_manual_exe(path):
            mb.showerror(APP_NAME, tr("exe_invalid"))
            return
        self.autodetect()

    def _set_game_lang(self, label):
        code = next(x for x in GAME_LANGS if tr(f"game_lang_{x}") == label)
        self.ctx.settings["game"]["lang"] = code
        self.ctx.save()
        self.app.last_checks = None

    # ------------------------------------------------------------------ thông báo
    def _set_notify(self, key, value):
        self.ctx.settings["notify"][key] = value
        self.ctx.save()

    def _set_report(self, key, value):
        self.ctx.settings["notify"]["report"][key] = value
        self.ctx.save()

    def _set_maximize(self):
        self.ctx.settings["game"]["auto_maximize"] = bool(self.max_var.get())
        self.ctx.save()
        if self.max_var.get():
            self.app.run_bg(lambda: layout.maximize_all())

    def _set_every(self):
        try:
            v = max(0, int(self.every_var.get()))
        except ValueError:
            return
        self._set_report("every_min", v)

    def _set_tg(self, key, value):
        self.ctx.settings["notify"]["telegram"][key] = value
        self.ctx.save()

    def _tg_detect(self):
        token = self.token_var.get().strip()
        if not token:
            return
        self.tg_status.configure(text=tr("searching"), text_color=W.MUTED)

        def done(res):
            if res:
                self.chat_var.set(res[0])
                self.tg_status.configure(text="✔ " + res[1], text_color=W.GREEN)
            else:
                self.tg_status.configure(text=tr("set_tg_no_chat"), text_color=W.AMBER)

        self.app.run_bg(lambda: notify.tg_detect_chat(token), done,
                        lambda e: self.tg_status.configure(text=str(e), text_color=W.RED))

    def _tg_test(self):
        tg = self.ctx.settings["notify"]["telegram"]
        self.tg_status.configure(text=tr("searching"), text_color=W.MUTED)
        self.app.run_bg(lambda: notify.tg_send(tg["token"], tg["chat_id"], tr("set_tg_test_msg", app=APP_NAME)),
                        lambda _r: self.tg_status.configure(text="✔", text_color=W.GREEN),
                        lambda e: self.tg_status.configure(text=str(e), text_color=W.RED))

    def _set_stop_key(self, key):
        self.ctx.settings["hotkeys"]["stop"] = key
        self.ctx.save()
        self.app.apply_hotkeys()
        self.app.build()
