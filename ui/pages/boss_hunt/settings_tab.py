"""settings_tab.py - tab Ưu tiên & cài đặt của Săn boss."""

import customtkinter as ctk

from core.i18n import tr
from features.boss_hunt import catalog
from ui import widgets as W

NUMBERS = (("hunted_minutes", 5, 600), ("list_max_age", 0, 1440))


class SettingsTab(ctk.CTkFrame):
    def __init__(self, parent, page):
        super().__init__(parent, fg_color="transparent")
        self.store = page.store
        self.cfg = page.store.cfg

        pr = W.card(self)
        pr.pack(side="left", fill="both", expand=True)
        ctk.CTkLabel(pr, text=tr("bh_priority"), font=W.font(14, True), anchor="w").pack(fill="x", padx=12, pady=(10, 2))
        ctk.CTkLabel(pr, text=tr("bh_priority_hint"), font=W.font(11), text_color=W.MUTED, anchor="w",
                     justify="left", wraplength=520).pack(fill="x", padx=12)
        self.prio_var = ctk.BooleanVar(value=self.cfg["priority_on"])
        ctk.CTkSwitch(pr, text=tr("bh_priority_on"), variable=self.prio_var, command=self._prio_on).pack(anchor="w", padx=12, pady=6)
        add = ctk.CTkFrame(pr, fg_color="transparent")
        add.pack(fill="x", padx=12)
        self.add_menu = ctk.CTkOptionMenu(add, width=200, values=["—"])
        self.add_menu.pack(side="left")
        ctk.CTkButton(add, text="＋ " + tr("bh_add"), width=90, command=self._add).pack(side="left", padx=6)
        self.prio_list = ctk.CTkScrollableFrame(pr, fg_color="transparent")
        self.prio_list.pack(fill="both", expand=True, padx=8, pady=8)

        op = W.card(self, width=420)
        op.pack(side="left", fill="y", padx=(12, 0))
        ctk.CTkLabel(op, text=tr("bh_options"), font=W.font(14, True), anchor="w").pack(fill="x", padx=12, pady=(10, 6))
        self.vars = {}
        for key, lo, hi in NUMBERS:
            row = ctk.CTkFrame(op, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=3)
            ctk.CTkLabel(row, text=tr(f"bh_opt_{key}"), anchor="w", width=250, justify="left", wraplength=250).pack(side="left")
            v = ctk.StringVar(value=str(self.cfg[key]))
            e = ctk.CTkEntry(row, textvariable=v, width=70)
            e.pack(side="left")
            e.bind("<FocusOut>", lambda _e, k=key, lo=lo, hi=hi: self._num(k, lo, hi))
            v.trace_add("write", lambda *_a, k=key, lo=lo, hi=hi: self._num(k, lo, hi))
            self.vars[key] = v
        for key in ("label_check", "zoom_reset"):
            v = ctk.BooleanVar(value=self.cfg[key])
            ctk.CTkSwitch(op, text=tr(f"bh_opt_{key}"), variable=v,
                          command=lambda k=key, v=v: self._bool(k, v)).pack(anchor="w", padx=12, pady=4)
        row = ctk.CTkFrame(op, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(8, 2))
        ctk.CTkLabel(row, text=tr("bh_opt_server"), anchor="w", width=250).pack(side="left")
        self.server_var = ctk.StringVar(value=self.cfg["server"])
        ctk.CTkEntry(row, textvariable=self.server_var, width=70).pack(side="left")
        self.server_var.trace_add("write", lambda *_a: self._server())
        ctk.CTkLabel(op, text=tr("bh_opt_server_hint"), font=W.font(11), text_color=W.MUTED, anchor="w",
                     justify="left", wraplength=390).pack(fill="x", padx=12, pady=(0, 10))
        self.refresh()

    def refresh(self):
        for w in self.prio_list.winfo_children():
            w.destroy()
        prio = self.cfg["priority"]
        for i, cat in enumerate(prio):
            row = ctk.CTkFrame(self.prio_list, fg_color="transparent")
            row.pack(fill="x", pady=1)
            ctk.CTkLabel(row, text=f"{i + 1}.  {cat}", anchor="w", width=220).pack(side="left")
            for text, cmd in (("↑", lambda i=i: self._move(i, -1)), ("↓", lambda i=i: self._move(i, 1)),
                              ("✕", lambda i=i: self._remove(i))):
                ctk.CTkButton(row, text=text, width=32, height=26, command=cmd).pack(side="left", padx=2)
        if not prio:
            ctk.CTkLabel(self.prio_list, text=tr("bh_priority_empty"), text_color=W.MUTED, font=W.font(12)).pack(anchor="w")
        rest = [c for c in catalog.CATEGORIES if c not in prio]
        self.add_menu.configure(values=rest or ["—"])
        self.add_menu.set(rest[0] if rest else "—")

    def _add(self):
        cat = self.add_menu.get()
        if cat in catalog.LEVELS and cat not in self.cfg["priority"]:
            self.cfg["priority"].append(cat)
            self.store.save()
            self.refresh()

    def _move(self, i, step):
        p, j = self.cfg["priority"], i + step
        if 0 <= j < len(p):
            p[i], p[j] = p[j], p[i]
            self.store.save()
            self.refresh()

    def _remove(self, i):
        del self.cfg["priority"][i]
        self.store.save()
        self.refresh()

    def _prio_on(self):
        self.cfg["priority_on"] = bool(self.prio_var.get())
        self.store.save()

    def _num(self, key, lo, hi):
        try:
            v = int(self.vars[key].get())
        except ValueError:
            return
        if lo <= v <= hi and v != self.cfg[key]:
            self.cfg[key] = v
            self.store.save()

    def _bool(self, key, var):
        self.cfg[key] = bool(var.get())
        self.store.save()

    def _server(self):
        self.cfg["server"] = self.server_var.get().strip()
        self.store.save()
