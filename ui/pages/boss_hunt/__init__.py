"""Trang Săn boss: các tab Chạy / Tài khoản / Tọa độ boss / Ưu tiên & cài đặt / Thống kê."""

import customtkinter as ctk

import features.boss_hunt as bh
from core.i18n import tr
from ui import guide, widgets as W

TABS = ("run", "accounts", "coords", "settings", "stats")
_last_tab = None


class BossHuntPage(ctk.CTkFrame):
    def __init__(self, parent, app, tab=None):
        super().__init__(parent, fg_color="transparent")
        global _last_tab
        self.app = app
        self.store = bh.get_store(app.ctx)
        W.title(self, "⚔  " + tr("feat_boss_hunt"), tr("feat_boss_hunt_desc")).pack(fill="x")
        guide.attach(self, app, "boss_hunt")
        self.tabs = ctk.CTkTabview(self, command=self._on_tab)
        self.tabs.pack(fill="both", expand=True, pady=(6, 0))
        from ui.pages.boss_hunt.accounts_tab import AccountsTab
        from ui.pages.boss_hunt.coords_tab import CoordsTab
        from ui.pages.boss_hunt.run_tab import RunTab
        from ui.pages.boss_hunt.settings_tab import SettingsTab
        from ui.pages.boss_hunt.stats_tab import StatsTab
        classes = {"run": RunTab, "accounts": AccountsTab, "coords": CoordsTab, "settings": SettingsTab, "stats": StatsTab}
        self.views = {}
        for key in TABS:
            frame = self.tabs.add(tr(f"bh_tab_{key}"))
            view = classes[key](frame, self)
            view.pack(fill="both", expand=True)
            self.views[key] = view
        start = tab or _last_tab or ("accounts" if not self.store.accounts else "run")
        self.tabs.set(tr(f"bh_tab_{start}"))
        _last_tab = start

    def _current(self):
        label = self.tabs.get()
        return next((k for k in TABS if tr(f"bh_tab_{k}") == label), "run")

    def _on_tab(self):
        global _last_tab
        _last_tab = self._current()
        view = self.views[_last_tab]
        if hasattr(view, "load"):
            view.load()
        if hasattr(view, "refresh"):
            try:
                view.refresh(force=True)
            except TypeError:
                view.refresh()

    def tick(self):
        view = self.views.get(self._current())
        if view is not None and hasattr(view, "tick"):
            view.tick()
