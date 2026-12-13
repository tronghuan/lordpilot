"""Chữ giao diện Click Maker (vi, en)."""

from core.i18n import register

register({
    "ck_hint": ("Tạo tool auto click không cần code: bấm \"Lấy vị trí\" (hoặc F6 khi đang ở trang này), trong 3 giây rê chuột tới chỗ cần click. "
                "Vị trí trên cửa sổ game được nhớ theo cửa sổ (kéo / đổi cỡ cửa sổ vẫn đúng). Nhập được hồ sơ Click Maker cũ (.json).",
                "Build an auto-clicker without code: press \"Pick position\" (or F6 while on this page) and move the mouse to the spot within 3 seconds. "
                "Positions on a game window follow that window (moving / resizing still works). Old Click Maker profiles (.json) can be imported."),
    "ck_profile": ("Hồ sơ", "Profile"),
    "ck_new": ("Hồ sơ mới", "New profile"),
    "ck_new_name": ("Tên hồ sơ:", "Profile name:"),
    "ck_import": ("Nhập hồ sơ cũ", "Import old profile"),
    "ck_import_fail": ("Không đọc được hồ sơ.", "Could not read the profile."),
    "ck_delete": ("Xoá hồ sơ \"{name}\"?", "Delete profile \"{name}\"?"),
    "ck_default_name": ("Hồ sơ 1", "Profile 1"),
    "ck_repeat": ("Số vòng (0 = mãi)", "Rounds (0 = forever)"),
    "ck_delay_between_rounds_ms": ("Nghỉ giữa vòng (ms)", "Pause between rounds (ms)"),
    "ck_start_delay_s": ("Chờ trước khi chạy (giây)", "Start delay (s)"),
    "ck_pick": ("Lấy vị trí (F6, đếm {n} giây)", "Pick position (F6, {n}s countdown)"),
    "ck_countdown": ("Rê chuột tới chỗ cần click… {s}", "Move the mouse to the spot… {s}"),
    "ck_picked": ("✔ Đã thêm: {pos}", "✔ Added: {pos}"),
    "ck_col_pos": ("Vị trí", "Position"),
    "ck_col_clicks": ("Số click", "Clicks"),
    "ck_col_interval": ("Cách (ms)", "Gap (ms)"),
    "ck_col_delay": ("Chờ trước (ms)", "Wait before (ms)"),
    "ck_col_note": ("Ghi chú", "Note"),
    "ck_empty": ("Chưa có vị trí nào - bấm \"Lấy vị trí\".", "No positions yet - press \"Pick position\"."),
    "ck_running": ("Đang chạy {name}: vòng {r}, vị trí {s}", "Running {name}: round {r}, position {s}"),
    "ck_folder": ("Hồ sơ lưu ở {path}", "Profiles are stored in {path}"),
})
