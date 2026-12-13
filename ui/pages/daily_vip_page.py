"""daily_vip_page.py - Quà VIP hằng ngày: chọn tài khoản, lịch Windows, chạy thử, kết quả hôm nay."""

import re
import tkinter.messagebox as mb

import customtkinter as ctk

import features.daily_vip as dv
import features.launcher as lc
from core.i18n import tr
from ui import widgets as W
from ui.pages.bot_page import BotPage
from version import APP_NAME

RESULT_TEXT = {"OK": ("dv_res_ok", W.GREEN), "SKIP": ("dv_res_skip", W.AMBER), "FAIL": ("dv_res_fail", W.RED)}


class DailyVipPage(BotPage):
    feature_id = "daily_vip"
    icon = "🎁"
    module = dv

    def build_body(self):
        self.cfg = dv.cfg(self.ctx)
        self.start_btn.configure(text="▶  " + tr("dv_run_now"), width=200)
        ctk.CTkButton(self.bar, text=tr("dv_force"), width=200, fg_color="gray40",
                      command=lambda: self._start_with(force=True)).pack(side="left")

        sch = W.card(self.body)
        sch.pack(fill="x", pady=(0, 8))
        row = ctk.CTkFrame(sch, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(row, text=tr("dv_time")).pack(side="left")
        self.time_var = ctk.StringVar(value=self.cfg["time"])
        ctk.CTkEntry(row, textvariable=self.time_var, width=70).pack(side="left", padx=6)
        ctk.CTkLabel(row, text=tr("dv_end")).pack(side="left", padx=(12, 0))
        self.end_var = ctk.StringVar(value=self.cfg["end"])
        ctk.CTkEntry(row, textvariable=self.end_var, width=70).pack(side="left", padx=6)
        for var, key in ((self.time_var, "time"), (self.end_var, "end")):
            var.trace_add("write", lambda *_a, var=var, key=key: self._hhmm(var, key))
        self.close_var = ctk.BooleanVar(value=self.cfg["close_after"])
        ctk.CTkSwitch(row, text=tr("dv_close_after"), variable=self.close_var,
                      command=lambda: self._set("close_after", bool(self.close_var.get()))).pack(side="left", padx=16)
        row = ctk.CTkFrame(sch, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(0, 10))
        ctk.CTkButton(row, text="📅  " + tr("dv_install"), width=230, command=self.install).pack(side="left")
        ctk.CTkButton(row, text=tr("dv_uninstall"), width=110, fg_color="gray40", command=self.uninstall).pack(side="left", padx=6)
        self.task_label = ctk.CTkLabel(row, text=tr("searching"), font=W.font(12), anchor="w", text_color=W.MUTED)
        self.task_label.pack(side="left", padx=10)
        ctk.CTkLabel(sch, text=tr("dv_hint"), font=W.font(11), text_color=W.MUTED, anchor="w", justify="left",
                     wraplength=960).pack(fill="x", padx=12, pady=(0, 10))

        self.table = W.card(self.body)
        self.table.pack(fill="x")
        for j, k in enumerate(("vk_col_on", "lc_win_user", "dv_col_vc", "dv_col_today")):
            ctk.CTkLabel(self.table, text=tr(k), font=W.font(12, True), anchor="w").grid(row=0, column=j, sticky="w", padx=8, pady=(6, 2))
        self.table.grid_columnconfigure(3, weight=1)
        self.today = {}
        for i, acc in enumerate(lc.all_rows(self.ctx), 1):
            ac = dv.acc_cfg(self.cfg, acc["id"])
            on, vc = ctk.BooleanVar(value=ac["on"]), ctk.BooleanVar(value=ac["vien_chinh"])
            ctk.CTkSwitch(self.table, text="", width=40, variable=on,
                          command=lambda ac=ac, on=on: self._acc(ac, "on", on)).grid(row=i, column=0, padx=8)
            ctk.CTkLabel(self.table, text=acc["user"], anchor="w", width=160).grid(row=i, column=1, sticky="w", padx=8)
            ctk.CTkCheckBox(self.table, text="", width=24, variable=vc,
                            command=lambda ac=ac, vc=vc: self._acc(ac, "vien_chinh", vc)).grid(row=i, column=2, padx=8)
            lbl = ctk.CTkLabel(self.table, text="", anchor="w", font=W.font(12))
            lbl.grid(row=i, column=3, sticky="w", padx=8)
            self.today[acc["user"].lower()] = lbl
        self.app.run_bg(dv.task_next_run, self._show_task, lambda e: None)

    # ------------------------------------------------------------------ cài đặt
    def _set(self, key, value):
        self.cfg[key] = value
        self.ctx.save()

    def _acc(self, ac, key, var):
        ac[key] = bool(var.get())
        self.ctx.save()

    def _hhmm(self, var, key):
        v = var.get().strip()
        if re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", v):
            self._set(key, v)

    def _show_task(self, next_run):
        self.task_label.configure(text=tr("dv_task_on", t=next_run) if next_run else tr("dv_task_off"),
                                  text_color=W.GREEN if next_run else W.AMBER)

    def install(self):
        def done(_r):
            self.app.run_bg(dv.task_next_run, self._show_task, lambda e: None)
            mb.showinfo(APP_NAME, tr("dv_installed", t=self.cfg["time"]))
        self.app.run_bg(lambda: dv.install_task(self.cfg["time"]), done,
                        lambda e: mb.showerror(APP_NAME, f"{tr('dv_install_fail')}\n{e}"))

    def uninstall(self):
        self.app.run_bg(dv.uninstall_task, lambda _r: self._show_task(None), lambda e: None)

    # ------------------------------------------------------------------ chạy
    def _start_with(self, force):
        self._force = force
        self._start()

    def start_bot(self):
        force = getattr(self, "_force", False)
        self._force = False
        if not mb.askyesno(APP_NAME, tr("dv_confirm_now")):
            return None
        return dv.start(self.ctx, now=True, force=force)

    def refresh(self):
        rows = {r["user"].lower(): r for r in dv.history()}
        for user, lbl in self.today.items():
            r = rows.get(user)
            if r:
                key, color = RESULT_TEXT.get(r["result"], ("dv_res_fail", W.RED))
                lbl.configure(text=f"{r['time']}  {tr(key)}  {r['note']}", text_color=color)
            else:
                lbl.configure(text=tr("dv_not_yet"), text_color=W.MUTED)
        self.status.configure(text=tr("dv_running") if dv.running() else "")
