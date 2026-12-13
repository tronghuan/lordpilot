"""Chữ giao diện Quay tướng (vi, en)."""

from core.i18n import register

register({
    "tv_hint": ("Mở bảng Tuyển mộ Tướng trong Quán rượu rồi bấm Bắt đầu. Gặp tướng Historic cần tuyển -> tự mua bằng General Token (hoặc dừng để tuyển tay); tướng khác -> bỏ qua. "
                "Bấm Làm mới liên tục an toàn: bảng có tướng Historic/Epic thì game chặn làm mới, không tốn gem thừa.",
                "Open the Recruit General panel in the Tavern, then press Start. A wanted Historic general -> bought with a General Token (or the bot stops for you); others -> skipped. "
                "Burst-clicking Refresh is safe: with a Historic/Epic general on the panel the game blocks refreshing, so no gems are wasted."),
    "tv_targets": ("Tướng cần tuyển", "Generals to recruit"),
    "tv_add_target": ("Thêm tướng", "Add general"),
    "tv_reset_counts": ("Đặt lại số đã tuyển", "Reset recruited counts"),
    "tv_reset_confirm": ("Đặt lại số tướng đã tuyển về 0?", "Reset the recruited counts to 0?"),
    "tv_got": ("đã tuyển {n}", "{n} recruited"),
    "tv_auto_buy": ("Tự mua bằng General Token", "Auto-buy with General Token"),
    "tv_burst": ("Số lần bấm Làm mới mỗi đợt", "Refresh clicks per burst"),
    "tv_click_gap": ("Cách nhau (giây)", "Gap between clicks (s)"),
    "tv_gem_per_refresh": ("Gem mỗi lần làm mới", "Gems per refresh"),
    "tv_gem_limit": ("Dừng khi tiêu tới (gem, 0 = không)", "Stop after spending (gems, 0 = never)"),
    "tv_window": ("Cửa sổ game", "Game window"),
    "tv_largest": ("cửa sổ lớn nhất", "largest window"),
    "tv_stats": ("Làm mới {r} lần (~{g} gem) · bỏ qua {k} tướng · {m} phút · {per} giây/lần",
                 "{r} refreshes (~{g} gems) · {k} skipped · {m} min · {per} s/refresh"),
})
