"""
templates.py
============
Thư viện ảnh mẫu theo NGÔN NGỮ GAME.

Một "ảnh mẫu" = (tính năng, tên), vd ("boss_hunt", "Step7"). Mỗi ảnh mẫu có thể có
nhiều file (bản chính "<tên>.png" + bản phụ "<tên>__2.png", "<tên>__3.png"...), bot dùng
file khớp nhất.

Tìm file theo thứ tự (dừng ở tầng đầu tiên có file):
  1. ảnh người dùng tự chụp   DATA/my_templates/<lang>/<tính năng>/<tên>.png
  2. ảnh đi kèm app           assets/templates/<lang>/<tính năng>/<tên>.png
  3. ảnh chung mọi ngôn ngữ   assets/templates/common/<tính năng>/<tên>.png
  4. ảnh của ngôn ngữ còn lại (icon không chữ thường dùng được luôn; có chữ thì sẽ
     không khớp -> danh sách "ảnh còn thiếu" nhắc người dùng chụp)

ref = kích thước client (w, h) của cửa sổ game lúc chụp ảnh -> đoán tỉ lệ nhanh.
  ảnh đi kèm: assets/templates/refs.json; ảnh tự chụp: my_templates/meta.json.
"""

import glob
import logging
import os
import re
import shutil
import threading
from dataclasses import dataclass

from core import paths
from core.settings import read_json, write_json

log = logging.getLogger(__name__)

GAME_LANGS = ("vi", "en")
COMMON = "common"
EXTRA_RE = re.compile(r"^(.*)__\d+$")


@dataclass
class TemplateFile:
    path: str
    source: str          # user / bundled / common / fallback
    lang: str
    ref: tuple = None    # (w, h) client lúc chụp, None = không rõ


def _norm(rel):
    return rel.replace("\\", "/")


class Library:
    def __init__(self):
        self._lock = threading.RLock()
        self.reload()

    def reload(self):
        with self._lock:
            refs = read_json(os.path.join(paths.BUNDLED_TPL_DIR, "refs.json"), {}) or {}
            self.bundled_refs = {lang: {_norm(k): tuple(v) for k, v in d.items()} for lang, d in refs.items()}
            self.user_meta = read_json(paths.USER_TPL_META, {}) or {}
            self.manifest = read_json(paths.TEMPLATE_MANIFEST, {}) or {}
            self._listing = {}

    # ------------------------------------------------------------------ liệt kê
    def _files_in(self, folder):
        """{tên ảnh mẫu: [đường dẫn tương đối .png]} trong 1 thư mục tính năng (có cache)."""
        hit = self._listing.get(folder)
        if hit is None:
            hit = self._listing[folder] = self._scan(folder)
        return hit

    @staticmethod
    def _scan(folder):
        out = {}
        if not os.path.isdir(folder):
            return out
        for p in glob.glob(os.path.join(folder, "**", "*.png"), recursive=True):
            rel = _norm(os.path.relpath(p, folder))
            stem = rel[:-4]
            m = EXTRA_RE.match(stem)
            name = m.group(1) if m else stem
            out.setdefault(name, []).append(rel)
        for v in out.values():
            v.sort(key=lambda r: (EXTRA_RE.match(r[:-4]) is not None, r))
        return out

    def _dirs(self, feature, lang):
        return [
            ("user", lang, os.path.join(paths.USER_TPL_DIR, lang, feature)),
            ("bundled", lang, os.path.join(paths.BUNDLED_TPL_DIR, lang, feature)),
            ("common", COMMON, os.path.join(paths.BUNDLED_TPL_DIR, COMMON, feature)),
        ]

    def names(self, feature):
        """Mọi tên ảnh mẫu của tính năng (theo manifest + file có thật ở mọi ngôn ngữ)."""
        names = set(self.manifest.get("features", {}).get(feature, {}).get("keys", {}))
        for lang in GAME_LANGS:
            for _src, _l, folder in self._dirs(feature, lang):
                names.update(self._files_in(folder))
        return sorted(names, key=lambda n: (n.count("/"), n.lower()))

    def description(self, feature, name, ui_lang):
        f = self.manifest.get("features", {}).get(feature, {})
        d = f.get("keys", {}).get(name)
        if not d:
            d = next((v for p, v in f.get("prefix_desc", {}).items() if name.startswith(p)), None)
        if not d:
            return ""
        return d[0] if ui_lang == "vi" else d[1]

    def is_probe(self, feature, name):
        return [feature, name] in self.manifest.get("probes", [])

    def probes(self):
        return [tuple(p) for p in self.manifest.get("probes", [])]

    # ------------------------------------------------------------------ tìm file
    def _ref(self, source, lang, feature, rel):
        key = f"{feature}/{rel}"
        if source == "user":
            v = self.user_meta.get(f"{lang}/{key}", {}).get("client")
        else:
            v = self.bundled_refs.get(lang, {}).get(key)
        return tuple(v) if v else None

    def files(self, feature, name, lang, fallback=True):
        """Các file của ảnh mẫu cho ngôn ngữ game `lang` (tầng đầu tiên có file)."""
        with self._lock:
            for source, l, folder in self._dirs(feature, lang):
                rels = self._files_in(folder).get(name)
                if rels:
                    return [TemplateFile(os.path.join(folder, r), source, l, self._ref(source, l, feature, r))
                            for r in rels]
            if fallback:
                for other in GAME_LANGS:
                    if other == lang:
                        continue
                    got = self.files(feature, name, other, fallback=False)
                    if got:
                        return [TemplateFile(f.path, "fallback", f.lang, f.ref) for f in got]
        return []

    def status(self, feature, name):
        """{lang: nguồn tốt nhất ('user'/'bundled'/'common') hoặc None}."""
        out = {}
        for lang in GAME_LANGS:
            got = self.files(feature, name, lang, fallback=False)
            out[lang] = got[0].source if got else None
        return out

    def optional(self, feature, name):
        """Ảnh không bắt buộc (vd nhãn boss: chỉ cần cho loại boss người dùng đánh)."""
        prefixes = self.manifest.get("features", {}).get(feature, {}).get("optional", [])
        return any(name.startswith(p) for p in prefixes)

    def missing(self, feature, lang):
        return [n for n in self.names(feature)
                if not self.optional(feature, n) and not self.files(feature, name=n, lang=lang, fallback=False)]

    # ------------------------------------------------------------------ ảnh người dùng
    def user_path(self, feature, name, lang, extra=0):
        fname = f"{name}.png" if not extra else f"{name}__{extra}.png"
        return os.path.join(paths.USER_TPL_DIR, lang, feature, *fname.split("/"))

    def save_user(self, feature, name, lang, img, client_size, add=False):
        """Lưu ảnh người dùng chụp. add=True -> thêm bản phụ, không thay ảnh chính."""
        from core.matcher import write_image
        with self._lock:
            extra = 0
            if add and os.path.exists(self.user_path(feature, name, lang)):
                extra = 2
                while os.path.exists(self.user_path(feature, name, lang, extra)):
                    extra += 1
            path = self.user_path(feature, name, lang, extra)
            write_image(path, img)
            self._listing.clear()
            rel = _norm(os.path.relpath(path, os.path.join(paths.USER_TPL_DIR, lang, feature)))
            self.user_meta[f"{lang}/{feature}/{rel}"] = {"client": list(client_size)}
            write_json(paths.USER_TPL_META, self.user_meta)
            return path

    def import_file(self, feature, name, lang, src, client_size=None, add=False):
        from core.matcher import read_image
        img = read_image(src)
        if img is None:
            raise ValueError("not an image")
        if client_size:
            return self.save_user(feature, name, lang, img, client_size, add)
        with self._lock:
            path = self.user_path(feature, name, lang)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            shutil.copyfile(src, path)
            self._listing.clear()
            return path

    def reset_user(self, feature, name, lang):
        """Xoá ảnh NGƯỜI DÙNG tự chụp của ảnh mẫu này (quay về ảnh đi kèm app)."""
        with self._lock:
            folder = os.path.join(paths.USER_TPL_DIR, lang, feature)
            for rel in self._files_in(folder).get(name, []):
                os.remove(os.path.join(folder, rel))
                self.user_meta.pop(f"{lang}/{feature}/{rel}", None)
            self._listing.clear()
            write_json(paths.USER_TPL_META, self.user_meta)
