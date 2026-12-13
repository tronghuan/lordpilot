"""
launcher_page.py - Mở game nhiều tài khoản: mỗi dòng 1 user Windows, bật / tắt / mở lại game,
mở hàng loạt các tài khoản đã chọn (cách nhau vài giây), thêm tài khoản + tạo user Windows.
"""

import logging
import time
import tkinter.messagebox as mb

import customtkinter as ctk

import features.launcher as lc
from core import jobs
from core.i18n import tr
from ui import widgets as W
from version import APP_NAME

log = logging.getLogger("launcher")


class LauncherPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.ctx = app.ctx
        self.cfg = lc.cfg(self.ctx)
        self._next = 0.0
        self._rows = {}
        W.title(self, "🚀  " + tr("feat_launcher"), tr("feat_launcher_desc")).pack(fill="x")

        info = W.card(self)
        info.pack(fill="x", pady=(10, 6))
        self.exe_label = ctk.CTkLabel(info, text="", font=W.font(12), anchor="w", justify="left", wraplength=900)
        self.exe_label.pack(fill="x", padx=12, pady=(10, 2))
        row = ctk.CTkFrame(info, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(0, 10))
        ctk.CTkLabel(row, text=tr("lc_delay")).pack(side="left")
        self.delay_var = ctk.StringVar(value=str(self.cfg["delay"]))
        ctk.CTkEntry(row, textvariable=self.delay_var, width=60).pack(side="left", padx=6)
        self.delay_var.trace_add("write", lambda *_a: self._save_delay())
        ctk.CTkLabel(row, text=tr("lc_hint"), font=W.font(11), text_color=W.MUTED, justify="left",
                     wraplength=640).pack(side="left", padx=12)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x")
        self.open_btn = ctk.CTkButton(bar, text="▶  " + tr("lc_open_selected"), width=200, fg_color=W.GREEN,
                                      hover_color=W.GREEN_HOVER, command=self.open_selected)
        self.open_btn.pack(side="left")
        ctk.CTkButton(bar, text="■  " + tr("lc_close_selected"), width=170, fg_color=W.RED, hover_color=W.RED_HOVER,
                      command=self.close_selected).pack(side="left", padx=6)
        self.stop_btn = ctk.CTkButton(bar, text=tr("lc_stop_batch"), width=120, fg_color="gray40", command=self.stop_batch)
        self.stop_btn.pack(side="left")
        ctk.CTkButton(bar, text="＋  " + tr("lc_add"), width=150, command=lambda: AccountDialog(self, None, self._saved)).pack(side="right")
        self.status = ctk.CTkLabel(self, text="", font=W.font(12), text_color=W.MUTED, anchor="w")
        self.status.pack(fill="x", pady=(6, 2))

        self.list = ctk.CTkScrollableFrame(self, fg_color=W.CARD, corner_radius=10)
        self.list.pack(fill="both", expand=True)
        self.build_rows()

    # ------------------------------------------------------------------ danh sách
    def build_rows(self):
        for w in self.list.winfo_children():
            w.destroy()
        self._rows = {}
        running = lc.running_users()
        for i, acc in enumerate(lc.all_rows(self.ctx)):
            me = lc.is_me(acc["user"])
            sel = ctk.BooleanVar(value=acc.get("selected", True))
            ctk.CTkCheckBox(self.list, text="", width=24, variable=sel,
                            command=lambda a=acc, v=sel: self._select(a, v)).grid(row=i, column=0, padx=(8, 0), pady=3)
            name = acc["user"] + ("  " + tr("lc_me") if me else "")
            ctk.CTkLabel(self.list, text=name, anchor="w", width=210, font=W.font(13, True)).grid(row=i, column=1, sticky="w")
            st = ctk.CTkLabel(self.list, text="", width=96, corner_radius=6, text_color="white", font=W.font(12))
            st.grid(row=i, column=2, padx=6)
            pw = "" if me else ("🔑" if acc.get("pw") else "⚠ " + tr("lc_no_pw"))
            ctk.CTkLabel(self.list, text=pw, width=150, anchor="w", font=W.font(12),
                         text_color=W.MUTED if acc.get("pw") or me else W.AMBER).grid(row=i, column=3, sticky="w")
            ctk.CTkLabel(self.list, text=acc.get("note", ""), anchor="w", width=200, font=W.font(12),
                         text_color=W.MUTED).grid(row=i, column=4, sticky="w", padx=(8, 0))
            btns = {}
            for j, (key, cmd) in enumerate((("lc_open", lambda a=acc: self.open_one(a)),
                                            ("lc_close", lambda a=acc: self.close_one(a)),
                                            ("lc_restart", lambda a=acc: self.restart_one(a)))):
                b = ctk.CTkButton(self.list, text=tr(key), width=74, height=28, command=cmd)
                b.grid(row=i, column=5 + j, padx=2)
                btns[key] = b
            if not me:
                ctk.CTkButton(self.list, text="✎", width=32, height=28, fg_color="gray40",
                              command=lambda a=acc: AccountDialog(self, a, self._saved)).grid(row=i, column=8, padx=2)
                ctk.CTkButton(self.list, text="🗑", width=32, height=28, fg_color="gray40",
                              command=lambda a=acc: self.delete(a)).grid(row=i, column=9, padx=(2, 8))
            self._rows[acc["id"]] = (acc, st, btns)
        self.list.grid_columnconfigure(4, weight=1)
        self._paint(running)

    def _paint(self, running=None):
        running = lc.running_users() if running is None else running
        busy = bool(jobs.running(lc.JOB_NAME))
        for acc, st, btns in self._rows.values():
            on = lc.is_running(acc, running)
            st.configure(text=tr("lc_running") if on else tr("lc_off"), fg_color=W.GREEN if on else "gray45")
            btns["lc_open"].configure(state="disabled" if on or busy else "normal")
            btns["lc_close"].configure(state="normal" if on and not busy else "disabled")
            btns["lc_restart"].configure(state="disabled" if busy else "normal")
        self.open_btn.configure(state="disabled" if busy else "normal")
        self.stop_btn.configure(state="normal" if busy else "disabled")
        inst = self.ctx.install or self.ctx.refresh_install()
        self.exe_label.configure(text=tr("lc_exe", path=inst.exe) if inst else tr("lc_no_exe"),
                                 text_color=W.MUTED if inst else W.RED)

    def _select(self, acc, var):
        acc["selected"] = bool(var.get())
        self.ctx.save()

    def _save_delay(self):
        try:
            v = float(self.delay_var.get())
        except ValueError:
            return
        if 0 <= v <= 120:
            self.cfg["delay"] = v
            self.ctx.save()

    def _saved(self, acc, is_new):
        if is_new:
            self.cfg["accounts"].append(acc)
        self.ctx.save()
        self.build_rows()

    def delete(self, acc):
        if mb.askyesno(APP_NAME, tr("lc_delete", user=acc["user"])):
            self.cfg["accounts"] = [a for a in self.cfg["accounts"] if a["id"] != acc["id"]]
            self.ctx.save()
            self.build_rows()

    # ------------------------------------------------------------------ mở / tắt
    def _install(self):
        inst = self.ctx.install or self.ctx.refresh_install()
        if not inst:
            mb.showerror(APP_NAME, tr("lc_no_exe"))
        return inst

    def _run(self, title, fn):
        """Chạy fn(job) ở luồng nền (1 việc mở/tắt tại 1 thời điểm)."""
        if jobs.running(lc.JOB_NAME):
            return
        self.status.configure(text=title)

        def work(job):
            try:
                fn(job)
            finally:
                self.app.call_ui(self._paint)

        jobs.start(lc.JOB_NAME, work)
        self._paint()

    def _launch(self, inst, acc):
        try:
            pid = lc.launch(inst, acc)
            log.info(tr("lc_log_opened", user=acc["user"], pid=pid))
            return True
        except OSError as e:
            code = e.args[0] if e.args else 0
            msg = tr("lc_err_logon") if code == 1326 else str(e)
            log.warning(tr("lc_log_open_fail", user=acc["user"], err=msg))
            self.app.call_ui(lambda: self.status.configure(text=tr("lc_log_open_fail", user=acc["user"], err=msg)))
            return False

    def open_one(self, acc):
        inst = self._install()
        if inst:
            self._run(tr("lc_opening", user=acc["user"]), lambda job: self._launch(inst, acc))

    def close_one(self, acc):
        self._run(tr("lc_closing", user=acc["user"]), lambda job: self._close(acc))

    def _close(self, acc):
        done, failed = lc.close(acc)
        msg = tr("lc_closed", user=acc["user"], n=done) + (" " + tr("lc_close_admin") if failed else "")
        log.info(msg)
        self.app.call_ui(lambda: self.status.configure(text=msg))

    def restart_one(self, acc):
        inst = self._install()
        if not inst:
            return

        def work(job):
            self._close(acc)
            if not job.wait(2):
                self._launch(inst, acc)

        self._run(tr("lc_restarting", user=acc["user"]), work)

    def open_selected(self):
        inst = self._install()
        if not inst:
            return
        todo = [a for a in lc.all_rows(self.ctx) if a.get("selected", True)]

        def work(job):
            running = lc.running_users()
            opened = 0
            for i, acc in enumerate(todo):
                if job.stopped:
                    break
                if lc.is_running(acc, running):
                    continue
                if opened and job.wait(self.cfg["delay"]):
                    break
                self.app.call_ui(lambda a=acc, i=i: self.status.configure(
                    text=tr("lc_batch_progress", i=i + 1, n=len(todo), user=a["user"])))
                if self._launch(inst, acc):
                    opened += 1
            self.app.call_ui(lambda: self.status.configure(text=tr("lc_batch_done", n=opened)))

        self._run(tr("lc_batch_start", n=len(todo)), work)

    def close_selected(self):
        todo = [a for a in lc.all_rows(self.ctx) if a.get("selected", True) and lc.is_running(a)]
        if not todo or not mb.askyesno(APP_NAME, tr("lc_close_confirm", n=len(todo))):
            return

        def work(job):
            for acc in todo:
                if job.stopped:
                    break
                self._close(acc)

        self._run(tr("lc_closing", user=", ".join(a["user"] for a in todo)), work)

    def stop_batch(self):
        for j in jobs.running(lc.JOB_NAME):
            j.stop()

    def tick(self):
        if time.time() >= self._next:
            self._next = time.time() + 2.0
            self._paint()


class AccountDialog(ctk.CTkToplevel):
    """Thêm / sửa 1 tài khoản: user Windows, mật khẩu (mã hoá), ghi chú, tạo user Windows nếu chưa có."""

    def __init__(self, master, acc, on_save):
        super().__init__(master)
        self.title(tr("lc_add") if acc is None else acc["user"])
        self.geometry("560x420")
        self.acc, self.on_save, self.app = acc, on_save, master.app
        pad = {"padx": 16, "pady": (8, 0), "anchor": "w"}
        ctk.CTkLabel(self, text=tr("lc_win_user"), font=W.font(13, True)).pack(**pad)
        self.user = ctk.StringVar(value=acc["user"] if acc else "")
        e = ctk.CTkEntry(self, textvariable=self.user, width=300)
        e.pack(padx=16, anchor="w")
        self.exists = ctk.CTkLabel(self, text="", font=W.font(12))
        self.exists.pack(**pad)
        self.user.trace_add("write", lambda *_a: self._check())
        ctk.CTkLabel(self, text=tr("lc_password"), font=W.font(13, True)).pack(**pad)
        self.pw = ctk.StringVar(value=lc.unprotect(acc["pw"]) if acc else "")
        ctk.CTkEntry(self, textvariable=self.pw, width=300, show="•").pack(padx=16, anchor="w")
        ctk.CTkLabel(self, text=tr("lc_pw_hint"), font=W.font(11), text_color=W.MUTED, wraplength=520,
                     justify="left").pack(**pad)
        ctk.CTkLabel(self, text=tr("lc_note"), font=W.font(13, True)).pack(**pad)
        self.note = ctk.StringVar(value=acc.get("note", "") if acc else "")
        ctk.CTkEntry(self, textvariable=self.note, width=520).pack(padx=16, anchor="w")
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", side="bottom", padx=16, pady=14)
        ctk.CTkButton(bottom, text=tr("lc_save"), width=110, fg_color=W.GREEN, hover_color=W.GREEN_HOVER,
                      command=self._save).pack(side="right")
        ctk.CTkButton(bottom, text=tr("cancel"), width=90, fg_color="gray40", command=self.destroy).pack(side="right", padx=8)
        self.create_btn = ctk.CTkButton(bottom, text="🛡  " + tr("lc_create_user"), width=200, command=self._create)
        self.create_btn.pack(side="left")
        self._check()
        self.transient(master)
        self.after(50, self.grab_set)

    def _check(self):
        name = self.user.get().strip()
        if not name:
            self.exists.configure(text="")
            self.create_btn.configure(state="disabled")
            return
        ok = lc.user_exists(name)
        self.exists.configure(text=tr("lc_user_exists") if ok else tr("lc_user_missing"),
                              text_color=W.GREEN if ok else W.AMBER)
        self.create_btn.configure(state="disabled" if ok else "normal")

    def _create(self):
        name, pw = self.user.get().strip(), self.pw.get()
        if not name or not pw:
            mb.showwarning(APP_NAME, tr("lc_need_pw"), parent=self)
            return
        self.create_btn.configure(state="disabled", text=tr("searching"))

        def done(ok):
            self.create_btn.configure(text="🛡  " + tr("lc_create_user"))
            self._check()
            if ok:
                mb.showinfo(APP_NAME, tr("lc_created", user=name), parent=self)
            else:
                mb.showerror(APP_NAME, tr("lc_create_fail"), parent=self)

        self.app.run_bg(lambda: lc.create_windows_user(name, pw), done,
                        lambda e: (self._check(), mb.showerror(APP_NAME, f"{tr('lc_create_fail')}\n{e}", parent=self)))

    def _save(self):
        name = self.user.get().strip()
        if not name:
            return
        if self.acc is None:
            self.on_save(lc.new_account(name, self.pw.get(), self.note.get().strip()), True)
        else:
            self.acc.update(user=name, pw=lc.protect(self.pw.get()), note=self.note.get().strip())
            self.on_save(self.acc, False)
        self.destroy()
