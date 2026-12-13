"""black_market_page.py - Chợ Đen: ảnh nút bắt buộc, chọn món muốn mua, chỉ thử / mua thật, giới hạn."""

import re
import tkinter.messagebox as mb

import customtkinter as ctk

import features.black_market as bm
from core import windows
from core.i18n import tr
from ui import widgets as W
from ui.pages.bot_page import BotPage
from version import APP_NAME

NUMBERS = (("max_refresh", 0, 10000), ("max_buys", 0, 10000))


class BlackMarketPage(BotPage):
    feature_id = "black_market"
    icon = "🛒"
    module = bm

    def build_body(self):
        self.cfg = bm.cfg(self.ctx)
        self.lib = self.ctx.lib
        ctk.CTkLabel(self.body, text=tr("bm_hint"), font=W.font(12), text_color=W.MUTED, anchor="w", justify="left",
                     wraplength=980).pack(fill="x", pady=(0, 6))
        top = ctk.CTkFrame(self.body, fg_color="transparent")
        top.pack(fill="x")

        op = W.card(top)
        op.pack(side="left", fill="y")
        self.dry_var = ctk.BooleanVar(value=self.cfg["dry_run"])
        ctk.CTkSwitch(op, text=tr("bm_dry_run"), variable=self.dry_var, command=self._dry).pack(anchor="w", padx=12, pady=(10, 4))
        for key, lo, hi in NUMBERS:
            r = ctk.CTkFrame(op, fg_color="transparent")
            r.pack(fill="x", padx=12, pady=2)
            ctk.CTkLabel(r, text=tr(f"bm_{key}"), anchor="w", width=200).pack(side="left")
            v = ctk.StringVar(value=str(self.cfg[key]))
            ctk.CTkEntry(r, textvariable=v, width=70).pack(side="left")
            v.trace_add("write", lambda *_a, k=key, v=v, lo=lo, hi=hi: self._num(k, v, lo, hi))
        self.req = ctk.CTkFrame(op, fg_color="transparent")
        self.req.pack(fill="x", padx=12, pady=(8, 10))
        self._draw_required()

        it = W.card(top)
        it.pack(side="left", fill="both", expand=True, padx=(12, 0))
        ctk.CTkLabel(it, text=tr("bm_items"), font=W.font(14, True), anchor="w").pack(fill="x", padx=12, pady=(10, 2))
        self.items = ctk.CTkScrollableFrame(it, fg_color="transparent", height=170)
        self.items.pack(fill="x", padx=8)
        row = ctk.CTkFrame(it, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(4, 10))
        ctk.CTkButton(row, text="📷  " + tr("bm_add_icon"), width=170, command=lambda: self._capture_item("icons")).pack(side="left")
        ctk.CTkButton(row, text="📷  " + tr("bm_add_price"), width=170, command=lambda: self._capture_item("prices")).pack(side="left", padx=6)
        self._draw_items()

    # ------------------------------------------------------------------ ảnh bắt buộc
    def _draw_required(self):
        for w in self.req.winfo_children():
            w.destroy()
        lang = self.ctx.game_lang()
        for name in ("Refresh", "BuyConfirm"):
            ok = bool(self.lib.files(bm.FEATURE, name, lang, fallback=False))
            r = ctk.CTkFrame(self.req, fg_color="transparent")
            r.pack(fill="x", pady=2)
            ctk.CTkLabel(r, text=("✔ " if ok else "✖ ") + tr(f"bm_tpl_{name}"), anchor="w", width=200,
                         text_color=W.GREEN if ok else W.AMBER).pack(side="left")
            ctk.CTkButton(r, text="📷", width=36, command=lambda n=name: self._capture(n, n)).pack(side="left")

    def _capture(self, name, title):
        from ui.capture_tool import CaptureTool
        lang = self.ctx.game_lang()

        def save(crop, size):
            self.lib.save_user(bm.FEATURE, name, lang, crop, size)
            self._draw_required()
            self._draw_items()

        CaptureTool(self, tr("bm_capture_title", name=tr(f"bm_tpl_{title}") if title in ("Refresh", "BuyConfirm") else title), save)

    # ------------------------------------------------------------------ món muốn mua
    def _draw_items(self):
        for w in self.items.winfo_children():
            w.destroy()
        names = bm.item_names(self.lib)
        for i, n in enumerate(names):
            v = ctk.BooleanVar(value=bm.enabled(self.cfg, n))
            kind = tr("bm_kind_icon") if "/icons/" in n else tr("bm_kind_price")
            ctk.CTkCheckBox(self.items, text=f"{n.split('/')[-1]}   ({kind})", variable=v,
                            command=lambda n=n, v=v: self._item(n, v)).grid(row=i, column=0, sticky="w", pady=1)
        if not names:
            ctk.CTkLabel(self.items, text=tr("bm_no_items"), text_color=W.AMBER).grid(row=0, column=0)

    def _item(self, name, var):
        self.cfg["items"][name] = bool(var.get())
        self.ctx.save()

    def _capture_item(self, kind):
        dlg = ctk.CTkInputDialog(text=tr("bm_item_name"), title=APP_NAME)
        name = re.sub(r"[^\w\- ]+", "", (dlg.get_input() or "")).strip().replace(" ", "-")
        if name:
            self._capture(f"items/{kind}/{name}", name)

    # ------------------------------------------------------------------ cài đặt
    def _dry(self):
        if not self.dry_var.get() and not mb.askyesno(APP_NAME, tr("bm_real_confirm")):
            self.dry_var.set(True)
            return
        self.cfg["dry_run"] = bool(self.dry_var.get())
        self.ctx.save()

    def _num(self, key, var, lo, hi):
        try:
            n = int(var.get())
        except ValueError:
            return
        if lo <= n <= hi:
            self.cfg[key] = n
            self.ctx.save()

    def start_bot(self):
        if not windows.find_windows():
            mb.showwarning(APP_NAME, tr("chk_running_none"))
            return None
        if not self.lib.files(bm.FEATURE, "Refresh", self.ctx.game_lang()):
            mb.showwarning(APP_NAME, tr("bm_need_refresh"))
            return None
        return bm.start(self.ctx)

    def refresh(self):
        bot = bm.current
        if bot is not None:
            self.status.configure(text=tr("bm_stats", r=bot.refreshes, b=bot.buys)
                                  + (f"  —  {bot.status}" if bot.status else "")
                                  + ("  " + tr("bm_dry_tag") if self.cfg["dry_run"] else ""))
