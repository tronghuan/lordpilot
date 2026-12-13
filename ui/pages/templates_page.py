"""
templates_page.py
=================
Quản lý ảnh mẫu theo tính năng và ngôn ngữ game: xem ảnh nào có/thiếu (vi, en), chụp
ảnh mới từ game, chọn file, thêm bản phụ, quay về ảnh gốc, thử tìm trên game ngay.
"""

import tkinter.messagebox as mb
from tkinter import filedialog

import cv2
import customtkinter as ctk
from PIL import Image

from core import capture, matcher
from core.i18n import tr
from core.templates import GAME_LANGS
from features import catalog
from ui import widgets as W
from ui.capture_tool import CaptureTool
from version import APP_NAME

SOURCE_TEXT = {"user": "src_tpl_user", "bundled": "src_tpl_bundled", "common": "src_tpl_common"}


class TemplatesPage(ctk.CTkFrame):
    def __init__(self, parent, app, feature=None, only_missing=False):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.ctx = app.ctx
        self.lib = app.ctx.lib
        self.features = catalog.with_templates()
        self.feature = feature if feature in catalog.BY_ID else "boss_hunt"
        self.selected = None
        self.lang = self.ctx.game_lang()
        self._thumbs = []

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        W.title(top, tr("nav_templates"), tr("tpl_sub")).pack(side="left", fill="x", expand=True)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=(10, 6))
        ctk.CTkLabel(bar, text=tr("tpl_feature")).pack(side="left")
        self.feat_menu = ctk.CTkOptionMenu(bar, width=220, values=[self._feat_label(f) for f in self.features],
                                           command=self._pick_feature)
        self.feat_menu.set(self._feat_label(catalog.BY_ID[self.feature]))
        self.feat_menu.pack(side="left", padx=6)
        ctk.CTkLabel(bar, text=tr("tpl_game_lang")).pack(side="left", padx=(16, 4))
        self.lang_seg = ctk.CTkSegmentedButton(bar, values=[tr("lang_vi"), tr("lang_en")], command=self._pick_lang)
        self.lang_seg.set(tr(f"lang_{self.lang}"))
        self.lang_seg.pack(side="left")
        self.only_missing = ctk.BooleanVar(value=only_missing)
        ctk.CTkCheckBox(bar, text=tr("tpl_only_missing"), variable=self.only_missing,
                        command=self.fill_list).pack(side="left", padx=16)
        ctk.CTkButton(bar, text="⟳", width=36, command=self.reload).pack(side="right")

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)
        self.listbox = ctk.CTkScrollableFrame(body, width=360)
        self.listbox.pack(side="left", fill="y")
        self.detail = W.card(body)
        self.detail.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.fill_list()

    def _feat_label(self, f):
        return f"{f.icon}  {tr(f.name_key)}"

    def _pick_feature(self, label):
        self.feature = next(f.id for f in self.features if self._feat_label(f) == label)
        self.selected = None
        self.fill_list()

    def _pick_lang(self, label):
        self.lang = "vi" if label == tr("lang_vi") else "en"
        self.fill_list()

    def reload(self):
        self.lib.reload()
        self.fill_list()

    # ------------------------------------------------------------------ danh sách
    def fill_list(self):
        for w in self.listbox.winfo_children():
            w.destroy()
        names = self.lib.names(self.feature)
        shown = 0
        for name in names:
            st = self.lib.status(self.feature, name)
            if self.only_missing.get() and st[self.lang]:
                continue
            shown += 1
            row = ctk.CTkFrame(self.listbox, fg_color=("gray80", "gray28") if name == self.selected else "transparent",
                               corner_radius=6)
            row.pack(fill="x", pady=1)
            lbl = ctk.CTkLabel(row, text=name, anchor="w", font=W.font(13))
            lbl.pack(side="left", fill="x", expand=True, padx=6, pady=3)
            for lang in reversed(GAME_LANGS):
                ok = st[lang]
                ctk.CTkLabel(row, text=f"{lang.upper()} {'✔' if ok else '✖'}", width=48, font=W.font(12, True),
                             text_color=(W.GREEN if ok else W.RED)).pack(side="right")
            for w in (row, lbl):
                w.bind("<Button-1>", lambda _e, n=name: self.select(n))
        if not shown:
            ctk.CTkLabel(self.listbox, text=tr("tpl_none_missing") if self.only_missing.get() else "—",
                         text_color=W.MUTED).pack(pady=20)
        if self.selected is None and names:
            first = next((n for n in names if not (self.only_missing.get() and self.lib.status(self.feature, n)[self.lang])), None)
            if first:
                self.select(first)
                return
        self.render_detail()

    def select(self, name):
        self.selected = name
        self.render_detail()
        # cập nhật màu dòng chọn
        for row in self.listbox.winfo_children():
            kids = row.winfo_children()
            if kids and isinstance(kids[0], ctk.CTkLabel):
                row.configure(fg_color=("gray80", "gray28") if kids[0].cget("text") == name else "transparent")

    # ------------------------------------------------------------------ chi tiết
    def render_detail(self):
        for w in self.detail.winfo_children():
            w.destroy()
        self._thumbs = []
        name = self.selected
        if not name:
            return
        ui_lang = self.ctx.settings["ui_lang"]
        ctk.CTkLabel(self.detail, text=name, font=W.font(18, True), anchor="w").pack(fill="x", padx=14, pady=(12, 0))
        desc = self.lib.description(self.feature, name, ui_lang)
        if desc:
            ctk.CTkLabel(self.detail, text=desc, font=W.font(13), text_color=W.MUTED, anchor="w", justify="left",
                         wraplength=620).pack(fill="x", padx=14)

        imgs = ctk.CTkFrame(self.detail, fg_color="transparent")
        imgs.pack(fill="x", padx=14, pady=10)
        for col, lang in enumerate(GAME_LANGS):
            box = ctk.CTkFrame(imgs, fg_color=("gray86", "gray22"), corner_radius=8)
            box.grid(row=0, column=col, sticky="nsew", padx=(0, 10))
            imgs.grid_columnconfigure(col, weight=1)
            files = self.lib.files(self.feature, name, lang, fallback=False)
            head = tr(f"lang_{lang}") + ("  ← " + tr("tpl_editing") if lang == self.lang else "")
            ctk.CTkLabel(box, text=head, font=W.font(13, True)).pack(anchor="w", padx=10, pady=(8, 2))
            if not files:
                ctk.CTkLabel(box, text=tr("tpl_missing"), text_color=W.RED, height=80).pack(padx=10, pady=10)
                continue
            src = files[0].source
            ctk.CTkLabel(box, text=tr(SOURCE_TEXT.get(src, "src_tpl_bundled")) + (f" · {len(files)} " + tr("tpl_files") if len(files) > 1 else ""),
                         font=W.font(12), text_color=W.MUTED).pack(anchor="w", padx=10)
            for f in files[:3]:
                img = matcher.read_image(f.path)
                if img is None:
                    continue
                pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
                k = min(300 / pil.width, 110 / pil.height, 3.0)
                cimg = ctk.CTkImage(light_image=pil, dark_image=pil, size=(max(1, int(pil.width * k)), max(1, int(pil.height * k))))
                self._thumbs.append(cimg)
                ctk.CTkLabel(box, text="", image=cimg).pack(anchor="w", padx=10, pady=4)
                ref = f"  ·  {tr('tpl_ref')} {f.ref[0]}x{f.ref[1]}" if f.ref else ""
                ctk.CTkLabel(box, text=f"{pil.width}x{pil.height}px{ref}", font=W.font(11),
                             text_color=W.MUTED).pack(anchor="w", padx=10)
            ctk.CTkLabel(box, text="").pack(pady=2)

        acts = ctk.CTkFrame(self.detail, fg_color="transparent")
        acts.pack(fill="x", padx=14, pady=(4, 6))
        L = tr(f"lang_{self.lang}")
        ctk.CTkButton(acts, text="📷  " + tr("tpl_capture", lang=L), width=200,
                      command=lambda: self.capture(add=False)).pack(side="left", padx=(0, 6))
        ctk.CTkButton(acts, text="➕  " + tr("tpl_capture_add"), width=160,
                      command=lambda: self.capture(add=True)).pack(side="left", padx=6)
        ctk.CTkButton(acts, text="📂  " + tr("tpl_from_file"), width=140, command=self.from_file).pack(side="left", padx=6)
        acts2 = ctk.CTkFrame(self.detail, fg_color="transparent")
        acts2.pack(fill="x", padx=14, pady=(0, 6))
        ctk.CTkButton(acts2, text="🔍  " + tr("tpl_test"), width=200, command=self.test).pack(side="left", padx=(0, 6))
        if self.lib.status(self.feature, name).get(self.lang) == "user":
            ctk.CTkButton(acts2, text="↺  " + tr("tpl_reset"), width=160, fg_color="gray40",
                          command=self.reset).pack(side="left", padx=6)
        self.test_label = ctk.CTkLabel(self.detail, text="", font=W.font(13), anchor="w", justify="left", wraplength=620)
        self.test_label.pack(fill="x", padx=14, pady=(4, 12))

    # ------------------------------------------------------------------ hành động
    def capture(self, add):
        feature, name, lang = self.feature, self.selected, self.lang

        def on_save(img, client):
            self.lib.save_user(feature, name, lang, img, client, add=add)
            self.app.last_checks = None
            self.fill_list()
            self.test_label.configure(text=tr("tpl_saved"), text_color=W.GREEN)

        CaptureTool(self.app, f"{tr('tpl_capture', lang=tr(f'lang_{lang}'))} — {name}", on_save)

    def from_file(self):
        path = filedialog.askopenfilename(title=tr("tpl_from_file"), filetypes=[("PNG/JPG", "*.png *.jpg *.jpeg *.bmp")])
        if not path:
            return
        try:
            self.lib.import_file(self.feature, self.selected, self.lang, path)
        except Exception as e:
            mb.showerror(APP_NAME, f"{tr('tpl_bad_file')}\n{e}")
            return
        self.app.last_checks = None
        self.fill_list()

    def reset(self):
        if not mb.askyesno(APP_NAME, tr("tpl_reset_confirm", name=self.selected)):
            return
        self.lib.reset_user(self.feature, self.selected, self.lang)
        self.app.last_checks = None
        self.fill_list()

    def test(self):
        wins = [w for w in self.ctx.windows() if not w.minimized]
        if not wins:
            self.test_label.configure(text=tr("chk_running_none"), text_color=W.AMBER)
            return
        feature, name, lang = self.feature, self.selected, self.lang
        self.test_label.configure(text=tr("tpl_testing"), text_color=W.MUTED)

        def work():
            out = []
            for gw in wins:
                screen = capture.capture(gw)
                m = self.ctx.vision.find(gw, screen, feature, name, 0.80, lang=lang)
                out.append((gw, m))
            return out

        def done(results):
            if not self.winfo_exists():
                return
            lines = []
            for gw, m in results:
                if m is None:
                    lines.append(f"{gw.user}: {tr('tpl_missing')}")
                else:
                    ok = "✔" if m.score >= 0.80 else "✖"
                    lines.append(tr("tpl_test_line", ok=ok, user=gw.user, score=f"{m.score:.2f}",
                                    scale=round(m.scale * 100), x=m.center[0], y=m.center[1]))
            self.test_label.configure(text="\n".join(lines), text_color=("gray10", "gray90"))

        self.app.run_bg(work, done)
