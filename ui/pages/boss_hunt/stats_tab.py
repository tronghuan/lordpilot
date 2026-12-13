"""stats_tab.py - tab Thống kê: mỗi tài khoản đã xuất quân đánh bao nhiêu boss mỗi loại / level."""

import time

import customtkinter as ctk

from core.i18n import tr
from features.boss_hunt import catalog
from ui import widgets as W

PERIODS = (("today", None), ("d7", 7), ("d30", 30), ("all", 0))


class StatsTab(ctk.CTkFrame):
    def __init__(self, parent, page):
        super().__init__(parent, fg_color="transparent")
        self.store = page.store
        self._version = None
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text=tr("bh_stats_title"), font=W.font(14, True)).pack(side="left")
        self.period = ctk.CTkSegmentedButton(top, values=[tr(f"bh_period_{k}") for k, _d in PERIODS],
                                             command=lambda _v: self.refresh(force=True))
        self.period.set(tr("bh_period_today"))
        self.period.pack(side="right")
        self.box = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12), wrap="none")
        self.box.pack(fill="both", expand=True, pady=(10, 0))
        self.refresh(force=True)

    def _since(self):
        label = self.period.get()
        key, days = next(p for p in PERIODS if tr(f"bh_period_{p[0]}") == label)
        if key == "today":
            t = time.localtime()
            return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
        return time.time() - days * 86400 if days else 0.0

    def refresh(self, force=False):
        if not force and self._version == self.store.stats.version:
            return
        self._version = self.store.stats.version
        summary = self.store.stats.summary(self._since())
        order = {c: i for i, c in enumerate(catalog.CATEGORIES)}
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        if not summary:
            self.box.insert("end", tr("bh_stats_empty") + "\n")
        for acc in sorted(summary, key=str.lower):
            rows = summary[acc]
            total = sum(e.count for e in rows.values())
            self.box.insert("end", f"{acc}  —  {tr('bh_stats_total', n=total)}\n")
            for (cat, lv), e in sorted(rows.items(), key=lambda kv: (order.get(kv[0][0], 99), -(kv[0][1] or 0))):
                armies = ", ".join(f"{tr('bh_army_short', n=a)}×{c}" for a, c in sorted(e.armies.items()))
                last = time.strftime("%d/%m %H:%M", time.localtime(e.last))
                self.box.insert("end", f"    {cat:<16} Lv.{lv or '?':<3} {e.count:>5}   {armies:<34} {last}\n")
            self.box.insert("end", "\n")
        self.box.configure(state="disabled")

    def tick(self):
        self.refresh()
