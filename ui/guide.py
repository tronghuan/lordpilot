"""
guide.py - hướng dẫn từng tính năng: bảng mở cạnh cửa sổ chính (chuẩn bị / các bước có ảnh / lỗi hay gặp / video)
+ dòng nhắc "Lần đầu dùng? Xem hướng dẫn" ở đầu trang (ẩn sau khi đã xem / bấm Ẩn).
Nội dung: core/guides.py (đi kèm app, cập nhật từ xa không cần build).
"""

import os
import threading
import webbrowser

import customtkinter as ctk

from core import guides
from core.i18n import L
from ui import widgets as W
from version import APP_NAME

PANEL_W = 470
IMG_W = PANEL_W - 60


def _seen(ctx):
    return ctx.settings.setdefault("guides_seen", [])


def mark_seen(ctx, fid):
    seen = _seen(ctx)
    if fid not in seen:
        seen.append(fid)
        ctx.save()


def attach(parent, app, fid):
    """Đặt dưới tiêu đề trang: lần đầu -> thẻ nhắc nổi bật; đã xem -> nút nhỏ "📖 Hướng dẫn". None nếu chưa có nội dung."""
    g = guides.feature(fid)
    if not g:
        return None
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", pady=(6, 0))
    if fid in _seen(app.ctx):
        ctk.CTkButton(row, text="📖  " + L("Hướng dẫn", "Guide"), width=120, height=26, fg_color="gray40",
                      command=lambda: open_guide(app, fid)).pack(side="right")
        return row
    card = W.card(row)
    card.pack(fill="x")
    mins = g.get("minutes") or 2
    ctk.CTkLabel(card, text="💡  " + L(f"Lần đầu dùng? Xem hướng dẫn {mins} phút - làm theo từng bước có ảnh.",
                                      f"First time here? Read the {mins}-minute guide - step by step with pictures."),
                 font=W.font(13, True), anchor="w").pack(side="left", padx=12, pady=8)

    def hide():
        mark_seen(app.ctx, fid)
        row.destroy()

    ctk.CTkButton(card, text=L("Ẩn", "Hide"), width=60, fg_color="gray40", command=hide).pack(side="right", padx=(4, 10))
    ctk.CTkButton(card, text="📖  " + L("Xem hướng dẫn", "Open the guide"), width=150, fg_color=W.GREEN,
                  hover_color=W.GREEN_HOVER, command=lambda: (open_guide(app, fid), hide())).pack(side="right")
    return row


_open = {}


def open_guide(app, fid):
    w = _open.get(fid)
    if w is not None and w.winfo_exists():
        w.lift()
        return w
    mark_seen(app.ctx, fid)
    _open[fid] = GuideWindow(app, fid)
    return _open[fid]


class GuideWindow(ctk.CTkToplevel):
    def __init__(self, app, fid):
        super().__init__(app)
        self.app = app
        g = guides.feature(fid) or {}
        self.title(f"{APP_NAME} - " + guides.text(g.get("title"), fid))
        self._place()
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(12, 4))
        ctk.CTkLabel(head, text="📖  " + guides.text(g.get("title"), fid), font=W.font(17, True),
                     wraplength=PANEL_W - 40, justify="left", anchor="w").pack(fill="x")
        video = guides.safe_url(g.get("video"))
        ctk.CTkButton(head, text="🎬  " + (L("Xem video hướng dẫn", "Watch the video") if video else L("Video hướng dẫn (sắp có)", "Video guide (coming soon)")),
                      width=10, state="normal" if video else "disabled", fg_color="#dc2626" if video else "gray40",
                      command=lambda: webbrowser.open(video)).pack(anchor="w", pady=(6, 0))
        body = ctk.CTkScrollableFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=6, pady=(4, 10))
        self.body = body
        intro = guides.text(g.get("intro"))
        if intro:
            self._para(intro)
        if g.get("prep"):
            self._head(L("Chuẩn bị", "Before you start"))
            for p in g["prep"]:
                self._para("•  " + guides.text(p))
        if g.get("steps"):
            self._head(L("Các bước", "Steps"))
            for i, st in enumerate(g["steps"], 1):
                self._para(f"{i}.  " + guides.text(st.get("text")), bold_prefix=True)
                if st.get("image"):
                    self._image(st["image"])
        if g.get("faq"):
            self._head(L("Lỗi hay gặp", "Common problems"))
            for f in g["faq"]:
                self._para("❓  " + guides.text(f.get("q")), bold=True)
                self._para(guides.text(f.get("a")), indent=26)
        links = getattr(app, "remote", None) and app.remote.links()
        if links:
            self._head(L("Cần giúp?", "Need help?"))
            from ui.update_ui import link_buttons
            box = ctk.CTkFrame(body, fg_color="transparent")
            box.pack(fill="x", padx=10, pady=(2, 10))
            link_buttons(box, links, side="left", padx=(0, 6))
        self.after(50, self.lift)

    def _place(self):
        """Mở sát bên phải cửa sổ chính nếu còn chỗ, không thì đè lên mép phải."""
        try:
            self.app.update_idletasks()
            x, y = self.app.winfo_rootx(), self.app.winfo_rooty()
            w, h = self.app.winfo_width(), self.app.winfo_height()
            sw = self.app.winfo_screenwidth()
            px = x + w + 8 if x + w + PANEL_W + 8 <= sw else max(0, x + w - PANEL_W)
            self.geometry(f"{PANEL_W}x{max(560, h - 40)}+{px}+{max(0, y - 30)}")
        except Exception:
            self.geometry(f"{PANEL_W}x760")

    def _head(self, t):
        ctk.CTkLabel(self.body, text=t, font=W.font(15, True), anchor="w").pack(fill="x", padx=10, pady=(14, 4))

    def _para(self, t, bold=False, bold_prefix=False, indent=10):
        ctk.CTkLabel(self.body, text=t, font=W.font(13, bold), anchor="w", justify="left",
                     wraplength=PANEL_W - 50 - indent).pack(fill="x", padx=(indent, 10), pady=2)

    def _image(self, name):
        holder = ctk.CTkLabel(self.body, text=L("(đang tải ảnh…)", "(loading picture…)"), text_color=W.MUTED)
        holder.pack(padx=10, pady=(2, 8), anchor="w")

        def work():
            path = guides.image_path(name)
            self.app.call_ui(lambda: self._show_image(holder, path))
        threading.Thread(target=work, daemon=True).start()

    def _show_image(self, holder, path):
        if not holder.winfo_exists():
            return
        if not path:
            holder.configure(text=L("(chưa có ảnh)", "(no picture)"))
            return
        try:
            from PIL import Image
            im = Image.open(path)
            im.thumbnail((IMG_W, 600))
            img = ctk.CTkImage(light_image=im, dark_image=im, size=im.size)
            holder.configure(text="", image=img, cursor="hand2")
            holder.bind("<Button-1>", lambda _e: os.startfile(path))       # bấm ảnh -> xem to
        except Exception:
            holder.configure(text=L("(không mở được ảnh)", "(could not open the picture)"))

