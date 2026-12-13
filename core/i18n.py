"""
i18n.py
=======
Chữ hiển thị tiếng Việt / tiếng Anh. Dùng: tr("key", name=...).
Mỗi tính năng thêm chữ riêng bằng register({...}) - cùng dạng {key: (vi, en)}.
"""

import logging

log = logging.getLogger(__name__)

LANGUAGES = {"vi": "Tiếng Việt", "en": "English"}
_lang = "vi"
T = {}


def register(table):
    for k, v in table.items():
        if k in T and T[k] != v:
            log.warning(f"i18n: khóa trùng {k}")
        T[k] = v


def set_language(lang):
    global _lang
    _lang = lang if lang in LANGUAGES else "en"


def get_language():
    return _lang


def tr(_key, **kw):
    pair = T.get(_key)
    if pair is None:
        return _key
    text = pair[0] if _lang == "vi" else pair[1]
    try:
        return text.format(**kw) if kw else text
    except (KeyError, IndexError, ValueError):
        return text


def L(vi, en):
    """Chữ song ngữ viết tại chỗ (dùng cho log của bot): trả về bản theo ngôn ngữ app."""
    return vi if _lang == "vi" else en


from core import strings  # noqa: E402,F401  (đăng ký chữ dùng chung)
