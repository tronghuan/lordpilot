"""Chữ giao diện Chợ Đen (vi, en)."""

from core.i18n import register

register({
    "bm_hint": ("Mở Chợ Đen rồi bấm Bắt đầu. Bot tìm 6 ô hàng theo vị trí nút Làm mới, mua ô có món / giá bạn chọn (bấm vào ô giá rồi Xác nhận), hết món thì Làm mới. "
                "Lần đầu: chụp ảnh nút Làm mới và nút Xác nhận mua ở khung bên trái. Mặc định CHỈ THỬ (ghi log, không mua) - tắt khi đã thấy bot chọn đúng ô.",
                "Open the Black Market, then press Start. The bot locates the 6 slots from the Refresh button, buys slots showing an item / price you selected (click the price, then Confirm) and refreshes when nothing is left. "
                "First time: capture the Refresh button and the buy Confirm button on the left. DRY RUN by default (log only, no purchase) - turn it off once the bot picks the right slots."),
    "bm_dry_run": ("Chỉ thử (không mua thật)", "Dry run (no real purchase)"),
    "bm_real_confirm": ("Tắt chế độ chỉ thử? Bot sẽ MUA THẬT các ô khớp món đã chọn.", "Turn off dry run? The bot will REALLY BUY the matching slots."),
    "bm_max_refresh": ("Làm mới tối đa mỗi lượt", "Max refreshes per run"),
    "bm_max_buys": ("Mua tối đa mỗi lượt (0 = không giới hạn)", "Max purchases per run (0 = no limit)"),
    "bm_tpl_Refresh": ("Nút Làm mới", "Refresh button"),
    "bm_tpl_BuyConfirm": ("Nút Xác nhận mua", "Buy Confirm button"),
    "bm_capture_title": ("Chụp: {name}", "Capture: {name}"),
    "bm_items": ("Món muốn mua (ô khớp 1 ảnh đang chọn sẽ được mua)", "Items to buy (a slot matching any checked image is bought)"),
    "bm_add_icon": ("Thêm món (chụp icon)", "Add item (capture icon)"),
    "bm_add_price": ("Thêm giá (chụp ô giá)", "Add price (capture badge)"),
    "bm_item_name": ("Tên món / giá (vd stamina-3000):", "Item / price name (e.g. stamina-3000):"),
    "bm_kind_icon": ("icon món", "item icon"),
    "bm_kind_price": ("ô giá", "price badge"),
    "bm_no_items": ("Chưa có món nào - chụp icon món hàng.", "No items yet - capture an item icon."),
    "bm_need_refresh": ("Chụp ảnh nút Làm mới của Chợ Đen trước (khung bên trái).", "Capture the Black Market Refresh button first (left box)."),
    "bm_stats": ("Làm mới {r} lần · mua {b} lần", "{r} refreshes · {b} purchases"),
    "bm_dry_tag": ("[CHỈ THỬ]", "[DRY RUN]"),
})
