"""viking_page.py - Solo Viking: mỗi tài khoản (chung với Săn boss) bật/tắt, chế độ, level đánh tiếp / tối đa."""

import os

import customtkinter as ctk

import features.viking as vk
from core.i18n import tr
from features.boss_hunt import get_store
from ui import widgets as W
from ui.pages.bot_page import BotPage


class VikingPage(BotPage):
    feature_id = "viking"
    icon = "🛡"
    module = vk

    def build_body(self):
        self.store = get_store(self.ctx)
        self.cfg = vk.cfg(self.ctx)
        ctk.CTkLabel(self.body, text=tr("vk_hint"), font=W.font(12), text_color=W.MUTED, anchor="w", justify="left",
                     wraplength=980).pack(fill="x", pady=(0, 6))
        self.table = W.card(self.body)
        self.table.pack(fill="x")
        heads = ("vk_col_on", "bh_col_account", "vk_col_mode", "vk_col_next", "vk_col_max", "vk_col_ready", "bh_col_status")
        for j, k in enumerate(heads):
            ctk.CTkLabel(self.table, text=tr(k), font=W.font(12, True), anchor="w").grid(row=0, column=j, sticky="w", padx=8, pady=(6, 2))
        self.table.grid_columnconfigure(6, weight=1)
        self.rows = {}
        for i, acc in enumerate(self.store.accounts, 1):
            v = vk.acc_cfg(self.cfg, acc)
            on = ctk.BooleanVar(value=v["on"])
            ctk.CTkSwitch(self.table, text="", width=40, variable=on,
                          command=lambda v=v, on=on: self._set(v, "on", bool(on.get()))).grid(row=i, column=0, padx=8)
            ctk.CTkLabel(self.table, text=acc.name, anchor="w", width=140).grid(row=i, column=1, sticky="w", padx=8)
            mode = ctk.CTkOptionMenu(self.table, width=100, values=[m.capitalize() for m in vk.MODES],
                                     command=lambda val, a=acc, v=v: self._mode(a, v, val))
            mode.set(v["mode"].capitalize())
            mode.grid(row=i, column=2, padx=8, pady=2)
            n0, m0 = vk.levels(v)
            nxt, mx = ctk.StringVar(value=str(n0)), ctk.StringVar(value=str(m0))   # gán lúc tạo: CTkEntry vẽ đúng
            for col, var, idx in ((3, nxt, 0), (4, mx, 1)):
                e = ctk.CTkEntry(self.table, textvariable=var, width=60)
                e.grid(row=i, column=col, padx=8)
                var.trace_add("write", lambda *_a, v=v, var=var, idx=idx: self._level(v, var, idx))
            ready = os.path.isfile(acc.army_image(1, "Ready"))
            ctk.CTkLabel(self.table, text="✔" if ready else "✖ " + tr("vk_need_ready"), anchor="w",
                         text_color=W.GREEN if ready else W.AMBER).grid(row=i, column=5, sticky="w", padx=8)
            st = ctk.CTkLabel(self.table, text="", anchor="w", font=W.font(12), text_color=W.MUTED)
            st.grid(row=i, column=6, sticky="w", padx=8)
            self.rows[acc.id] = (v, nxt, mx, st)
        if not self.store.accounts:
            ctk.CTkLabel(self.table, text=tr("vk_no_accounts"), text_color=W.AMBER).grid(row=1, column=0, columnspan=7, padx=8, pady=8)

    def _set(self, v, key, value):
        v[key] = value
        self.ctx.save()

    def _load_levels(self, acc_id):
        v, nxt, mx, _st = self.rows[acc_id]
        n, m = vk.levels(v)
        nxt.set(str(n))
        mx.set(str(m))

    def _mode(self, acc, v, label):
        v["mode"] = label.lower()
        self.ctx.save()
        self._load_levels(acc.id)

    def _level(self, v, var, idx):
        try:
            n = int(var.get())
        except ValueError:
            return
        if 1 <= n <= vk.MAX_LEVEL + 1 and vk.levels(v)[idx] != n:
            vk.levels(v)[idx] = n
            self.ctx.save()

    def start_bot(self):
        return vk.start(self.ctx)

    def refresh(self):
        bot = vk.current if vk.running() else None
        snap = bot.snapshot() if bot else {}
        for acc_id, (v, nxt, mx, st) in self.rows.items():
            st.configure(text=snap.get(acc_id, "") if bot else ("" if v["on"] else tr("vk_off")))
            if bot and acc_id in snap and nxt.get() != str(vk.levels(v)[0]):
                nxt.set(str(vk.levels(v)[0]))
        n = sum(1 for v, *_ in self.rows.values() if v["on"])
        self.status.configure(text=tr("vk_summary", n=n))
