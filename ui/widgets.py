"""widgets.py - màu, font, vài widget nhỏ dùng chung cho các trang."""

import customtkinter as ctk

GREEN = "#16a34a"
GREEN_HOVER = "#15803d"
RED = "#dc2626"
RED_HOVER = "#b91c1c"
AMBER = "#d97706"
MUTED = ("gray40", "gray65")
CARD = ("gray92", "gray17")
SIDEBAR = ("gray88", "gray12")

STATE_STYLE = {
    "ok": ("✔", "#16a34a"),
    "warn": ("!", "#d97706"),
    "fail": ("✖", "#dc2626"),
    "info": ("i", "#2563eb"),
    "run": ("…", "#6b7280"),
}


def font(size=14, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


def title(parent, text, sub=""):
    box = ctk.CTkFrame(parent, fg_color="transparent")
    ctk.CTkLabel(box, text=text, font=font(22, True), anchor="w").pack(fill="x")
    if sub:
        ctk.CTkLabel(box, text=sub, font=font(13), text_color=MUTED, anchor="w", justify="left",
                     wraplength=900).pack(fill="x", pady=(2, 0))
    return box


def badge(parent, state, size=28):
    sym, color = STATE_STYLE.get(state, STATE_STYLE["info"])
    return ctk.CTkLabel(parent, text=sym, width=size, height=size, corner_radius=size // 2,
                        fg_color=color, text_color="white", font=font(14, True))


def card(parent, **kw):
    return ctk.CTkFrame(parent, fg_color=CARD, corner_radius=10, **kw)
