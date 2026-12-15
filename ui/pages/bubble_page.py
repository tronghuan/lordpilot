"""bubble_page.py - Theo dõi bóng: cài đặt, bảng thời gian còn lại của từng game (đếm ngược từng giây),
tự mở game để kiểm tra (chọn tài khoản), kiểm tra ngay tất cả / từng game."""

import datetime as dt
import time
import tkinter.messagebox as mb

import customtkinter as ctk

import features.bubble as bb
import features.launcher as lc
from core import windows
from core.i18n import L, tr
from ui import widgets as W
from ui.pages.bot_page import BotPage
from version import APP_NAME

NUMBERS = (("warn_hours", 1, 72), ("check_min", 1, 60), ("remind_min", 5, 600))
AUTO_NUMBERS = (("every_h", 1, 48), ("max_games", 1, 10))
KIND_COLOR = {"8hours": "#9333ea", "1day": "#ea580c", "3days": "#ca8a04"}
LEVEL_COLOR = {"ok": W.GREEN, "warn": W.AMBER, "none": W.RED, "unknown": "gray45"}
WEEKDAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]


def _when(ts):
    t = dt.datetime.fromtimestamp(ts)
    day = L(WEEKDAYS[t.weekday()], t.strftime("%a"))
    return f"{t:%H:%M} {day} {t:%d/%m}"


class BubblePage(BotPage):
    feature_id = "bubble"
    icon = "🕊"
    module = bb
    exclusive = False

    def build_body(self):
        self.cfg = bb.cfg(self.ctx)
        ctk.CTkLabel(self.body, text=tr("bb_hint"), font=W.font(12), text_color=W.MUTED, anchor="w", justify="left",
                     wraplength=980).pack(fill="x", pady=(0, 6))
        box = W.card(self.body)
        box.pack(fill="x")
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(10, 4))
        self._numbers(row, NUMBERS)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=4)
        self.open_var = ctk.BooleanVar(value=self.cfg["auto_open"])
        ctk.CTkSwitch(row, text=tr("bb_auto_open"), variable=self.open_var,
                      command=lambda: self._flag("auto_open", self.open_var)).pack(side="left", padx=(0, 16))
        self._numbers(row, AUTO_NUMBERS)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(4, 10))
        self.auto_var = ctk.BooleanVar(value=self.cfg["auto_start"])
        ctk.CTkSwitch(row, text=tr("bb_auto_start"), variable=self.auto_var,
                      command=lambda: self._flag("auto_start", self.auto_var)).pack(side="left")
        ctk.CTkButton(row, text="🔍  " + tr("bb_check_all"), width=190, command=lambda: self._check(None)).pack(side="left", padx=12)
        ctk.CTkLabel(row, text=tr("bb_purple"), font=W.font(11), text_color=W.MUTED).pack(side="left", padx=6)

        self.table = W.card(self.body)
        self.table.pack(fill="x", pady=(8, 0))
        self._rows = {}
        self._users = None

    def _numbers(self, row, items):
        for key, lo, hi in items:
            ctk.CTkLabel(row, text=tr(f"bb_{key}")).pack(side="left", padx=(0, 4))
            v = ctk.StringVar(value=str(self.cfg[key]))
            ctk.CTkEntry(row, textvariable=v, width=50).pack(side="left", padx=(0, 16))
            v.trace_add("write", lambda *_a, k=key, v=v, lo=lo, hi=hi: self._num(k, v, lo, hi))

    def _num(self, key, var, lo, hi):
        try:
            n = int(var.get())
        except ValueError:
            return
        if lo <= n <= hi:
            self.cfg[key] = n
            self.ctx.save()

    def _flag(self, key, var):
        self.cfg[key] = bool(var.get())
        self.ctx.save()

    def _check(self, user):
        bb.check_now(user)
        if not bb.running():
            self._start()

    def start_bot(self):
        if not windows.find_windows() and not self.cfg["auto_open"] and not bb._forced:
            mb.showwarning(APP_NAME, tr("bb_need_game"))
            return None
        return bb.start(self.ctx)

    # ------------------------------------------------------------------ bảng
    def _accounts(self):
        """{user chữ thường: user} các tài khoản mở game được (dòng ở Mở game nhiều tài khoản)."""
        out = {}
        for acc in lc.all_rows(self.ctx):
            user = acc["user"] or windows.current_user()
            if lc.is_me(acc["user"]) or acc.get("pw"):
                out[user.lower()] = user
        return out

    def _build_table(self, users, accounts):
        for w in self.table.winfo_children():
            w.destroy()
        self._rows = {}
        heads = ("bb_col_auto", "bb_col_game", "bb_col_kind", "bb_col_left", "bb_col_until", "bb_col_next", "bb_col_note", "")
        widths = (60, 150, 100, 160, 130, 130, 260, 90)
        for j, (h, wd) in enumerate(zip(heads, widths)):
            ctk.CTkLabel(self.table, text=tr(h) if h else "", width=wd, anchor="w", font=W.font(12, True),
                         text_color=W.MUTED).grid(row=0, column=j, padx=(12 if j == 0 else 4, 4), pady=(8, 2), sticky="w")
        if not users:
            ctk.CTkLabel(self.table, text=tr("bb_empty"), anchor="w", text_color=W.MUTED).grid(
                row=1, column=0, columnspan=8, padx=12, pady=(2, 10), sticky="w")
        for i, u in enumerate(users, 1):
            cells = {}
            if u.lower() in accounts:
                v = ctk.BooleanVar(value=self.cfg["accounts"].get(u.lower(), True))
                ctk.CTkCheckBox(self.table, text="", width=24, variable=v,
                                command=lambda u=u, v=v: self._pick(u, v)).grid(row=i, column=0, padx=(24, 4), pady=3, sticky="w")
            for j, key in enumerate(("game", "kind", "left", "until", "next", "note"), 1):
                wd = widths[j]
                if key == "kind":
                    c = ctk.CTkLabel(self.table, text="", width=wd - 10, corner_radius=6, text_color="white", font=W.font(12, True))
                else:
                    c = ctk.CTkLabel(self.table, text="", width=wd, anchor="w",
                                     font=W.font(16, True) if key == "left" else W.font(12))
                c.grid(row=i, column=j, padx=4, pady=3, sticky="w")
                cells[key] = c
            cells["game"].configure(text=u, font=W.font(13, True))
            ctk.CTkButton(self.table, text=tr("bb_check"), width=80, height=26,
                          command=lambda u=u: self._check(u)).grid(row=i, column=7, padx=(4, 12), pady=3)
            self._rows[u] = cells
        self._users = users

    def _pick(self, user, var):
        self.cfg["accounts"][user.lower()] = bool(var.get())
        self.ctx.save()

    def refresh(self):
        state = bb.load_state()
        accounts = self._accounts()
        users = sorted({bb.find_entry(state, u) for u in accounts.values()} | set(state), key=str.lower)
        if users != self._users:
            self._build_table(users, accounts)
        bot = bb.current if bb.running() else None
        notes = bot.snapshot() if bot else {}
        now = time.time()
        for u in users:
            e, cells = state.get(u, {}), self._rows[u]
            lv = bb.level(e, self.cfg["warn_hours"], now)
            kind = e.get("kind") if e.get("state") == "on" else None
            cells["kind"].configure(text=bb.kind_name(kind) if kind else (tr("bb_none") if lv == "none" else tr("bb_unknown")),
                                    fg_color=KIND_COLOR.get(kind, W.RED if lv == "none" else "gray45"))
            exp = e.get("expires") if kind else None
            if lv == "none":
                cells["left"].configure(text=tr("bb_none"), text_color=W.RED)
                cells["until"].configure(text="")
            elif exp:
                cells["left"].configure(text=bb.fmt_left(exp - now), text_color=LEVEL_COLOR[lv])
                cells["until"].configure(text=_when(exp))
            else:
                cells["left"].configure(text=tr("bb_not_read"), text_color="gray50")
                cells["until"].configure(text="")
            auto = self.cfg["auto_open"] and u.lower() in accounts and self.cfg["accounts"].get(u.lower(), True)
            if auto:
                due = max(bb.next_due(e, self.cfg["every_h"], self.cfg["warn_hours"]), e.get("retry_at", 0))
                cells["next"].configure(text=tr("bb_now") if due <= now else _when(due))
            else:
                cells["next"].configure(text="")
            seen = e.get("checked") or e.get("seen")
            note = notes.get(u) or (tr("bb_seen", t=_when(seen)) if seen else "")
            cells["note"].configure(text=note, text_color=W.MUTED)
        self.status.configure(text="" if bot or not self.cfg["auto_open"] else tr("bb_press_start"))
