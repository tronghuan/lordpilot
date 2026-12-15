"""Chữ giao diện Tham gia rally (vi, en)."""

from core.i18n import register

register({
    "rl_hint": ("Mở game ở màn \"Chiến Tranh > Chiến Tranh Quái Vật\" trên mọi cửa sổ (mỗi cửa sổ 1 tài khoản). Bot lần lượt từng cửa sổ, tham gia mọi rally có thể, tự cuộn danh sách, tự mở lại màn chiến tranh nếu bị đóng.",
                "Open the \"War > Monster War\" screen in every game window (one account each). The bot goes window by window, joins every rally it can, scrolls the list and reopens the war screen if it was closed."),
    "rl_max_marches": ("Số đạo tối đa", "Max marches"),
    "rl_poll": ("Xem lại sau (giây)", "Recheck every (s)"),
    "rl_full_wait": ("Đủ đạo chờ (giây)", "When full wait (s)"),
    "rl_svs": ("Chế độ SvS: chỉ vào rally của người trong danh sách", "SvS mode: only join rallies of listed players"),
    "rl_one_soldier": ("Chỉ đưa 1 lính (chọn \"Một Người Lính\" trước khi Hành quân, tránh quân nhỏ bị thương khi đi boss to)",
                       "Send one soldier only (pick \"One soldier\" before March, so small troops don't get wounded on big bosses)"),
    "rl_add_rallier": ("Thêm người tổ chức", "Add rally leader"),
    "rl_ralliers": ("Danh sách: {names}", "List: {names}"),
    "rl_no_ralliers": ("Chưa có ảnh người tổ chức nào (chỉ cần cho SvS).", "No rally leader images yet (only needed for SvS)."),
    "rl_rallier_name": ("Tên người tổ chức (để nhận biết):", "Rally leader name (for your reference):"),
    "rl_capture_title": ("Chụp avatar + tên của {name} trên thẻ rally", "Capture {name}'s avatar + name on a rally card"),
    "rl_joined": ("đã tham gia {n}", "{n} joined"),
    "rl_window": ("Game của {user}: sẵn sàng", "{user}'s game: ready"),
})
