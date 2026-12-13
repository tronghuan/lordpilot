"""
coords_tab.py - tab Tọa độ boss: các nguồn tọa độ + danh sách đã nhập.

Nguồn: nhập tay (dán chữ), nhập file txt / json / csv / Excel, evonai.app (không bắt buộc),
tài khoản VIP và chia sẻ giữa người dùng (đang phát triển; tạm thời xuất / nhập file để chia sẻ).
"""

import time
import tkinter.filedialog as fd
import tkinter.messagebox as mb

import customtkinter as ctk

from core.i18n import tr
from features.boss_hunt import bosses as B
from features.boss_hunt import evonai
from ui import widgets as W
from version import APP_NAME

FILE_TYPES = [("txt / json / csv / Excel", "*.txt *.json *.csv *.tsv *.xlsx"), ("*", "*.*")]
MAX_SHOWN = 500


class CoordsTab(ctk.CTkFrame):
    def __init__(self, parent, page):
        super().__init__(parent, fg_color="transparent")
        self.page = page
        self.app = page.app
        self.store = page.store
        self.cfg = page.store.cfg
        self._version = None

        src = W.card(self)
        src.pack(fill="x")
        ctk.CTkLabel(src, text=tr("bh_sources"), font=W.font(14, True), anchor="w").pack(fill="x", padx=12, pady=(10, 4))

        row = ctk.CTkFrame(src, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=2)
        for text, cmd in (("📋  " + tr("bh_paste"), self.paste), ("📂  " + tr("bh_import"), self.import_file),
                          ("💾  " + tr("bh_export"), self.export_file)):
            ctk.CTkButton(row, text=text, width=150, command=cmd).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="🧹  " + tr("bh_purge"), width=150, fg_color="gray40", command=self.purge).pack(side="left", padx=(12, 6))
        ctk.CTkButton(row, text="🗑  " + tr("bh_clear"), width=110, fg_color="gray40", command=self.clear).pack(side="left")

        row = ctk.CTkFrame(src, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(8, 2))
        self.evo_var = ctk.BooleanVar(value=self.cfg["evonai"]["on"])
        ctk.CTkSwitch(row, text=tr("bh_evonai"), variable=self.evo_var, command=self._evo_toggle).pack(side="left")
        ctk.CTkLabel(row, text=tr("bh_port")).pack(side="left", padx=(16, 4))
        self.port_var = ctk.StringVar(value=str(self.cfg["evonai"]["port"]))
        e = ctk.CTkEntry(row, textvariable=self.port_var, width=70)
        e.pack(side="left")
        e.bind("<FocusOut>", lambda _e: self._save_port())
        ctk.CTkButton(row, text=tr("bh_open_chrome"), width=120, command=self.open_chrome).pack(side="left", padx=6)
        ctk.CTkButton(row, text=tr("bh_check_evonai"), width=100, command=self.check_evonai).pack(side="left")
        ctk.CTkButton(row, text=tr("bh_evonai_add"), width=150, command=self.evonai_to_list).pack(side="left", padx=6)
        self.evo_status = ctk.CTkLabel(src, text=tr("bh_evonai_hint"), font=W.font(11), text_color=W.MUTED,
                                       anchor="w", justify="left", wraplength=960)
        self.evo_status.pack(fill="x", padx=12)

        row = ctk.CTkFrame(src, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(8, 10))
        ctk.CTkSwitch(row, text=tr("bh_vip"), state="disabled").pack(side="left")
        ctk.CTkLabel(row, text="🚧 " + tr("bh_in_dev"), text_color=W.AMBER, font=W.font(12)).pack(side="left", padx=8)
        ctk.CTkSwitch(row, text=tr("bh_share"), state="disabled").pack(side="left", padx=(24, 0))
        ctk.CTkLabel(row, text="🚧 " + tr("bh_share_dev"), text_color=W.AMBER, font=W.font(12)).pack(side="left", padx=8)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", pady=(10, 2))
        self.count = ctk.CTkLabel(head, text="", font=W.font(13, True), anchor="w")
        self.count.pack(side="left")
        self.only_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(head, text=tr("bh_only_matching"), variable=self.only_var,
                        command=lambda: self.refresh(force=True)).pack(side="right")
        self.box = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12), wrap="none")
        self.box.pack(fill="both", expand=True)
        self.box.tag_config("old", foreground="#9ca3af")
        self.refresh(force=True)

    # ------------------------------------------------------------------ danh sách
    def refresh(self, force=False):
        if not force and self._version == self.store.bosses.version:
            return
        self._version = self.store.bosses.version
        items = self.store.bosses.all()
        max_age = self.cfg["list_max_age"]
        now = time.time()
        accs = [a for a in self.store.accounts if a.enabled]
        valid = [b for b in items if not max_age or now - b.added_at < max_age * 60]
        match = [b for b in valid if any(a.can_hit(b) for a in accs)]
        self.count.configure(text=tr("bh_count", total=len(items), valid=len(valid), match=len(match), age=max_age))
        shown = match if self.only_var.get() else items
        self.box.configure(state="normal")
        self.box.delete("1.0", "end")
        for b in sorted(shown, key=lambda b: -b.added_at)[:MAX_SHOWN]:
            age = (now - b.added_at) / 60
            old = bool(max_age) and age >= max_age
            src = tr(f"bh_src_{b.source}") if b.source else ""
            line = f"{b.label:<34} X:{b.x:<5} Y:{b.y:<5} {b.category:<16} {tr('bh_ago', m=int(age)):<14} {src}"
            self.box.insert("end", line + "\n", "old" if old else None)
        if len(shown) > MAX_SHOWN:
            self.box.insert("end", tr("bh_more", n=len(shown) - MAX_SHOWN) + "\n")
        if not shown:
            self.box.insert("end", tr("bh_list_empty") + "\n")
        self.box.configure(state="disabled")

    def _added(self, found, source):
        if not found:
            mb.showwarning(APP_NAME, tr("bh_none_found"))
            return
        added, updated = self.store.bosses.add(found, source)
        self.refresh(force=True)
        mb.showinfo(APP_NAME, tr("bh_added", added=added, updated=updated))

    def paste(self):
        PasteDialog(self, lambda text: self._added(B.parse_text(text), "manual"))

    def import_file(self):
        path = fd.askopenfilename(parent=self, filetypes=FILE_TYPES)
        if not path:
            return
        try:
            found = B.read_file(path)
        except Exception as e:
            mb.showerror(APP_NAME, tr("bh_xls") if str(e) == "xls" else tr("bh_import_error", err=e))
            return
        self._added(found, "file")

    def export_file(self):
        items = self.store.bosses.valid(self.cfg["list_max_age"])
        if not items:
            mb.showwarning(APP_NAME, tr("bh_list_empty"))
            return
        path = fd.asksaveasfilename(parent=self, defaultextension=".json",
                                    initialfile=f"boss_{self.cfg['server'] or 'server'}_{time.strftime('%Y%m%d_%H%M')}",
                                    filetypes=[("JSON", "*.json"), ("CSV / Excel", "*.csv"), ("Text", "*.txt")])
        if not path:
            return
        B.write_file(path, items, self.cfg["server"])
        mb.showinfo(APP_NAME, tr("bh_exported", n=len(items), path=path))

    def purge(self):
        n = self.store.bosses.purge_expired(self.cfg["list_max_age"])
        self.refresh(force=True)
        mb.showinfo(APP_NAME, tr("bh_purged", n=n))

    def clear(self):
        if mb.askyesno(APP_NAME, tr("bh_clear_confirm")):
            self.store.bosses.clear()
            self.refresh(force=True)

    # ------------------------------------------------------------------ evonai
    def _port(self):
        try:
            return int(self.port_var.get())
        except ValueError:
            return 9222

    def _save_port(self):
        self.cfg["evonai"]["port"] = self._port()
        self.store.save()

    def _evo_toggle(self):
        self.cfg["evonai"]["on"] = bool(self.evo_var.get())
        self._save_port()
        if self.evo_var.get():
            self.check_evonai()

    def open_chrome(self):
        try:
            evonai.launch_browser(self._port())
            self.evo_status.configure(text=tr("bh_chrome_opened"), text_color=W.MUTED)
        except FileNotFoundError:
            mb.showerror(APP_NAME, tr("bh_no_chrome"))

    def check_evonai(self):
        port = self._port()
        self.evo_status.configure(text=tr("searching"), text_color=W.MUTED)

        def work():
            st = evonai.status(port)
            n = len(evonai.fetch(port, wait=5)) if st == "ok" else 0
            return st, n

        def done(res):
            st, n = res
            self.evo_status.configure(text=tr(f"bh_evo_{st}", n=n), text_color=W.GREEN if st == "ok" else W.AMBER)

        self.app.run_bg(work, done, lambda e: self.evo_status.configure(text=str(e), text_color=W.RED))

    def evonai_to_list(self):
        """Chép các boss đang hiện trên trang evonai vào danh sách (để xuất file chia sẻ / dùng khi tắt Chrome)."""
        port = self._port()
        self.app.run_bg(lambda: evonai.fetch(port, wait=5), lambda found: self._added(found, "evonai"),
                        lambda e: mb.showerror(APP_NAME, tr(f"bh_evo_{getattr(e, 'code', 'no_chrome')}", n=0)))

    def tick(self):
        self.refresh()


class PasteDialog(ctk.CTkToplevel):
    def __init__(self, master, on_ok):
        super().__init__(master)
        self.title(tr("bh_paste"))
        self.geometry("720x520")
        self.on_ok = on_ok
        ctk.CTkLabel(self, text=tr("bh_paste_hint"), font=W.font(12), justify="left", anchor="w",
                     wraplength=680).pack(fill="x", padx=14, pady=(12, 4))
        self.text = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12))
        self.text.pack(fill="both", expand=True, padx=14)
        self.text.bind("<KeyRelease>", lambda _e: self._preview())
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=14, pady=10)
        self.info = ctk.CTkLabel(bottom, text="", font=W.font(12), text_color=W.MUTED)
        self.info.pack(side="left")
        ctk.CTkButton(bottom, text=tr("bh_add"), width=120, fg_color=W.GREEN, hover_color=W.GREEN_HOVER,
                      command=self._ok).pack(side="right")
        ctk.CTkButton(bottom, text=tr("cancel"), width=100, fg_color="gray40", command=self.destroy).pack(side="right", padx=8)
        try:
            clip = self.clipboard_get()
            if B.parse_text(clip):
                self.text.insert("1.0", clip)
        except Exception:
            pass
        self._preview()
        self.transient(master)
        self.after(50, self.grab_set)

    def _preview(self):
        found = B.parse_text(self.text.get("1.0", "end"))
        self.info.configure(text=tr("bh_paste_found", n=len(found)))

    def _ok(self):
        text = self.text.get("1.0", "end")
        self.destroy()
        self.on_ok(text)
