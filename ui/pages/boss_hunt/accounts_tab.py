"""
accounts_tab.py - tab Tài khoản: danh sách tài khoản (1 tài khoản = 1 user Windows chạy game),
tọa độ thành, chọn loại + level boss cho từng đạo quân, ảnh ô tướng Ready / Waiting.
"""

import os
import tkinter.messagebox as mb

import customtkinter as ctk

from core import windows
from core.i18n import tr
from features.boss_hunt import catalog
from features.boss_hunt.store import ARMY_NUMBERS, Account, new_id
from ui import widgets as W
from version import APP_NAME

PIP_ON = ("#2563eb", "#2563eb")
PIP_OFF = ("gray78", "gray28")
PIPS_PER_LINE = 12           # loại "Boss" có 23 level -> xuống dòng


class AccountsTab(ctk.CTkFrame):
    def __init__(self, parent, page):
        super().__init__(parent, fg_color="transparent")
        self.page = page
        self.app = page.app
        self.store = page.store
        self.sel = 0
        self.army = 1
        self.pips = {}            # (loại, level) -> nút
        self._loading = False

        left = ctk.CTkFrame(self, width=250, fg_color=W.CARD, corner_radius=10)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        ctk.CTkLabel(left, text=tr("bh_accounts"), font=W.font(14, True)).pack(anchor="w", padx=10, pady=(10, 2))
        ctk.CTkLabel(left, text=tr("bh_accounts_hint"), font=W.font(11), text_color=W.MUTED, wraplength=230,
                     justify="left").pack(anchor="w", padx=10)
        self.list = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=4, pady=4)
        bar = ctk.CTkFrame(left, fg_color="transparent")
        bar.pack(fill="x", padx=6, pady=(0, 4))
        for text, cmd in (("＋", self.add), ("⧉", self.duplicate), ("↑", lambda: self.move(-1)),
                          ("↓", lambda: self.move(1)), ("🗑", self.delete)):
            ctk.CTkButton(bar, text=text, width=40, command=cmd).pack(side="left", padx=2)
        ctk.CTkButton(left, text="🔎  " + tr("bh_scan_games"), command=self.scan).pack(fill="x", padx=8, pady=(0, 10))

        self.right = ctk.CTkFrame(self, fg_color="transparent")
        self.right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self._build_editor()
        self.refresh_list()

    # ------------------------------------------------------------------ danh sách
    @property
    def acc(self):
        accs = self.store.accounts
        return accs[self.sel] if 0 <= self.sel < len(accs) else None

    def refresh_list(self):
        for w in self.list.winfo_children():
            w.destroy()
        for i, a in enumerate(self.store.accounts):
            mark = "✔" if a.enabled else "✖"
            ctk.CTkButton(self.list, text=f"{mark}  {a.name}", anchor="w", height=30,
                          fg_color=("gray75", "gray30") if i == self.sel else "transparent",
                          text_color=("gray10", "gray90"), hover_color=("gray80", "gray25"),
                          command=lambda i=i: self.select(i)).pack(fill="x", pady=1)
        if not self.store.accounts:
            ctk.CTkLabel(self.list, text=tr("bh_no_accounts"), font=W.font(12), text_color=W.MUTED,
                         wraplength=210, justify="left").pack(pady=10)
        self.load()

    def select(self, i):
        self.sel = i
        self.refresh_list()

    def _changed(self, relist=False):
        self.store.save()
        if relist:
            self.refresh_list()

    def add(self, acc=None):
        acc = acc or Account(new_id(), tr("bh_new_account", n=len(self.store.accounts) + 1))
        self.store.accounts.append(acc)
        self.sel = len(self.store.accounts) - 1
        self._changed(True)

    def duplicate(self):
        a = self.acc
        if a is None:
            return
        b = Account.from_json(a.to_json())
        b.id, b.name, b.user = new_id(), a.name + " (2)", ""
        self.add(b)

    def delete(self):
        a = self.acc
        if a is None or not mb.askyesno(APP_NAME, tr("bh_delete_account", name=a.name)):
            return
        self.store.accounts.remove(a)
        self.sel = max(0, self.sel - 1)
        self._changed(True)

    def move(self, step):
        accs, i = self.store.accounts, self.sel
        j = i + step
        if 0 <= i < len(accs) and 0 <= j < len(accs):
            accs[i], accs[j] = accs[j], accs[i]
            self.sel = j
            self._changed(True)

    def scan(self):
        """Mỗi game đang mở của user Windows chưa có trong danh sách -> thêm 1 tài khoản."""
        me = windows.current_user().lower()
        have = {(a.user or me).lower() for a in self.store.accounts}
        added = 0
        for w in windows.find_windows():
            u = (w.user or me)
            if u.lower() in have:
                continue
            have.add(u.lower())
            self.store.accounts.append(Account(new_id(), u, "" if u.lower() == me else u))
            added += 1
        if added:
            self.sel = len(self.store.accounts) - 1
            self._changed(True)
        mb.showinfo(APP_NAME, tr("bh_scan_result", n=added))

    # ------------------------------------------------------------------ chi tiết
    def _build_editor(self):
        r = self.right
        box = W.card(r)
        box.pack(fill="x")
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(row, text=tr("bh_name")).pack(side="left")
        self.name_var = ctk.StringVar()
        ctk.CTkEntry(row, textvariable=self.name_var, width=180).pack(side="left", padx=(6, 16))
        ctk.CTkLabel(row, text=tr("bh_win_user")).pack(side="left")
        self.user_box = ctk.CTkComboBox(row, width=170, values=[], command=lambda _v: self._save_fields())
        self.user_box.pack(side="left", padx=6)
        self.enabled_var = ctk.BooleanVar()
        ctk.CTkSwitch(row, text=tr("bh_enabled"), variable=self.enabled_var,
                      command=lambda: self._save_fields(relist=True)).pack(side="left", padx=12)

        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(0, 4))
        ctk.CTkLabel(row, text=tr("bh_city")).pack(side="left")
        self.cx, self.cy = ctk.StringVar(), ctk.StringVar()
        ctk.CTkEntry(row, textvariable=self.cx, width=70, placeholder_text="X").pack(side="left", padx=4)
        ctk.CTkEntry(row, textvariable=self.cy, width=70, placeholder_text="Y").pack(side="left", padx=4)
        ctk.CTkLabel(row, text=tr("bh_city_hint"), font=W.font(11), text_color=W.MUTED).pack(side="left", padx=8)
        self.win_label = ctk.CTkLabel(box, text="", font=W.font(12), text_color=W.MUTED, anchor="w")
        self.win_label.pack(fill="x", padx=12, pady=(0, 10))
        for v in (self.name_var, self.cx, self.cy):
            v.trace_add("write", lambda *_a: self._save_fields())
        self.user_box.bind("<FocusOut>", lambda _e: self._save_fields())

        arm = ctk.CTkFrame(r, fg_color="transparent")
        arm.pack(fill="x", pady=(10, 4))
        ctk.CTkLabel(arm, text=tr("bh_army"), font=W.font(14, True)).pack(side="left")
        self.army_seg = ctk.CTkSegmentedButton(arm, values=[str(n) for n in ARMY_NUMBERS], command=self._pick_army)
        self.army_seg.set("1")
        self.army_seg.pack(side="left", padx=8)
        ctk.CTkButton(arm, text=tr("bh_clear_army"), width=120, fg_color="gray40",
                      command=self._clear_army).pack(side="left", padx=4)
        self.copy_menu = ctk.CTkOptionMenu(arm, width=150, values=[tr("bh_copy_to", n=n) for n in ARMY_NUMBERS],
                                           command=self._copy_army)
        self.copy_menu.set(tr("bh_copy_army"))
        self.copy_menu.pack(side="left", padx=4)
        self.army_summary = ctk.CTkLabel(r, text="", font=W.font(12), text_color=W.MUTED, anchor="w",
                                         justify="left", wraplength=900)
        self.army_summary.pack(fill="x")

        state = ctk.CTkFrame(r, fg_color="transparent")
        state.pack(fill="x", pady=(2, 4))
        self.state_labels = {}
        for kind in ("Ready", "Waiting"):
            lbl = ctk.CTkLabel(state, text="", font=W.font(12), anchor="w")
            lbl.pack(side="left", padx=(0, 4))
            ctk.CTkButton(state, text="📷", width=36, command=lambda k=kind: self._capture_state(k)).pack(side="left", padx=(0, 14))
            self.state_labels[kind] = lbl
        ctk.CTkLabel(r, text=tr("bh_state_hint"), font=W.font(11), text_color=W.MUTED, anchor="w",
                     wraplength=900, justify="left").pack(fill="x")

        self.label_info = ctk.CTkLabel(r, text="", font=W.font(12), anchor="w", justify="left", wraplength=900)
        self.label_info.pack(fill="x", pady=(6, 0))
        lab = ctk.CTkFrame(r, fg_color="transparent")
        lab.pack(fill="x", pady=(2, 4))
        self.label_menu = ctk.CTkOptionMenu(lab, width=220, values=["—"])
        self.label_menu.pack(side="left", padx=(0, 6))
        self.label_btn = ctk.CTkButton(lab, text="📷  " + tr("bh_capture_label"), width=150, command=self._capture_label)
        self.label_btn.pack(side="left")
        self._label_keys = {}

        grid = ctk.CTkScrollableFrame(r, fg_color=W.CARD, corner_radius=10)
        grid.pack(fill="both", expand=True, pady=(4, 0))
        row = 0
        for cat, levels in catalog.CATALOG:
            ctk.CTkLabel(grid, text=cat, font=W.font(12), anchor="w", width=130).grid(row=row, column=0, sticky="w", padx=(8, 4), pady=2)
            ctk.CTkButton(grid, text=tr("bh_all"), width=44, height=24, font=W.font(11), fg_color="gray40",
                          command=lambda c=cat: self._toggle_row(c)).grid(row=row, column=1, padx=(0, 6))
            for j, lv in enumerate(levels):
                b = ctk.CTkButton(grid, text=str(lv), width=30, height=24, font=W.font(11), corner_radius=5,
                                  fg_color=PIP_OFF, text_color=("gray10", "gray90"),
                                  command=lambda c=cat, l=lv: self._toggle(c, l))
                b.grid(row=row + j // PIPS_PER_LINE, column=2 + j % PIPS_PER_LINE, padx=1, pady=2)
                self.pips[(cat, lv)] = b
            row += (len(levels) - 1) // PIPS_PER_LINE + 1

    def load(self):
        a = self.acc
        self._loading = True
        state = "normal" if a else "disabled"
        try:
            import features.launcher as lc
            me = windows.current_user()
            others = {w.user for w in windows.find_windows() if w.user}
            others |= {x["user"] for x in lc.cfg(self.app.ctx)["accounts"] if x.get("user")}
            users = [me] + sorted({u for u in others if u.lower() != me.lower()}, key=str.lower)
            self.user_box.configure(values=users)
            if a is None:
                self.name_var.set("")
                self.user_box.set("")
                self.cx.set("")
                self.cy.set("")
                self.win_label.configure(text="")
            else:
                self._fill(a, me)
        finally:
            self.user_box.configure(state=state)
            self._loading = False
        self._paint_army()

    def _fill(self, a, me):
        self.name_var.set(a.name)
        self.user_box.set(a.user or me)
        self.enabled_var.set(a.enabled)
        self.cx.set(str(a.city[0]) if a.city else "")
        self.cy.set(str(a.city[1]) if a.city else "")
        gw = windows.find_window_of_user(a.user)
        self.win_label.configure(text=tr("bh_window_found", w=gw.width, h=gw.height) if gw else tr("bh_window_none"),
                                 text_color=W.GREEN if gw else W.AMBER)

    def _save_fields(self, relist=False):
        a = self.acc
        if a is None or self._loading:
            return
        name = self.name_var.get().strip() or "?"
        user = self.user_box.get().strip()
        if user.lower() == windows.current_user().lower():
            user = ""
        try:
            city = (int(self.cx.get()), int(self.cy.get()))
            city = city if all(1 <= v <= 1199 for v in city) else None
        except ValueError:
            city = None
        renamed = name != a.name
        a.name, a.user, a.enabled, a.city = name, user, bool(self.enabled_var.get()), city
        self.store.save()
        if relist or renamed:
            self.after_idle(self._relist_keep_focus)

    def _relist_keep_focus(self):
        for w, a in zip(self.list.winfo_children(), self.store.accounts):
            try:
                w.configure(text=f"{'✔' if a.enabled else '✖'}  {a.name}")
            except Exception:
                pass

    # ------------------------------------------------------------------ đạo quân
    def _pick_army(self, value):
        self.army = int(value)
        self._paint_army()

    def _paint_army(self):
        a = self.acc
        chosen = a.armies.get(self.army, {}) if a else {}
        for (cat, lv), b in self.pips.items():
            b.configure(fg_color=PIP_ON if lv in chosen.get(cat, ()) else PIP_OFF,
                        text_color=("white", "white") if lv in chosen.get(cat, ()) else ("gray10", "gray90"),
                        state="normal" if a else "disabled")
        self.army_summary.configure(text=(a.army_summary(self.army) or tr("bh_army_empty")) if a else "")
        self._paint_labels(a)
        for kind, lbl in self.state_labels.items():
            ok = bool(a) and os.path.isfile(a.army_image(self.army, kind))
            lbl.configure(text=f"{'✔' if ok else '✖'} {tr('bh_state_' + kind.lower(), n=self.army)}",
                          text_color=W.GREEN if ok else W.MUTED)

    def _toggle(self, cat, lv):
        a = self.acc
        if a is None:
            return
        levels = a.armies[self.army].setdefault(cat, set())
        levels.symmetric_difference_update({lv})
        if not levels:
            del a.armies[self.army][cat]
        self.store.save()
        self._paint_army()

    def _toggle_row(self, cat):
        a = self.acc
        if a is None:
            return
        chosen = a.armies[self.army]
        if set(chosen.get(cat, ())) == set(catalog.LEVELS[cat]):
            chosen.pop(cat, None)
        else:
            chosen[cat] = set(catalog.LEVELS[cat])
        self.store.save()
        self._paint_army()

    def _clear_army(self):
        a = self.acc
        if a is not None:
            a.armies[self.army] = {}
            self.store.save()
            self._paint_army()

    def _copy_army(self, label):
        self.copy_menu.set(tr("bh_copy_army"))
        a = self.acc
        if a is None:
            return
        n = next(n for n in ARMY_NUMBERS if tr("bh_copy_to", n=n) == label)
        if n != self.army:
            a.armies[n] = {c: set(lv) for c, lv in a.armies[self.army].items()}
            self.store.save()

    def _capture_state(self, kind):
        a = self.acc
        if a is None:
            return
        from ui.capture_tool import CaptureTool
        n = self.army

        def save(crop, size):
            self.store.save_army_image(a, n, kind, crop, size)
            self._paint_army()

        CaptureTool(self, tr("bh_state_" + kind.lower(), n=n), save)

    # ------------------------------------------------------------------ ảnh nhãn boss
    def _paint_labels(self, a):
        """Ảnh nhãn của mọi (loại, level) tài khoản đang chọn: ✖ = chưa có ở ngôn ngữ game hiện tại."""
        ctx = self.app.ctx
        lang = ctx.game_lang()
        keys = sorted({(c, lv) for ch in (a.armies.values() if a else []) for c, lvs in ch.items() for lv in lvs},
                      key=lambda k: (catalog.CATEGORIES.index(k[0]), k[1]))
        self._label_keys = {}
        missing = 0
        for c, lv in keys:
            have = bool(ctx.lib.files("boss_hunt", catalog.label_name(c, lv), lang, fallback=False))
            missing += not have
            self._label_keys[f"{'✔' if have else '✖'} {c} Lv.{lv}"] = (c, lv)
        values = sorted(self._label_keys, key=lambda t: (t[0] == "✔", list(self._label_keys).index(t)))
        if not values:
            self.label_info.configure(text=tr("bh_labels_none"), text_color=W.MUTED)
            self.label_menu.configure(values=["—"], state="disabled")
            self.label_menu.set("—")
            self.label_btn.configure(state="disabled")
            return
        self.label_info.configure(text=tr("bh_labels_missing", n=missing, lang=tr(f"lang_{lang}")) if missing
                                  else tr("bh_labels_ok", lang=tr(f"lang_{lang}")),
                                  text_color=W.AMBER if missing else W.GREEN)
        self.label_menu.configure(values=values, state="normal")
        if self.label_menu.get() not in values:
            self.label_menu.set(values[0])
        self.label_btn.configure(state="normal")

    def _capture_label(self):
        key = self._label_keys.get(self.label_menu.get())
        if key is None:
            return
        from ui.capture_tool import CaptureTool
        ctx = self.app.ctx
        name, lang = catalog.label_name(*key), ctx.game_lang()

        def save(crop, size):
            ctx.lib.save_user("boss_hunt", name, lang, crop, size)
            self._paint_army()

        CaptureTool(self, tr("bh_label_title", name=f"{key[0]} Lv.{key[1]}"), save)
