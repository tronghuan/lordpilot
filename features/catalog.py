"""
catalog.py
==========
Danh sách tính năng của app. `wave` = đợt phát hành (1 = làm trước).
`ready` = đã chuyển sang app mới; False -> tab hiện "đang phát triển".
`folder` = thư mục ảnh mẫu của tính năng (assets/templates/<lang>/<folder>).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Feature:
    id: str
    icon: str
    wave: int
    ready: bool = False
    has_templates: bool = True
    in_menu: bool = True
    new: bool = False          # tính năng mới hoàn toàn (không có ở các tool cũ)

    @property
    def name_key(self):
        return f"feat_{self.id}"

    @property
    def desc_key(self):
        return f"feat_{self.id}_desc"


FEATURES = [
    Feature("core", "⚙", 1, ready=True, in_menu=False),     # ảnh mẫu dùng chung (nhận tỉ lệ/ngôn ngữ)
    Feature("boss_hunt", "⚔", 1, ready=True),
    Feature("launcher", "🚀", 1, ready=True, has_templates=False),
    Feature("viking", "🛡", 2, ready=True),
    Feature("daily_vip", "🎁", 2, ready=True),
    Feature("rallies", "🤝", 2, ready=True),
    Feature("greet", "💐", 2, ready=True),
    Feature("black_market", "🛒", 3, ready=True),
    Feature("tavern", "🎲", 3, ready=True),
    Feature("clicker", "🖱", 3, ready=True, has_templates=False),
    Feature("bubble", "🕊", 3, ready=True, new=True),
    Feature("coord_share", "🌐", 4, has_templates=False, new=True),
]

BY_ID = {f.id: f for f in FEATURES}


def with_templates():
    return [f for f in FEATURES if f.has_templates]


def in_menu():
    return [f for f in FEATURES if f.in_menu]
