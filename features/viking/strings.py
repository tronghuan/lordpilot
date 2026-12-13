"""Chữ giao diện Viking (vi, en)."""

from core.i18n import register

register({
    "vk_hint": ("Dùng chung tài khoản với Săn boss. Chọn chế độ Viking TRONG GAME trước (bot không tự đổi chế độ), bot tự đếm level: mỗi lần Hành quân = xong 1 level. "
                "Bắt buộc có ảnh ô tướng Ready của đạo 1 (Săn boss > Tài khoản & đạo quân) để không đánh khi tướng chưa về.",
                "Uses the Boss hunting accounts. Pick the Viking mode IN THE GAME first (the bot does not switch it); the bot counts levels: each March = one level done. "
                "Army 1 Ready image is required (Boss hunting > Accounts & armies) so it never attacks without the general."),
    "vk_col_on": ("Bật", "On"),
    "vk_col_mode": ("Chế độ", "Mode"),
    "vk_col_next": ("Level đánh tiếp", "Next level"),
    "vk_col_max": ("Level tối đa", "Max level"),
    "vk_col_ready": ("Ảnh Ready đạo 1", "Army 1 Ready image"),
    "vk_need_ready": ("chụp ở Săn boss", "capture in Boss hunting"),
    "vk_no_accounts": ("Chưa có tài khoản - thêm ở Săn boss > Tài khoản & đạo quân.", "No accounts - add them in Boss hunting > Accounts & armies."),
    "vk_off": ("tắt", "off"),
    "vk_summary": ("{n} tài khoản bật Viking.", "{n} accounts enabled for Viking."),
    "job_conflict": ("\"{name}\" đang chạy (cùng dùng chuột). Dừng nó trước.", "\"{name}\" is running (it uses the mouse too). Stop it first."),
})
