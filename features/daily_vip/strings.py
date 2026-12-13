"""Chữ giao diện Quà VIP hằng ngày (vi, en)."""

from core.i18n import register

register({
    "dv_run_now": ("Chạy ngay (thử)", "Run now (test)"),
    "dv_force": ("Chạy lại cả tài khoản đã nhận", "Re-run claimed accounts too"),
    "dv_time": ("Giờ chạy hằng ngày", "Daily run time"),
    "dv_end": ("Hết khung giờ VIP lúc", "VIP window ends at"),
    "dv_close_after": ("Đóng game sau khi nhận", "Close the game after claiming"),
    "dv_install": ("Cài lịch chạy tự động (Windows)", "Install automatic schedule (Windows)"),
    "dv_uninstall": ("Gỡ lịch", "Remove"),
    "dv_task_on": ("✔ Lịch Windows đã cài - lần chạy tới: {t}", "✔ Windows schedule installed - next run: {t}"),
    "dv_task_off": ("Chưa cài lịch chạy tự động", "No automatic schedule installed"),
    "dv_installed": ("Đã cài lịch: {t} hằng ngày (chạy cả khi app đang tắt).", "Schedule installed: daily at {t} (runs even when the app is closed)."),
    "dv_install_fail": ("Không cài được lịch Windows.", "Could not install the Windows schedule."),
    "dv_hint": ("Phần thưởng VIP nằm trong rương \"Phần thưởng\" khung 0h-1h. Lúc chạy máy phải bật, đã đăng nhập Windows và KHÔNG khoá màn hình. "
                "Tài khoản lấy từ trang Mở game nhiều tài khoản (mật khẩu đã lưu ở đó). Mỗi lần chạy ghi lịch sử vào data\\daily_vip\\history.",
                "The VIP reward is in the \"Rewards\" chest between 0:00 and 1:00. At run time the PC must be on, logged in and NOT locked. "
                "Accounts come from the Multi-account launcher page (passwords saved there). Every run is logged in data\\daily_vip\\history."),
    "dv_col_vc": ("Cả Viễn Chinh", "Also Expedition"),
    "dv_col_today": ("Hôm nay", "Today"),
    "dv_not_yet": ("chưa chạy", "not run yet"),
    "dv_res_ok": ("ĐÃ NHẬN", "CLAIMED"),
    "dv_res_skip": ("BỎ QUA", "SKIPPED"),
    "dv_res_fail": ("LỖI", "FAILED"),
    "dv_running": ("Đang chạy… (bấm F12 hoặc Dừng để dừng)", "Running… (press F12 or Stop to stop)"),
    "dv_confirm_now": ("Chạy thử ngay bây giờ? App sẽ mở game từng tài khoản đã chọn, nhận quà rồi đóng game. Ngoài khung 0h-1h sẽ nhận phần thưởng thường, không phải VIP.",
                       "Run a test now? The app opens each selected account's game, claims and closes it. Outside 0:00-1:00 it claims a normal reward, not the VIP one."),
})
