"""
app.py
======
Điểm chạy chính của LordPilot.
    Chạy mã nguồn:  .venv\\Scripts\\python.exe lordpilot\\app.py
    Bản đóng gói:   LordPilot.exe            (xem build.bat)
    Tự kiểm tra:    LordPilot.exe --selftest (ghi data\\logs\\selftest.txt)
    Quà VIP:        LordPilot.exe --daily-vip [--now] [--force]  (lịch Windows gọi hằng ngày)
    Cập nhật:       LordPilot.exe --apply-update ... / --post-update  (core/updater.py tự gọi)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import core.dpi  # noqa: E402,F401  (đặt DPI trước khi tạo cửa sổ)


def main():
    if "--apply-update" in sys.argv:          # bản mới (ở _update/new) đang thay thế bản cũ - xem core/updater.py
        from core import updater
        updater.apply_main(sys.argv)
        return
    from core import logs
    logs.setup()
    if "--selftest" in sys.argv:
        from core import selftest
        sys.exit(selftest.run())
    if "--daily-vip" in sys.argv:             # lịch Windows gọi: nhận quà VIP, không giao diện
        from features import daily_vip
        sys.exit(daily_vip.run_headless(now="--now" in sys.argv, force="--force" in sys.argv))

    import logging
    from core.context import AppContext
    from ui.main_window import MainWindow
    from version import APP_NAME, VERSION

    logging.getLogger(__name__).info(f"{APP_NAME} {VERSION} khởi động")
    ctx = AppContext()
    win = MainWindow(ctx)
    if "--page" in sys.argv:                  # mở thẳng 1 trang (chụp màn hình hướng dẫn / thử UI)
        kw = {"tab": sys.argv[sys.argv.index("--tab") + 1]} if "--tab" in sys.argv else {}
        win.show(sys.argv[sys.argv.index("--page") + 1], **kw)
    win.mainloop()


if __name__ == "__main__":
    main()
