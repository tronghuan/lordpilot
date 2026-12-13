"""log_page.py - xem nhật ký (log) trực tiếp + mở thư mục log."""

import logging
import queue

import customtkinter as ctk

from core import logs, paths
from core.i18n import tr
from ui import widgets as W

HISTORY = []          # giữ lại dòng log khi rời trang rồi quay lại
MAX_LINES = 3000


class LogPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        W.title(top, tr("nav_logs")).pack(side="left")
        ctk.CTkButton(top, text=tr("open_folder"), width=150,
                      command=lambda: paths.open_folder(paths.LOG_DIR)).pack(side="right")
        self.box = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12), wrap="none")
        self.box.pack(fill="both", expand=True, pady=(10, 0))
        self.box.tag_config("warn", foreground="#d97706")
        self.box.tag_config("err", foreground="#dc2626")
        for lvl, line in HISTORY:
            self._append(lvl, line)

    def _append(self, lvl, line):
        tag = "err" if lvl >= logging.ERROR else ("warn" if lvl >= logging.WARNING else None)
        self.box.insert("end", line + "\n", tag)

    def tick(self):
        got = False
        try:
            while True:
                lvl, line = logs.ui_queue.get_nowait()
                HISTORY.append((lvl, line))
                self._append(lvl, line)
                got = True
        except queue.Empty:
            pass
        if got:
            del HISTORY[:-MAX_LINES]
            self.box.see("end")


def drain_to_history():
    """Gọi định kỳ khi đang ở trang khác để hàng đợi không đầy."""
    try:
        while True:
            HISTORY.append(logs.ui_queue.get_nowait())
    except queue.Empty:
        pass
    del HISTORY[:-MAX_LINES]
