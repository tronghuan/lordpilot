"""
clicker_page.py - Click Maker: chọn / tạo hồ sơ, lấy vị trí bằng F6 (đếm ngược 3 giây, rê chuột tới chỗ
cần click), sửa số lần click / khoảng cách / chờ của từng vị trí, chạy hồ sơ.
"""

import os
import time
import tkinter.filedialog as fd
import tkinter.messagebox as mb
import winsound

import customtkinter as ctk
import win32api
import win32con

import features.clicker as ck
from core import input as inp
from core.i18n import tr
from ui import widgets as W
from ui.pages.bot_page import BotPage
from version import APP_NAME

COUNTDOWN = 3
FIELDS = (("clicks", 50, 1, 100000), ("click_interval_ms", 70, 0, 600000), ("delay_ms", 70, 0, 3600000))


class ClickerPage(BotPage):
    feature_id = "clicker"
    icon = "🖱"
    module = ck

    def build_body(self):
        self.profile = None
        self._pick_at = None
        self._f6_down = True
        ctk.CTkLabel(self.body, text=tr("ck_hint"), font=W.font(12), text_color=W.MUTED, anchor="w", justify="left",
                     wraplength=980).pack(fill="x", pady=(0, 6))
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkLabel(row, text=tr("ck_profile")).pack(side="left")
        self.menu = ctk.CTkOptionMenu(row, width=220, values=["—"], command=self._open)
        self.menu.pack(side="left", padx=6)
        ctk.CTkButton(row, text="＋ " + tr("ck_new"), width=110, command=self._new).pack(side="left", padx=3)
        ctk.CTkButton(row, text="📂 " + tr("ck_import"), width=150, command=self._import).pack(side="left", padx=3)
        ctk.CTkButton(row, text="🗑", width=40, fg_color="gray40", command=self._delete).pack(side="left", padx=3)

        opt = ctk.CTkFrame(self.body, fg_color="transparent")
        opt.pack(fill="x", pady=6)
        self.opt_vars = {}
        for key, w in (("repeat", 70), ("delay_between_rounds_ms", 90), ("start_delay_s", 60)):
            ctk.CTkLabel(opt, text=tr(f"ck_{key}")).pack(side="left", padx=(0, 4))
            v = ctk.StringVar()
            ctk.CTkEntry(opt, textvariable=v, width=w).pack(side="left", padx=(0, 14))
            v.trace_add("write", lambda *_a, k=key, v=v: self._opt(k, v))
            self.opt_vars[key] = v

        pick = ctk.CTkFrame(self.body, fg_color="transparent")
        pick.pack(fill="x")
        self.pick_btn = ctk.CTkButton(pick, text="📍  " + tr("ck_pick", n=COUNTDOWN), width=260, command=self._start_pick)
        self.pick_btn.pack(side="left")
        self.pick_label = ctk.CTkLabel(pick, text="", font=W.font(13, True), text_color=W.AMBER)
        self.pick_label.pack(side="left", padx=10)

        self.table = ctk.CTkScrollableFrame(self.body, fg_color=W.CARD, corner_radius=10, height=230)
        self.table.pack(fill="x", pady=(6, 0))
        names = ck.list_profiles()
        if not names:
            ck.save(ck.new_profile(tr("ck_default_name")))
            names = ck.list_profiles()
        self._refresh_menu(names[0])

    # ------------------------------------------------------------------ hồ sơ
    def _refresh_menu(self, select):
        names = ck.list_profiles()
        self.menu.configure(values=names or ["—"])
        if names:
            self._open(select if select in names else names[0])

    def _open(self, name):
        self.menu.set(name)
        self.profile = ck.load(name)
        for k, v in self.opt_vars.items():
            v.set(str(self.profile.get(k, "")))
        self._draw_table()

    def _save(self):
        if self.profile:
            ck.save(self.profile)

    def _new(self):
        dlg = ctk.CTkInputDialog(text=tr("ck_new_name"), title=APP_NAME)
        name = (dlg.get_input() or "").strip()
        if name:
            ck.save(ck.new_profile(name))
            self._refresh_menu(ck.safe_name(name))

    def _import(self):
        path = fd.askopenfilename(parent=self, filetypes=[("Click Maker profile", "*.json")])
        if not path:
            return
        try:
            name = ck.import_file(path)
        except Exception as e:
            mb.showerror(APP_NAME, f"{tr('ck_import_fail')}\n{e}")
            return
        self._refresh_menu(ck.safe_name(name))

    def _delete(self):
        if self.profile and mb.askyesno(APP_NAME, tr("ck_delete", name=self.profile["name"])):
            ck.delete(self.profile["name"])
            if not ck.list_profiles():
                ck.save(ck.new_profile(tr("ck_default_name")))
            self._refresh_menu("")

    def _opt(self, key, var):
        try:
            v = float(var.get()) if key == "start_delay_s" else int(var.get())
        except ValueError:
            return
        if self.profile is not None and v >= 0 and self.profile.get(key) != v:
            self.profile[key] = v
            self._save()

    # ------------------------------------------------------------------ vị trí
    def _draw_table(self):
        for w in self.table.winfo_children():
            w.destroy()
        heads = ("#", "ck_col_pos", "ck_col_clicks", "ck_col_interval", "ck_col_delay", "ck_col_note", "")
        for j, k in enumerate(heads):
            ctk.CTkLabel(self.table, text=tr(k) if k.startswith("ck_") else k, font=W.font(12, True),
                         anchor="w").grid(row=0, column=j, sticky="w", padx=4)
        for i, a in enumerate(self.profile["actions"], 1):
            ctk.CTkLabel(self.table, text=str(i), width=24).grid(row=i, column=0, padx=4)
            ctk.CTkLabel(self.table, text=ck.describe(a), anchor="w", width=210).grid(row=i, column=1, sticky="w", padx=4)
            for j, (key, w, lo, hi) in enumerate(FIELDS, 2):
                v = ctk.StringVar(value=str(a.get(key, "")))
                ctk.CTkEntry(self.table, textvariable=v, width=w).grid(row=i, column=j, padx=4, pady=1)
                v.trace_add("write", lambda *_a, a=a, k=key, v=v, lo=lo, hi=hi: self._field(a, k, v, lo, hi))
            note = ctk.StringVar(value=a.get("comment", ""))
            ctk.CTkEntry(self.table, textvariable=note, width=200).grid(row=i, column=5, padx=4)
            note.trace_add("write", lambda *_a, a=a, v=note: self._note(a, v))
            bar = ctk.CTkFrame(self.table, fg_color="transparent")
            bar.grid(row=i, column=6, padx=4)
            for text, cmd in (("↑", lambda i=i: self._move(i - 1, -1)), ("↓", lambda i=i: self._move(i - 1, 1)),
                              ("✕", lambda i=i: self._remove(i - 1))):
                ctk.CTkButton(bar, text=text, width=28, height=24, command=cmd).pack(side="left", padx=1)
        if not self.profile["actions"]:
            ctk.CTkLabel(self.table, text=tr("ck_empty"), text_color=W.MUTED).grid(row=1, column=0, columnspan=7, pady=8)

    def _field(self, a, key, var, lo, hi):
        try:
            n = int(var.get())
        except ValueError:
            return
        if lo <= n <= hi:
            a[key] = n
            self._save()

    def _note(self, a, var):
        a["comment"] = var.get()
        self._save()

    def _move(self, i, step):
        acts, j = self.profile["actions"], i + step
        if 0 <= j < len(acts):
            acts[i], acts[j] = acts[j], acts[i]
            self._save()
            self._draw_table()

    def _remove(self, i):
        del self.profile["actions"][i]
        self._save()
        self._draw_table()

    def _start_pick(self):
        if self._pick_at is None and self.profile is not None:
            self._pick_at = time.time() + COUNTDOWN

    def _poll_pick(self):
        down = bool(win32api.GetAsyncKeyState(win32con.VK_F6) & 0x8000)
        if down and not self._f6_down:
            self._start_pick()
        self._f6_down = down
        if self._pick_at is None:
            return
        left = self._pick_at - time.time()
        if left > 0:
            self.pick_label.configure(text=tr("ck_countdown", s=int(left) + 1))
            return
        self._pick_at = None
        a = ck.make_action(inp.cursor())
        self.profile["actions"].append(a)
        self._save()
        self._draw_table()
        winsound.Beep(1200, 120)
        self.pick_label.configure(text=tr("ck_picked", pos=ck.describe(a)))

    # ------------------------------------------------------------------ chạy
    def start_bot(self):
        if not self.profile or not self.profile["actions"]:
            mb.showwarning(APP_NAME, tr("ck_empty"))
            return None
        return ck.start(self.profile)

    def tick(self):
        self._poll_pick()
        super().tick()

    def refresh(self):
        cur = ck.current
        if cur and ck.running():
            self.status.configure(text=tr("ck_running", name=cur["profile"], r=cur["round"], s=cur["step"]))
        elif not ck.running():
            self.status.configure(text=tr("ck_folder", path=os.path.normpath(ck.DIR)))
