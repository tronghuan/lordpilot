"""
bot_page.py - khung chung cho trang 1 bot đơn giản (Viking, Quà VIP, Rally, Chào Mỹ Nhân):
tiêu đề, nút Bắt đầu / Dừng, vùng cài đặt riêng (self.body), dòng trạng thái, log của tính năng.
Trang con định nghĩa: build_body(), start_bot() (trả về Job hoặc None), refresh() (mỗi giây).
"""

import logging
import time
import tkinter.messagebox as mb

import customtkinter as ctk

from core import jobs, logs, screen_check
from core.i18n import tr
from ui import guide, widgets as W
from version import APP_NAME


class BotPage(ctk.CTkFrame):
    feature_id = ""
    icon = ""
    module = None           # module tính năng: running(), stop(), JOB_NAME
    exclusive = True        # False: chạy cùng bot dùng chuột khác được (tự hoãn việc cần chuột)

    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.ctx = app.ctx
        self.lines = logs.collect(self.module.log.name)
        self._seen = 0
        self._next = 0.0
        W.title(self, f"{self.icon}  {tr('feat_' + self.feature_id)}", tr(f"feat_{self.feature_id}_desc")).pack(fill="x")
        guide.attach(self, app, self.feature_id)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(10, 6))
        self.start_btn = ctk.CTkButton(bar, text="▶  " + tr("bh_start"), width=140, height=36, font=W.font(15, True),
                                       fg_color=W.GREEN, hover_color=W.GREEN_HOVER, command=self._start)
        self.start_btn.pack(side="left")
        self.stop_btn = ctk.CTkButton(bar, text="■  " + tr("bh_stop"), width=110, height=36, font=W.font(15, True),
                                      fg_color=W.RED, hover_color=W.RED_HOVER, command=self.module.stop)
        self.stop_btn.pack(side="left", padx=8)
        self.bar = bar
        if self.feature_id not in screen_check.SKIP:
            self.check_btn = ctk.CTkButton(bar, text="🔍  " + tr("sc_button"), width=160, command=self._screen_check)
            self.check_btn.pack(side="left")
        ctk.CTkLabel(bar, text=tr("bh_stop_key", key=self.ctx.settings["hotkeys"]["stop"]), font=W.font(12),
                     text_color=W.MUTED).pack(side="right")

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="x")
        self.build_body()
        self.status = ctk.CTkLabel(self, text="", font=W.font(12), text_color=W.MUTED, anchor="w", justify="left",
                                   wraplength=980)
        self.status.pack(fill="x", pady=(6, 2))
        self.box = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12), wrap="none", height=160)
        self.box.pack(fill="both", expand=True)
        self.box.tag_config("warn", foreground="#d97706")
        self.box.tag_config("err", foreground="#dc2626")
        self._fill_log()
        self._buttons()

    # ------------------------------------------------------------------ cho trang con
    def build_body(self):
        pass

    def start_bot(self):
        return None

    def refresh(self):
        pass

    # ------------------------------------------------------------------ chung
    def _start(self):
        other = jobs.mouse_conflict(self.module.JOB_NAME) if self.exclusive else None
        if other:
            mb.showwarning(APP_NAME, tr("job_conflict", name=tr(f"feat_{other}")))
            return
        if self.module.running():
            return
        self.ctx.save()
        self.lines.clear()
        self._seen = 0
        self.box.delete("1.0", "end")
        self.start_bot()
        self._buttons()

    def _screen_check(self):
        """Chụp các cửa sổ game, chấm điểm ảnh mẫu của tính năng này (không click); kết quả ra log của trang."""
        self.check_btn.configure(state="disabled", text=tr("searching"))

        def done(res):
            n, problems = res
            self.check_btn.configure(state="normal", text="🔍  " + tr("sc_button"))
            if not n:
                self.status.configure(text=tr("sc_no_game"))
            elif problems:
                mb.showwarning(APP_NAME, tr("sc_bad", p=problems))
            else:
                self.status.configure(text=tr("sc_ok", n=n))

        def err(e):
            self.check_btn.configure(state="normal", text="🔍  " + tr("sc_button"))
            mb.showerror(APP_NAME, str(e))

        self.app.run_bg(lambda: screen_check.check_all(self.ctx, self.feature_id, self.module.log), done, err)

    def _buttons(self):
        run = self.module.running()
        self.start_btn.configure(state="disabled" if run else "normal")
        self.stop_btn.configure(state="normal" if run else "disabled")

    def _fill_log(self):
        lines = list(self.lines)
        if len(lines) < self._seen:
            self.box.delete("1.0", "end")
            self._seen = 0
        new = lines[self._seen:]
        for lvl, line in new:
            tag = "err" if lvl >= logging.ERROR else ("warn" if lvl >= logging.WARNING else None)
            self.box.insert("end", line + "\n", tag)
        if new:
            self.box.see("end")
        self._seen = len(lines)

    def tick(self):
        self._fill_log()
        if time.time() >= self._next:
            self._next = time.time() + 1.0
            self._buttons()
            self.refresh()
