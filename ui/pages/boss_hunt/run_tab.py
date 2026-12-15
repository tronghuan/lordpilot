"""run_tab.py - tab Chạy: bắt đầu / dừng, xem kế hoạch, trạng thái từng tài khoản, log của bot."""

import logging
import time
import tkinter.messagebox as mb

import customtkinter as ctk

import features.boss_hunt as bh
from core import jobs, windows
from core.i18n import tr
from ui import widgets as W
from version import APP_NAME

COLS = ("bh_col_account", "bh_col_window", "bh_col_city", "bh_col_busy", "bh_col_left", "bh_col_status")
WIDTHS = (150, 70, 90, 170, 70, 0)


class RunTab(ctk.CTkFrame):
    def __init__(self, parent, page):
        super().__init__(parent, fg_color="transparent")
        self.page = page
        self.app = page.app
        self.ctx = page.app.ctx
        self.store = page.store
        self._rows = []
        self._row_names = None
        self._log_seen = 0
        self._next_refresh = 0.0

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        self.start_btn = ctk.CTkButton(top, text="▶  " + tr("bh_start"), width=140, height=36, font=W.font(15, True),
                                       fg_color=W.GREEN, hover_color=W.GREEN_HOVER, command=self.start)
        self.start_btn.pack(side="left")
        self.stop_btn = ctk.CTkButton(top, text="■  " + tr("bh_stop"), width=110, height=36, font=W.font(15, True),
                                      fg_color=W.RED, hover_color=W.RED_HOVER, command=self.stop)
        self.stop_btn.pack(side="left", padx=8)
        self.preview_btn = ctk.CTkButton(top, text="👁  " + tr("bh_preview"), width=170, command=self.preview)
        self.preview_btn.pack(side="left")
        self.check_btn = ctk.CTkButton(top, text="🔍  " + tr("bh_screen_check"), width=170, command=self.screen_check)
        self.check_btn.pack(side="left", padx=8)
        ctk.CTkLabel(top, text=tr("bh_stop_key", key=self.ctx.settings["hotkeys"]["stop"]), font=W.font(12),
                     text_color=W.MUTED).pack(side="right")

        self.summary = ctk.CTkLabel(self, text="", font=W.font(13), anchor="w", justify="left", wraplength=980)
        self.summary.pack(fill="x", pady=(8, 4))

        self.table = W.card(self)
        self.table.pack(fill="x")
        for j, key in enumerate(COLS):
            ctk.CTkLabel(self.table, text=tr(key), font=W.font(12, True), anchor="w",
                         width=WIDTHS[j]).grid(row=0, column=j, sticky="w", padx=8, pady=(6, 2))
        self.table.grid_columnconfigure(len(COLS) - 1, weight=1)

        self.box = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12), wrap="none")
        self.box.pack(fill="both", expand=True, pady=(10, 0))
        self.box.tag_config("warn", foreground="#d97706")
        self.box.tag_config("err", foreground="#dc2626")
        self._fill_log(full=True)
        self.refresh()

    # ------------------------------------------------------------------ điều khiển
    def _problems(self):
        """Những điều nên biết trước khi chạy (không chặn): [(chữ, nghiêm trọng?)]"""
        out = []
        accs = [a for a in self.store.accounts if a.enabled]
        if not any(a.armies.get(n) for a in accs for n in a.armies):
            out.append((tr("bh_chk_no_army"), True))
        users = {w.user.lower() for w in windows.find_windows()}
        miss = [a.name for a in accs if (a.user or windows.current_user()).lower() not in users]
        if miss:
            out.append((tr("bh_chk_no_window", names=", ".join(miss)), len(miss) == len(accs)))
        if not self.store.bosses.valid(self.store.cfg["list_max_age"]) and not self.store.cfg["evonai"]["on"]:
            out.append((tr("bh_chk_no_coords"), True))
        lang = self.ctx.game_lang()
        missing = self.ctx.lib.missing("boss_hunt", lang)
        if missing:
            out.append((tr("bh_chk_templates", lang=tr(f"lang_{lang}"), names=", ".join(missing[:8])), False))
        return out

    def start(self):
        if bh.running():
            return
        other = jobs.mouse_conflict(bh.JOB_NAME)
        if other:
            mb.showwarning(APP_NAME, tr("job_conflict", name=tr(f"feat_{other}")))
            return
        if not any(a.enabled for a in self.store.accounts):
            mb.showwarning(APP_NAME, tr("bh_chk_no_account"))
            return
        problems = self._problems()
        if problems:
            text = "\n\n".join("• " + p for p, _s in problems) + "\n\n" + tr("bh_start_anyway")
            if not mb.askyesno(APP_NAME, text):
                return
        self.store.save()
        bh.LOG_LINES.clear()
        self._log_seen = 0
        self.box.delete("1.0", "end")
        bh.start(self.ctx)
        self._row_names = None
        self.refresh()

    def stop(self):
        bh.stop()
        self.refresh()

    def preview(self):
        from features.boss_hunt.engine import Engine
        self.preview_btn.configure(state="disabled", text=tr("searching"))
        eng = Engine(self.ctx, self.store)

        def done(text):
            self.preview_btn.configure(state="normal", text="👁  " + tr("bh_preview"))
            for line in text.splitlines():
                bh.LOG_LINES.append((logging.INFO, line))

        def err(e):
            self.preview_btn.configure(state="normal", text="👁  " + tr("bh_preview"))
            mb.showerror(APP_NAME, str(e))

        self.app.run_bg(eng.preview, done, err)

    def screen_check(self):
        """Chụp cửa sổ game của các tài khoản đang bật, chấm điểm ảnh mẫu (không click), kết quả ra log."""
        from features.boss_hunt.engine import Engine
        self.check_btn.configure(state="disabled", text=tr("searching"))
        eng = Engine(self.ctx, self.store)

        def done(problems):
            self.check_btn.configure(state="normal", text="🔍  " + tr("bh_screen_check"))
            if problems:
                mb.showwarning(APP_NAME, tr("bh_screen_bad", n=problems))

        def err(e):
            self.check_btn.configure(state="normal", text="🔍  " + tr("bh_screen_check"))
            mb.showerror(APP_NAME, str(e))

        self.app.run_bg(eng.check_screens, done, err)

    # ------------------------------------------------------------------ cập nhật
    def _fill_log(self, full=False):
        lines = list(bh.LOG_LINES)
        if full or len(lines) < self._log_seen:
            self.box.delete("1.0", "end")
            self._log_seen = 0
        new = lines[self._log_seen:]
        for lvl, line in new:
            tag = "err" if lvl >= logging.ERROR else ("warn" if lvl >= logging.WARNING else None)
            self.box.insert("end", line + "\n", tag)
        if new:
            self.box.see("end")
        self._log_seen = len(lines)

    def refresh(self):
        run = bh.running()
        self.start_btn.configure(state="disabled" if run else "normal")
        self.stop_btn.configure(state="normal" if run else "disabled")
        eng = bh.current if run else None
        if eng is not None:
            rows = eng.snapshot()
            self.summary.configure(text=tr("bh_running_summary", sent=eng.sent, n=len(rows)))
        else:
            rows = [{"name": a.name, "window": None, "city": f"{a.city[0]}:{a.city[1]}" if a.city else "?",
                     "busy": "", "left": "", "status": tr("bh_not_running")}
                    for a in self.store.accounts if a.enabled]
            self.summary.configure(text=tr("bh_idle_summary", n=len(rows),
                                           coords=len(self.store.bosses.valid(self.store.cfg["list_max_age"]))))
        names = [r["name"] for r in rows]
        if names != self._row_names:
            for widgets in self._rows:
                for w in widgets:
                    w.destroy()
            self._rows = []
            for i, _r in enumerate(rows):
                widgets = [ctk.CTkLabel(self.table, text="", font=W.font(12), anchor="w", width=WIDTHS[j])
                           for j in range(len(COLS))]
                for j, w in enumerate(widgets):
                    w.grid(row=i + 1, column=j, sticky="w", padx=8, pady=1)
                self._rows.append(widgets)
            self._row_names = names
        for widgets, r in zip(self._rows, rows):
            win = "" if r["window"] is None else ("✔" if r["window"] else "✖")
            for w, v in zip(widgets, (r["name"], win, r["city"], r["busy"] or "-", r["left"], r["status"])):
                w.configure(text=str(v))

    def tick(self):
        self._fill_log()
        if time.time() >= self._next_refresh:
            self._next_refresh = time.time() + 1.0
            self.refresh()
