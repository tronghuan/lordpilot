"""
capture_tool.py
===============
Công cụ chụp ảnh mẫu: chụp cửa sổ game (không cần đưa game lên trước), người dùng kéo
chuột khoanh vùng -> trả về ảnh cắt đúng pixel thật + kích thước cửa sổ lúc chụp.
"""

import tkinter as tk
import tkinter.messagebox as mb

import cv2
import customtkinter as ctk
from PIL import Image, ImageTk

from core import capture, windows
from core.i18n import tr
from ui import widgets as W
from version import APP_NAME

VIEW_W, VIEW_H = 1180, 640


class CaptureTool(ctk.CTkToplevel):
    def __init__(self, master, title, on_save):
        super().__init__(master)
        self.title(title)
        self.on_save = on_save
        self.wins = windows.find_windows()
        self.gw = None
        self.img = None            # ảnh chụp gốc (BGR)
        self.f = 1.0               # tỉ lệ hiển thị
        self.sel = None            # (x0, y0, x1, y1) tọa độ ảnh gốc
        self._start = None
        self._photo = self._zoom_photo = None

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(top, text=tr("cap_hint"), font=W.font(13), anchor="w", justify="left",
                     wraplength=760).pack(side="left", fill="x", expand=True)
        labels = [self._win_label(w) for w in self.wins]
        self.win_menu = ctk.CTkOptionMenu(top, width=260, values=labels or ["—"], command=self._pick_window)
        self.win_menu.pack(side="right", padx=6)
        ctk.CTkButton(top, text="📷  " + tr("cap_retake"), width=130, command=self.take).pack(side="right")

        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.pack(fill="both", expand=True, padx=12)
        self.canvas = tk.Canvas(mid, width=VIEW_W, height=VIEW_H, bg="#111", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(side="left")
        side = ctk.CTkFrame(mid, width=220)
        side.pack(side="left", fill="y", padx=(10, 0))
        ctk.CTkLabel(side, text=tr("cap_preview"), font=W.font(13, True)).pack(pady=(10, 4))
        self.zoom = tk.Label(side, bg="#222")
        self.zoom.pack(padx=8)
        self.info = ctk.CTkLabel(side, text="", font=W.font(12), justify="left")
        self.info.pack(pady=8)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=12, pady=10)
        self.save_btn = ctk.CTkButton(bottom, text="💾  " + tr("cap_save"), width=160, state="disabled",
                                      fg_color=W.GREEN, hover_color=W.GREEN_HOVER, command=self.save)
        self.save_btn.pack(side="right")
        ctk.CTkButton(bottom, text=tr("cancel"), width=110, fg_color="gray40", command=self.destroy).pack(side="right", padx=8)

        self.canvas.bind("<ButtonPress-1>", self._down)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._up)

        self.transient(master)
        self.after(50, self.grab_set)
        if not self.wins:
            mb.showwarning(APP_NAME, tr("chk_running_none"), parent=self)
            self.after(10, self.destroy)
            return
        self.gw = max(self.wins, key=lambda w: w.width * w.height)
        self.win_menu.set(self._win_label(self.gw))
        self.take()

    @staticmethod
    def _win_label(w):
        return f"{w.user or '?'}  {w.width}x{w.height}"

    def _pick_window(self, label):
        for w in self.wins:
            if self._win_label(w) == label:
                self.gw = w
                self.take()
                return

    def take(self):
        if self.gw is None:
            return
        gw = windows.refresh(self.gw)
        if gw is None:
            mb.showerror(APP_NAME, tr("cap_window_gone"), parent=self)
            return
        if gw.minimized:
            gw = windows.restore(gw)
        self.gw = gw
        img = capture.capture(gw)
        if img is None:
            mb.showerror(APP_NAME, tr("chk_capture_fail"), parent=self)
            return
        self.img = img
        h, w = img.shape[:2]
        self.f = min(VIEW_W / w, VIEW_H / h, 1.0)
        rgb = cv2.cvtColor(cv2.resize(img, (int(w * self.f), int(h * self.f)), interpolation=cv2.INTER_AREA),
                           cv2.COLOR_BGR2RGB)
        self._photo = ImageTk.PhotoImage(Image.fromarray(rgb))
        self.canvas.delete("all")
        self.canvas.config(width=rgb.shape[1], height=rgb.shape[0])
        self.canvas.create_image(0, 0, image=self._photo, anchor="nw")
        self.sel = None
        self.save_btn.configure(state="disabled")
        self.info.configure(text=tr("cap_window_size", w=w, h=h))
        self.zoom.configure(image="")

    # ------------------------------------------------------------------ khoanh vùng
    def _down(self, e):
        self._start = (e.x, e.y)
        self.canvas.delete("sel")

    def _drag(self, e):
        if not self._start:
            return
        self.canvas.delete("sel")
        self.canvas.create_rectangle(*self._start, e.x, e.y, outline="#22c55e", width=2, tags="sel")

    def _up(self, e):
        if not self._start or self.img is None:
            return
        x0, y0 = self._start
        self._start = None
        h, w = self.img.shape[:2]
        a = [int(min(x0, e.x) / self.f), int(min(y0, e.y) / self.f),
             int(max(x0, e.x) / self.f), int(max(y0, e.y) / self.f)]
        a = [max(0, min(w, a[0])), max(0, min(h, a[1])), max(0, min(w, a[2])), max(0, min(h, a[3]))]
        if a[2] - a[0] < 6 or a[3] - a[1] < 6:
            return
        self.sel = tuple(a)
        crop = self.img[a[1]:a[3], a[0]:a[2]]
        zf = min(200 / crop.shape[1], 200 / crop.shape[0], 4.0)
        z = cv2.resize(crop, None, fx=zf, fy=zf, interpolation=cv2.INTER_NEAREST if zf > 1 else cv2.INTER_AREA)
        self._zoom_photo = ImageTk.PhotoImage(Image.fromarray(cv2.cvtColor(z, cv2.COLOR_BGR2RGB)))
        self.zoom.configure(image=self._zoom_photo)
        self.info.configure(text=tr("cap_sel_size", w=crop.shape[1], h=crop.shape[0]) + "\n" +
                            tr("cap_window_size", w=w, h=h))
        self.save_btn.configure(state="normal")

    def save(self):
        if self.sel is None:
            return
        x0, y0, x1, y1 = self.sel
        crop = self.img[y0:y1, x0:x1].copy()
        try:
            self.on_save(crop, (self.img.shape[1], self.img.shape[0]))
        except Exception as e:
            mb.showerror(APP_NAME, str(e), parent=self)
            return
        self.destroy()
