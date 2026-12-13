"""tavern_page.py - Quay tướng: tướng cần tuyển, tự mua, giới hạn gem, cửa sổ game, số liệu lượt chạy."""

import tkinter.messagebox as mb

import customtkinter as ctk

import features.tavern as tv
from core import windows
from core.i18n import tr
from features.common import game_label
from ui import widgets as W
from ui.pages.bot_page import BotPage
from version import APP_NAME

NUMBERS = (("burst", 1, 50), ("click_gap", 0.1, 5.0), ("gem_per_refresh", 0, 10000), ("gem_limit", 0, 10_000_000))


class TavernPage(BotPage):
    feature_id = "tavern"
    icon = "🎲"
    module = tv

    def build_body(self):
        self.cfg = tv.cfg(self.ctx)
        self.state = tv.load_state()
        ctk.CTkLabel(self.body, text=tr("tv_hint"), font=W.font(12), text_color=W.MUTED, anchor="w", justify="left",
                     wraplength=980).pack(fill="x", pady=(0, 6))
        top = ctk.CTkFrame(self.body, fg_color="transparent")
        top.pack(fill="x")

        tg = W.card(top)
        tg.pack(side="left", fill="both", expand=True)
        ctk.CTkLabel(tg, text=tr("tv_targets"), font=W.font(14, True), anchor="w").pack(fill="x", padx=12, pady=(10, 2))
        self.tlist = ctk.CTkFrame(tg, fg_color="transparent")
        self.tlist.pack(fill="x", padx=8)
        row = ctk.CTkFrame(tg, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(4, 10))
        ctk.CTkButton(row, text="＋ " + tr("tv_add_target"), width=130, command=self._add_target).pack(side="left")
        ctk.CTkButton(row, text=tr("tv_reset_counts"), width=150, fg_color="gray40", command=self._reset).pack(side="left", padx=6)
        self._draw_targets()

        op = W.card(top)
        op.pack(side="left", fill="y", padx=(12, 0))
        self.buy_var = ctk.BooleanVar(value=self.cfg["auto_buy"])
        ctk.CTkSwitch(op, text=tr("tv_auto_buy"), variable=self.buy_var,
                      command=lambda: self._set("auto_buy", bool(self.buy_var.get()))).pack(anchor="w", padx=12, pady=(10, 4))
        for key, lo, hi in NUMBERS:
            r = ctk.CTkFrame(op, fg_color="transparent")
            r.pack(fill="x", padx=12, pady=2)
            ctk.CTkLabel(r, text=tr(f"tv_{key}"), anchor="w", width=190).pack(side="left")
            v = ctk.StringVar(value=str(self.cfg[key]))
            ctk.CTkEntry(r, textvariable=v, width=80).pack(side="left")
            v.trace_add("write", lambda *_a, k=key, v=v, lo=lo, hi=hi: self._num(k, v, lo, hi))
        r = ctk.CTkFrame(op, fg_color="transparent")
        r.pack(fill="x", padx=12, pady=(6, 10))
        ctk.CTkLabel(r, text=tr("tv_window"), anchor="w", width=190).pack(side="left")
        users = [""] + [game_label(w) for w in windows.find_windows()]
        self.win_menu = ctk.CTkOptionMenu(r, width=140, values=[tr("tv_largest")] + users[1:], command=self._window)
        self.win_menu.set(self.cfg["user"] or tr("tv_largest"))
        self.win_menu.pack(side="left")

    # ------------------------------------------------------------------ tướng cần tuyển
    def _draw_targets(self):
        for w in self.tlist.winfo_children():
            w.destroy()
        got = self.state["recruited"]
        for i, t in enumerate(self.cfg["targets"]):
            name, need = ctk.StringVar(value=t["name"]), ctk.StringVar(value=str(t["need"]))
            ctk.CTkEntry(self.tlist, textvariable=name, width=220).grid(row=i, column=0, padx=4, pady=2)
            ctk.CTkEntry(self.tlist, textvariable=need, width=50).grid(row=i, column=1, padx=4)
            ctk.CTkLabel(self.tlist, text=tr("tv_got", n=got.get(t["name"], 0)), width=110, anchor="w").grid(row=i, column=2, padx=4)
            ctk.CTkButton(self.tlist, text="✕", width=30, fg_color="gray40",
                          command=lambda i=i: self._del_target(i)).grid(row=i, column=3, padx=4)
            name.trace_add("write", lambda *_a, t=t, v=name: self._tset(t, "name", v.get().strip()))
            need.trace_add("write", lambda *_a, t=t, v=need: self._tneed(t, v))

    def _tset(self, t, key, value):
        t[key] = value
        self.ctx.save()

    def _tneed(self, t, var):
        try:
            n = int(var.get())
        except ValueError:
            return
        if 1 <= n <= 99:
            self._tset(t, "need", n)

    def _add_target(self):
        self.cfg["targets"].append({"name": "", "need": 1})
        self.ctx.save()
        self._draw_targets()

    def _del_target(self, i):
        del self.cfg["targets"][i]
        self.ctx.save()
        self._draw_targets()

    def _reset(self):
        if mb.askyesno(APP_NAME, tr("tv_reset_confirm")):
            self.state["recruited"] = {}
            tv.save_state(self.state)
            self._draw_targets()

    # ------------------------------------------------------------------ cài đặt
    def _set(self, key, value):
        self.cfg[key] = value
        self.ctx.save()

    def _num(self, key, var, lo, hi):
        try:
            v = float(var.get()) if isinstance(lo, float) else int(var.get())
        except ValueError:
            return
        if lo <= v <= hi:
            self._set(key, v)

    def _window(self, label):
        self._set("user", "" if label == tr("tv_largest") else label)

    def start_bot(self):
        if not windows.find_windows():
            mb.showwarning(APP_NAME, tr("chk_running_none"))
            return None
        return tv.start(self.ctx)

    def refresh(self):
        bot = tv.current if tv.current is not None else None
        if bot is None:
            self.status.configure(text="")
            return
        s = bot.stats()
        self.status.configure(text=tr("tv_stats", r=s["refreshes"], g=s["gems"], k=s["skipped"], m=int(s["elapsed"] // 60),
                                      per=f"{s['per']:.2f}") + ("" if not bot.status else f"  —  {bot.status}"))
        if not tv.running():
            self.state = tv.load_state()
