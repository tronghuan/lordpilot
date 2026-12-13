"""
notify.py
=========
Báo cho người dùng khi bot có việc đáng chú ý (tuyển được tướng, bot dừng, nhận quà xong...):
âm thanh (winsound) + Telegram (tùy chọn, cài ở trang Cài đặt). Mọi thứ chạy luồng nền.
Cài đặt: settings["notify"] = {sound, telegram: {enabled, token, chat_id, photo}}.
"""

import logging
import os
import threading
import time
import winsound

import requests

log = logging.getLogger("notify")
API = "https://api.telegram.org/bot{token}/{method}"

TUNES = {
    "good": [(784, 120), (988, 120), (1175, 120), (1568, 350), (0, 120)] * 2,   # tuyển được / xong việc
    "stop": [(660, 250), (0, 80), (440, 450)],                                 # bot dừng
    "alert": [(1200, 150), (0, 100)] * 3,                                      # cần người dùng xem
}


def _play(notes):
    for freq, ms in notes:
        if freq:
            winsound.Beep(freq, ms)
        else:
            time.sleep(ms / 1000)


def play(kind):
    threading.Thread(target=_play, args=(TUNES.get(kind, TUNES["alert"]),), daemon=True).start()


# ======================================================================== Telegram
def tg_call(token, method, data=None, files=None, timeout=15):
    r = requests.post(API.format(token=token.strip(), method=method), data=data, files=files, timeout=timeout)
    try:
        js = r.json()
    except ValueError:
        raise RuntimeError(f"HTTP {r.status_code}")
    if not js.get("ok"):
        raise RuntimeError(js.get("description") or f"HTTP {r.status_code}")
    return js["result"]


def tg_send(token, chat_id, text, photo=None):
    text = text[:4000]
    if photo and os.path.exists(photo):
        short = len(text) <= 1000
        with open(photo, "rb") as f:
            res = tg_call(token, "sendPhoto", {"chat_id": chat_id, "caption": text if short else text.split("\n")[0]},
                          {"photo": f}, timeout=60)
        if short:
            return res
    return tg_call(token, "sendMessage", {"chat_id": chat_id, "text": text})


def tg_detect_chat(token):
    """Chat gần nhất đã nhắn cho bot Telegram: (chat_id, mô tả) hoặc None."""
    for upd in reversed(tg_call(token, "getUpdates", {"timeout": 0})):
        msg = upd.get("message") or upd.get("channel_post") or upd.get("my_chat_member") or {}
        chat = msg.get("chat")
        if chat:
            title = chat.get("title") or " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")])) \
                or chat.get("username") or ""
            return str(chat["id"]), f"{title} ({chat['id']})"
    return None


def cfg(settings):
    return settings["notify"]


def send(settings, text, photo=None, sound=None):
    """Phát âm thanh `sound` (good / stop / alert, nếu bật) + gửi Telegram (nếu bật). Không bao giờ ném lỗi."""
    c = cfg(settings)
    if sound and c.get("sound", True):
        try:
            play(sound)
        except Exception:
            pass
    tg = c.get("telegram") or {}
    if not (tg.get("enabled") and tg.get("token") and tg.get("chat_id")):
        return

    def work():
        try:
            tg_send(tg["token"], tg["chat_id"], text, photo if tg.get("photo", True) else None)
        except Exception as e:
            log.warning(f"Telegram: {e}")

    threading.Thread(target=work, daemon=True).start()
