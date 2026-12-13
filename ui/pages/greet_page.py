"""greet_page.py - Chào Mỹ Nhân trên mọi cửa sổ game đang mở."""

import tkinter.messagebox as mb

import customtkinter as ctk

import features.greet as gr
from core import windows
from core.i18n import tr
from features.common import game_label
from ui import widgets as W
from ui.pages.bot_page import BotPage
from version import APP_NAME


class GreetPage(BotPage):
    feature_id = "greet"
    icon = "💐"
    module = gr

    def build_body(self):
        self.cfg = gr.cfg(self.ctx)
        ctk.CTkLabel(self.body, text=tr("gr_hint"), font=W.font(12), text_color=W.MUTED, anchor="w", justify="left",
                     wraplength=980).pack(fill="x", pady=(0, 6))
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkLabel(row, text=tr("gr_interval")).pack(side="left")
        self.iv = ctk.StringVar(value=str(self.cfg["interval"]))
        ctk.CTkEntry(row, textvariable=self.iv, width=60).pack(side="left", padx=6)
        self.iv.trace_add("write", lambda *_a: self._interval())

    def _interval(self):
        try:
            n = int(self.iv.get())
        except ValueError:
            return
        if 3 <= n <= 600:
            self.cfg["interval"] = n
            self.ctx.save()

    def start_bot(self):
        if not windows.find_windows():
            mb.showwarning(APP_NAME, tr("chk_running_none"))
            return None
        return gr.start(self.ctx)

    def refresh(self):
        bot = gr.current if gr.running() else None
        if bot:
            lines = [f"{u}: {tr('gr_greets', n=n)} — {st}" for u, n, st in bot.snapshot()]
        else:
            lines = [tr("rl_window", user=game_label(gw)) for gw in windows.find_windows()] or [tr("chk_running_none")]
        self.status.configure(text="\n".join(lines))
