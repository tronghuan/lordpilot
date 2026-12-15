"""Chữ giao diện Theo dõi bóng (vi, en)."""

from core.i18n import register

register({
    "bb_hint": ("Bot chụp ngầm mọi cửa sổ game (không dùng chuột) xem icon bóng cạnh icon buff còn không; chỉ bấm vào icon để đọc giờ khi cần "
                "(lần đầu, khi đổi loại bóng, trước khi nhắc). Game cần ở màn hình chính (thành hoặc bản đồ). Bật \"Tự mở game\" thì game đang tắt được tự mở theo lịch (mỗi N giờ, khi sắp hết bóng, ngay sau giờ hết), kiểm tra xong tự tắt.",
                "The bot silently captures every game window (no mouse) to see whether the truce icon next to the buff icon is there; it only clicks "
                "the icon to read the time when needed (first time, when the truce type changes, before reminding). The game must be on the main screen (city or map). With \"Open closed games\" on, closed games are opened on a schedule (every N hours, when the truce is about to end, right after it ends), checked, then closed."),
    "bb_warn_hours": ("Cảnh báo khi còn dưới (giờ)", "Warn below (hours)"),
    "bb_check_min": ("Kiểm tra mỗi (phút)", "Check every (min)"),
    "bb_remind_min": ("Nhắc lại mỗi (phút)", "Remind every (min)"),
    "bb_auto_start": ("Tự bật khi mở app", "Start with the app"),
    "bb_check_all": ("Kiểm tra ngay tất cả", "Check all now"),
    "bb_check": ("Kiểm tra", "Check"),
    "bb_auto_open": ("Tự mở game đang tắt để kiểm tra (xong thì tắt)", "Open closed games to check (then close them)"),
    "bb_every_h": ("Mỗi (giờ)", "Every (h)"),
    "bb_max_games": ("Tối đa game cùng lúc", "Max games at once"),
    "bb_col_auto": ("Tự mở", "Auto"),
    "bb_col_next": ("Kiểm tra tới", "Next check"),
    "bb_now": ("ngay lượt tới", "next round"),
    "bb_need_game": ("Chưa có game nào mở. Mở game, hoặc bật \"Tự mở game đang tắt để kiểm tra\" (cần thêm tài khoản ở trang Mở game nhiều tài khoản).",
                     "No game is open. Open a game, or turn on \"Open closed games to check\" (add accounts on the Multi-account launcher page)."),
    "bb_press_start": ("Bấm Bắt đầu (hoặc bật \"Tự bật khi mở app\") để lịch tự mở game chạy.",
                       "Press Start (or turn on \"Start with the app\") so the auto-open schedule runs."),
    "bb_purple": ("Bóng 8 giờ (tím) luôn cảnh báo. Cảnh báo gửi âm thanh + Telegram (cài ở trang Cài đặt).",
                  "8-hour (purple) truces always warn. Alerts play a sound + go to Telegram (set up on the Settings page)."),
    "bb_col_game": ("Game", "Game"),
    "bb_col_kind": ("Loại bóng", "Truce"),
    "bb_col_left": ("Còn lại", "Time left"),
    "bb_col_until": ("Hết lúc", "Ends at"),
    "bb_col_note": ("Ghi chú", "Note"),
    "bb_none": ("KHÔNG CÓ BÓNG", "NO TRUCE"),
    "bb_unknown": ("chưa biết", "unknown"),
    "bb_not_read": ("chưa đọc giờ", "not read yet"),
    "bb_empty": ("Chưa có dữ liệu - bấm Bắt đầu.", "No data yet - press Start."),
    "bb_seen": ("xem lúc {t}", "checked {t}"),
})
