"""Chữ giao diện Chào Mỹ Nhân (vi, en)."""

from core.i18n import register

register({
    "gr_hint": ("Mở màn hình Mỹ Nhân trên mọi cửa sổ game. Bot chào lần lượt từng game, bấm cho hội thoại chạy hết, cứ vài giây xem lại; game nào thấy \"Chào 10/10\" thì xong.",
                "Open the Beauty screen in every game window. The bot greets each game in turn, clicks through the dialogue, checks again every few seconds; a game is done at \"Greet 10/10\"."),
    "gr_interval": ("Xem lại sau (giây)", "Recheck every (s)"),
    "gr_greets": ("đã chào {n}", "{n} greets"),
})
