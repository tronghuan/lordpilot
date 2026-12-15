"""rallies_page.py - Tham gia rally: tùy chọn, ảnh người tổ chức (SvS), trạng thái từng cửa sổ game."""

import os
import tkinter.messagebox as mb

import customtkinter as ctk

import features.rallies as rl
from core import windows
from core.i18n import tr
from features.common import game_label
from ui import widgets as W
from ui.pages.bot_page import BotPage
from version import APP_NAME

NUMBERS = (("max_marches", 1, 10), ("poll", 5, 600), ("full_wait", 5, 600))


class RalliesPage(BotPage):
    feature_id = "rallies"
    icon = "🤝"
    module = rl

    def build_body(self):
        self.cfg = rl.cfg(self.ctx)
        ctk.CTkLabel(self.body, text=tr("rl_hint"), font=W.font(12), text_color=W.MUTED, anchor="w", justify="left",
                     wraplength=980).pack(fill="x", pady=(0, 6))
        box = W.card(self.body)
        box.pack(fill="x")
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(10, 4))
        self.vars = {}
        for key, lo, hi in NUMBERS:
            ctk.CTkLabel(row, text=tr(f"rl_{key}")).pack(side="left", padx=(0, 4))
            v = ctk.StringVar(value=str(self.cfg[key]))
            ctk.CTkEntry(row, textvariable=v, width=50).pack(side="left", padx=(0, 16))
            v.trace_add("write", lambda *_a, k=key, v=v, lo=lo, hi=hi: self._num(k, v, lo, hi))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=4)
        self.one_var = ctk.BooleanVar(value=self.cfg["one_soldier"])
        ctk.CTkSwitch(row, text=tr("rl_one_soldier"), variable=self.one_var,
                      command=lambda: (self.cfg.update(one_soldier=bool(self.one_var.get())), self.ctx.save())).pack(side="left")
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(4, 10))
        self.svs_var = ctk.BooleanVar(value=self.cfg["svs"])
        ctk.CTkSwitch(row, text=tr("rl_svs"), variable=self.svs_var, command=self._svs).pack(side="left")
        ctk.CTkButton(row, text="📷  " + tr("rl_add_rallier"), width=170, command=self.add_rallier).pack(side="left", padx=12)
        ctk.CTkButton(row, text="📂", width=36, fg_color="gray40",
                      command=lambda: (os.makedirs(rl.RALLIER_DIR, exist_ok=True), os.startfile(rl.RALLIER_DIR))).pack(side="left")
        self.rallier_label = ctk.CTkLabel(row, text="", font=W.font(12), anchor="w")
        self.rallier_label.pack(side="left", padx=10)
        self._show_ralliers()

    def _num(self, key, var, lo, hi):
        try:
            n = int(var.get())
        except ValueError:
            return
        if lo <= n <= hi:
            self.cfg[key] = n
            self.ctx.save()

    def _svs(self):
        self.cfg["svs"] = bool(self.svs_var.get())
        self.ctx.save()

    def _show_ralliers(self):
        names = list(rl.ralliers())
        self.rallier_label.configure(text=tr("rl_ralliers", names=", ".join(names)) if names else tr("rl_no_ralliers"),
                                     text_color=W.MUTED if names else W.AMBER)

    def add_rallier(self):
        from ui.capture_tool import CaptureTool
        dialog = ctk.CTkInputDialog(text=tr("rl_rallier_name"), title=APP_NAME)
        name = (dialog.get_input() or "").strip()
        if not name:
            return

        def save(crop, _size):
            rl.save_rallier(name, crop)
            self._show_ralliers()

        CaptureTool(self, tr("rl_capture_title", name=name), save)

    def start_bot(self):
        if not windows.find_windows():
            mb.showwarning(APP_NAME, tr("chk_running_none"))
            return None
        if self.cfg["svs"] and not rl.ralliers():
            mb.showwarning(APP_NAME, tr("rl_no_ralliers"))
        return rl.start(self.ctx)

    def refresh(self):
        bot = rl.current if rl.running() else None
        if bot:
            lines = [f"{u}: {tr('rl_joined', n=n)} — {st}" for u, n, st in bot.snapshot()]
        else:
            lines = [tr("rl_window", user=game_label(gw)) for gw in windows.find_windows()] or [tr("chk_running_none")]
        self.status.configure(text="\n".join(lines))
