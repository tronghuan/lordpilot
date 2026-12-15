"""
update_ui.py - giao diện cập nhật + thông báo / link từ xa (vd Nhóm Zalo): nút "Có bản mới" trên thanh đầu, hộp thoại cập nhật (bắt buộc -> không đóng
được, chỉ Cập nhật / Thoát), hộp thoại khoá khẩn cấp, báo kết quả lần cập nhật trước khi mở app.
"""

import json
import logging
import os
import threading
import tkinter.messagebox as mb
import webbrowser

import customtkinter as ctk

from core import jobs, paths, remote, updater
from core.i18n import L
from ui import widgets as W
from version import APP_NAME, VERSION

log = logging.getLogger(__name__)


class UpdateDialog(ctk.CTkToplevel):
    def __init__(self, app, info):
        super().__init__(app)
        self.app, self.info = app, info
        self.forced = info["force"]
        self.cancel_flag = False
        self.busy = False
        self.title(APP_NAME)
        self.geometry("560x430")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self._close)
        head = L(f"Có bản mới {info['latest']} (đang dùng {VERSION})", f"New version {info['latest']} (you have {VERSION})")
        ctk.CTkLabel(self, text=head, font=W.font(17, True)).pack(padx=18, pady=(16, 4), anchor="w")
        if self.forced:
            ctk.CTkLabel(self, text=L("Bản này BẮT BUỘC cập nhật - bản đang dùng không chạy tiếp được.",
                                      "This update is REQUIRED - the current version can no longer be used."),
                         text_color=W.RED, font=W.font(13, True), wraplength=520, justify="left").pack(padx=18, anchor="w")
        notes = ctk.CTkTextbox(self, height=170, wrap="word")
        notes.pack(fill="both", expand=True, padx=18, pady=8)
        notes.insert("1.0", info["notes"] or L("(không có ghi chú)", "(no release notes)"))
        notes.configure(state="disabled")
        self.msg = ctk.CTkLabel(self, text="", font=W.font(12), text_color=W.MUTED, wraplength=520, justify="left")
        self.msg.pack(padx=18, anchor="w")
        self.bar = ctk.CTkProgressBar(self)
        self.bar.set(0)
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", side="bottom", padx=18, pady=14)
        self.reason = updater.unsupported_reason(info)
        if self.reason:
            self.msg.configure(text=L("Không tự cập nhật được: ", "Cannot update automatically: ")
                               + updater.reason_text(self.reason) + L(" - hãy tải bản mới bằng tay.", " - download it manually."))
            self.go = None
        else:
            self.go = ctk.CTkButton(btns, text=L("⬆  Cập nhật ngay", "⬆  Update now"), width=160,
                                    fg_color=W.GREEN, hover_color=W.GREEN_HOVER, command=self._update)
            self.go.pack(side="right")
        url = info.get("download_url") or info.get("guide_url")
        if url:
            ctk.CTkButton(btns, text=L("Trang tải", "Download page"), width=120, fg_color="gray40",
                          command=lambda: webbrowser.open(url)).pack(side="right", padx=8)
        self.later = ctk.CTkButton(btns, text=L("Thoát app", "Quit app") if self.forced else L("Để sau", "Later"),
                                   width=110, fg_color="gray40", command=self._close)
        self.later.pack(side="left")
        self.transient(app)
        self.after(50, self._grab)

    def _grab(self):
        try:
            self.grab_set()
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def _close(self):
        if self.busy:
            self.cancel_flag = True
            return
        if self.forced:
            self.app.quit_app(force=True)
            return
        self.destroy()

    def _update(self):
        if jobs.running() and not mb.askyesno(APP_NAME, L("Các bot đang chạy sẽ bị dừng để cập nhật. Tiếp tục?",
                                                          "Running bots will be stopped to update. Continue?"), parent=self):
            return
        jobs.stop_all()
        self.busy = True
        self.go.configure(state="disabled")
        self.later.configure(text=L("Huỷ", "Cancel"))
        self.bar.pack(fill="x", padx=18, pady=(4, 0), before=self.msg)
        self.msg.configure(text=L("Đang tải…", "Downloading…"))

        def progress(done, total):
            if total:
                self.app.call_ui(lambda: (self.bar.set(done / total),
                                          self.msg.configure(text=L("Đang tải", "Downloading")
                                                             + f" {done / 2**20:.0f}/{total / 2**20:.0f} MB")))

        def work():
            try:
                src = updater.prepare(self.info, progress, lambda: self.cancel_flag)
                self.app.call_ui(lambda: self._apply(src))
            except updater.UpdateError as e:
                self.app.call_ui(lambda: self._failed(e))
            except Exception as e:
                self.app.call_ui(lambda: self._failed(updater.UpdateError("download", e)))

        threading.Thread(target=work, daemon=True).start()

    def _apply(self, src):
        self.msg.configure(text=L("Đã tải xong - app sẽ tắt và mở lại bản mới.", "Downloaded - the app will close and reopen."))
        try:
            updater.launch_apply(src, self.info["latest"], self.info.get("guide_url", ""), self.info.get("download_url", ""))
        except OSError as e:
            self._failed(updater.UpdateError("start", e))
            return
        log.info(L(f"Cập nhật lên {self.info['latest']}: app tắt để thay bản mới.",
                   f"Updating to {self.info['latest']}: closing so the new version can replace it."))
        self.app.after(300, lambda: self.app.quit_app(force=True))

    def _failed(self, e):
        self.busy = False
        self.cancel_flag = False
        self.bar.pack_forget()
        self.later.configure(text=L("Thoát app", "Quit app") if self.forced else L("Để sau", "Later"))
        if self.go:
            self.go.configure(state="normal")
        self.msg.configure(text=L("Cập nhật lỗi: ", "Update failed: ") + updater.reason_text(e.reason, e.detail[:120]),
                           text_color=W.RED)
        log.warning(f"update: {e.reason} {e.detail}")


class BlockDialog(ctk.CTkToplevel):
    """Khoá khẩn cấp từ xa: chỉ hiện lời nhắn + Thoát."""

    def __init__(self, app, message):
        super().__init__(app)
        self.app = app
        self.title(APP_NAME)
        self.geometry("520x240")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", lambda: app.quit_app(force=True))
        ctk.CTkLabel(self, text=L("Tạm khoá", "Temporarily locked"), font=W.font(18, True), text_color=W.RED).pack(pady=(18, 6))
        ctk.CTkLabel(self, text=message, wraplength=480, justify="left").pack(padx=18, fill="x")
        ctk.CTkButton(self, text=L("Thoát app", "Quit app"), width=120, fg_color="gray40",
                      command=lambda: app.quit_app(force=True)).pack(side="bottom", pady=14)
        self.transient(app)
        self.after(50, lambda: (self.grab_set(), self.lift()))


def report_last(app):
    """Mở app: báo kết quả lần cập nhật trước (nếu có) rồi xoá."""
    st = updater.read_status()
    if not st:
        return
    updater.clear_status()
    if st.get("status") == "ok":
        mb.showinfo(APP_NAME, L(f"Đã cập nhật {APP_NAME} lên {st.get('to')}.", f"{APP_NAME} was updated to {st.get('to')}."))
        return
    text = L(f"Cập nhật lên {st.get('to')} thất bại: ", f"Updating to {st.get('to')} failed: ") \
        + updater.reason_text(st.get("reason", ""), str(st.get("detail", ""))[:120])
    text += L("\n\nĐã giữ nguyên bản cũ.", "\n\nThe old version was kept.") if st.get("rolled_back") else ""
    url = st.get("guide_url") or st.get("download_url")
    if url and mb.askyesno(APP_NAME, text + L("\n\nMở trang tải bản mới bằng tay?", "\n\nOpen the manual download page?")):
        webbrowser.open(url)
    elif not url:
        mb.showwarning(APP_NAME, text)


# ======================================================================== thông báo / link từ xa
SEEN_FILE = os.path.join(paths.DATA_DIR, "remote_seen.json")


def _seen():
    try:
        with open(SEEN_FILE, encoding="utf-8") as f:
            return set(json.load(f))
    except (OSError, ValueError):
        return set()


def _mark_seen(pid):
    ids = _seen() | {pid}
    try:
        with open(SEEN_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted(ids), f)
    except OSError:
        pass


def link_buttons(parent, links, **pack):
    """Nút link cố định (vd Nhóm Zalo LordPilot)."""
    for it in links:
        ctk.CTkButton(parent, text=f"{it['icon']}  {it['text']}".strip(), width=10, fg_color="#0068ff",
                      hover_color="#0050c8", command=lambda u=it["url"]: webbrowser.open(u)).pack(**pack)


def _image(url):
    """Ảnh https của thông báo -> CTkImage (tối đa 480x260), None nếu không tải được."""
    url = remote.safe_url(url)
    if not url:
        return None
    try:
        import io

        import requests
        from PIL import Image
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        if len(r.content) > 5 * 2**20:
            return None
        im = Image.open(io.BytesIO(r.content)).convert("RGBA")
        im.thumbnail((480, 260))
        return ctk.CTkImage(light_image=im, dark_image=im, size=im.size)
    except Exception as e:
        log.debug(f"popup image {url}: {e}")
        return None


class PopupDialog(ctk.CTkToplevel):
    def __init__(self, app, p, on_close):
        super().__init__(app)
        self.on_close = on_close
        self.title(APP_NAME)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self._close)
        ctk.CTkLabel(self, text=remote.text(p.get("title"), APP_NAME), font=W.font(18, True),
                     wraplength=500, justify="left").pack(padx=20, pady=(18, 8), anchor="w")
        img = _image(p.get("image"))
        if img:
            ctk.CTkLabel(self, text="", image=img).pack(padx=20, pady=4)
        body = remote.text(p.get("text"))
        if body:
            ctk.CTkLabel(self, text=body, wraplength=500, justify="left", anchor="w").pack(padx=20, pady=4, fill="x")
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=16)
        b = p.get("button") or {}
        url = remote.safe_url(b.get("url"))
        if url:
            ctk.CTkButton(btns, text=remote.text(b.get("text"), L("Mở", "Open")), width=150, fg_color=W.GREEN,
                          hover_color=W.GREEN_HOVER, command=lambda: (webbrowser.open(url), self._close())).pack(side="right")
        ctk.CTkButton(btns, text=L("Đóng", "Close"), width=100, fg_color="gray40", command=self._close).pack(side="right", padx=8)
        self.transient(app)
        self.after(50, lambda: (self.lift(), self.focus_force()))

    def _close(self):
        self.destroy()
        self.on_close()


def show_popups(app):
    """Hiện lần lượt các thông báo chưa xem (show=once: mỗi máy 1 lần; always: mỗi lần mở app)."""
    if getattr(app, "_popup_open", False):
        return
    seen = _seen()
    shown = getattr(app, "_popups_shown", set())
    app._popups_shown = shown
    for p in app.remote.popups():
        pid = str(p["id"])
        once = p.get("show", "once") != "always"
        if (once and pid in seen) or pid in shown:
            continue
        shown.add(pid)
        if once:
            _mark_seen(pid)
        app._popup_open = True

        def closed():
            app._popup_open = False
            app.after(400, lambda: show_popups(app))
        PopupDialog(app, p, closed)
        return
