"""
home.py
=======
Trang chủ = hướng dẫn lần đầu dạng checklist: app tự kiểm tra máy (game đã cài, game đang
mở, tỉ lệ, ngôn ngữ game, ảnh mẫu, thư mục dữ liệu). Mục nào chưa ổn có nút sửa ngay.
"""

import os
import tkinter.messagebox as mb
from tkinter import filedialog

import customtkinter as ctk

from core import windows
from core.i18n import L, tr
from ui import update_ui, widgets as W
from version import APP_NAME


class HomePage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.ctx = app.ctx
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        W.title(top, tr("home_title", app=APP_NAME), tr("home_sub")).pack(side="left", fill="x", expand=True)
        self.recheck_btn = ctk.CTkButton(top, text="⟳  " + tr("home_recheck"), width=160, height=38,
                                         font=W.font(14, True), command=self.recheck)
        self.recheck_btn.pack(side="right", anchor="n")
        links = app.remote.links() if hasattr(app, "remote") else []
        if links:                                   # vd Nhóm Zalo LordPilot (cấu hình từ xa)
            box = ctk.CTkFrame(self, fg_color="transparent")
            box.pack(fill="x", pady=(10, 0))
            ctk.CTkLabel(box, text=L("Cộng đồng:", "Community:"), font=W.font(13, True)).pack(side="left", padx=(0, 8))
            update_ui.link_buttons(box, links, side="left", padx=(0, 6))

        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True, pady=(12, 0))
        last = getattr(app, "last_checks", None)
        if last:
            self.render(last)
        else:
            self.recheck()

    # ------------------------------------------------------------------ kiểm tra
    def recheck(self):
        for w in self.list.winfo_children():
            w.destroy()
        row = W.card(self.list)
        row.pack(fill="x", pady=4)
        W.badge(row, "run").pack(side="left", padx=12, pady=12)
        ctk.CTkLabel(row, text=tr("home_checking"), font=W.font(15)).pack(side="left")
        self.recheck_btn.configure(state="disabled")
        self.app.set_status(tr("home_checking"))
        self.app.run_bg(self.ctx.run_checks, self._done, self._failed)

    def _done(self, checks):
        self.app.last_checks = checks
        self.app.set_status("")
        if self.winfo_exists():
            self.render(checks)

    def _failed(self, e):
        self.app.set_status("")
        if self.winfo_exists():
            self.recheck_btn.configure(state="normal")
            mb.showerror(APP_NAME, str(e))

    def render(self, checks):
        self.recheck_btn.configure(state="normal")
        for w in self.list.winfo_children():
            w.destroy()
        bad = [c for c in checks if c.state in ("fail", "warn")]
        summary = W.card(self.list)
        summary.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(summary, text=tr("home_all_ok") if not bad else tr("home_some_bad", n=len(bad)),
                     font=W.font(16, True), text_color=W.GREEN if not bad else W.AMBER,
                     anchor="w").pack(fill="x", padx=14, pady=10)
        for c in checks:
            self._row(c)

    def _row(self, c):
        row = W.card(self.list)
        row.pack(fill="x", pady=4)
        W.badge(row, c.state).pack(side="left", padx=12, pady=12, anchor="n")
        text = ctk.CTkFrame(row, fg_color="transparent")
        text.pack(side="left", fill="x", expand=True, pady=8)
        ctk.CTkLabel(text, text=c.title, font=W.font(15, True), anchor="w").pack(fill="x")
        if c.detail:
            ctk.CTkLabel(text, text=c.detail, font=W.font(13), text_color=W.MUTED, anchor="w",
                         justify="left", wraplength=760).pack(fill="x")
        for label, action in self._fixes(c):
            ctk.CTkButton(row, text=label, width=150, command=action).pack(side="right", padx=10, pady=10, anchor="n")

    def _fixes(self, c):
        out = []
        if c.fix == "choose_exe" or c.id == "installed":
            out.append((tr("fix_choose_exe"), self.choose_exe))
        if c.fix == "launch_game":
            out.append((tr("fix_launch"), self.launch))
        if c.fix == "restore":
            out.append((tr("fix_restore"), lambda: self.restore(c.extra.get("windows", []))))
        if c.fix == "templates":
            missing = c.extra.get("missing", {})
            first = next(iter(missing), None)
            out.append((tr("fix_templates"),
                        lambda: self.app.show("templates", feature=first, only_missing=True)))
        if c.fix == "templates_core":
            out.append((tr("fix_capture_probe"), lambda: self.app.show("templates", feature="core")))
        if c.fix == "settings":
            out.append((tr("fix_settings"), lambda: self.app.show("settings")))
        if c.id == "data":
            out.append((tr("open_folder"), lambda: os.startfile(c.detail)))
        return out

    # ------------------------------------------------------------------ sửa
    def choose_exe(self):
        path = filedialog.askopenfilename(title=tr("fix_choose_exe"),
                                          filetypes=[("evony.exe / launcher.exe", "*.exe"), ("*", "*.*")])
        if not path:
            return
        if not self.ctx.set_manual_exe(path):
            mb.showerror(APP_NAME, tr("exe_invalid"))
            return
        self.recheck()

    def launch(self):
        try:
            exe = self.ctx.launch_game()
            self.app.set_status(tr("launched", exe=exe))
        except Exception as e:
            mb.showerror(APP_NAME, str(e))
            return
        self.after(15000, lambda: self.winfo_exists() and self.recheck())

    def restore(self, wins):
        for w in wins:
            if w.minimized:
                windows.restore(w)
        self.recheck()
