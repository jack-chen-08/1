"""object_ref 的对象存在性与可见性桩。

真实对接点（README 第六节）：
    GET /api/crm/{object_type}s/{id}        -> 404 表示不存在
    GET /api/iam/visibility?object=...      -> 判定执行人可见范围

桩只保留本工单需要的两条语义：对象存在、执行人可见。
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RefObject:
    type: str
    id: str
    label: str = ""
    visible_to: set[str] = field(default_factory=lambda: {"*"})


class ObjectStore:
    def __init__(self, objects: list[RefObject] | None = None) -> None:
        self._by_key: dict[tuple[str, str], RefObject] = {}
        for o in objects or []:
            self.add(o)

    def add(self, obj: RefObject) -> None:
        self._by_key[(obj.type, obj.id)] = obj

    def get(self, object_type: str, object_id: str) -> RefObject | None:
        return self._by_key.get((object_type, str(object_id)))

    def is_visible(self, object_type: str, object_id: str, actor_id: str) -> bool:
        obj = self.get(object_type, object_id)
        if obj is None:
            return False
        return "*" in obj.visible_to or actor_id in obj.visible_to
