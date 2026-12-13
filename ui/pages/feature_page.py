"""
feature_page.py
===============
Trang của 1 tính năng. Tính năng chưa chuyển sang app mới -> hiện mô tả, đợt phát hành
và tình trạng ảnh mẫu (vi/en) để người dùng chuẩn bị trước.
"""

import customtkinter as ctk

from core.i18n import tr
from ui import widgets as W


class FeaturePage(ctk.CTkFrame):
    def __init__(self, parent, app, feature):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        f = feature
        W.title(self, f"{f.icon}  {tr(f.name_key)}", tr(f.desc_key)).pack(fill="x")

        box = W.card(self)
        box.pack(fill="x", pady=14)
        ctk.CTkLabel(box, text="🚧  " + tr("feature_soon", wave=f.wave), font=W.font(16, True),
                     text_color=W.AMBER, anchor="w").pack(fill="x", padx=14, pady=(12, 2))
        ctk.CTkLabel(box, text=tr("feature_new_sub" if f.new else "feature_soon_sub"), font=W.font(13), text_color=W.MUTED, anchor="w",
                     justify="left", wraplength=880).pack(fill="x", padx=14, pady=(0, 12))

        plan = tr(f"feat_{f.id}_plan")
        if plan != f"feat_{f.id}_plan":
            p = W.card(self)
            p.pack(fill="x", pady=(0, 14))
            ctk.CTkLabel(p, text=tr("feature_plan"), font=W.font(15, True), anchor="w").pack(fill="x", padx=14, pady=(12, 2))
            ctk.CTkLabel(p, text=plan, font=W.font(13), anchor="w", justify="left",
                         wraplength=880).pack(fill="x", padx=14, pady=(0, 12))

        if f.has_templates:
            lib = app.ctx.lib
            names = lib.names(f.id)
            t = W.card(self)
            t.pack(fill="x")
            ctk.CTkLabel(t, text=tr("feature_templates"), font=W.font(15, True), anchor="w").pack(fill="x", padx=14, pady=(12, 4))
            for lang in ("vi", "en"):
                miss = len(lib.missing(f.id, lang))
                have = len(names) - miss
                color = W.GREEN if not miss else W.AMBER
                ctk.CTkLabel(t, text=tr("feature_tpl_line", lang=tr(f"lang_{lang}"), have=have, total=len(names)),
                             font=W.font(13), text_color=color, anchor="w").pack(fill="x", padx=14)
            ctk.CTkButton(t, text=tr("fix_templates"), width=180,
                          command=lambda: app.show("templates", feature=f.id)).pack(anchor="w", padx=14, pady=12)
