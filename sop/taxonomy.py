"""S2-TAX（字典与标签中心）接口桩。

真实对接点（README 第六节）：
    GET /api/tax/dicts/{dict_code}/entries?include_disabled=true
    -> [{value, label, status: active|disabled, parent}]

本工单只依赖「取值必须在字典内且未停用」这一条语义，其余（审核流、标签）
不在范围内，故用内存桩实现，字段与真实接口保持一致。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DictEntry:
    value: str
    label: str
    status: str = "active"  # active | disabled
    parent: str | None = None

    @property
    def disabled(self) -> bool:
        return self.status == "disabled"


class TaxonomyStore:
    def __init__(self, dicts: dict[str, list[DictEntry]] | None = None) -> None:
        self._dicts: dict[str, list[DictEntry]] = dict(dicts or {})

    def add(self, dict_code: str, entry: DictEntry) -> None:
        self._dicts.setdefault(dict_code, []).append(entry)

    def entries(self, dict_code: str, parent: str | None = None) -> list[DictEntry]:
        rows = self._dicts.get(dict_code, [])
        if parent is not None:
            rows = [e for e in rows if e.parent == parent]
        return list(rows)

    def get(self, dict_code: str, value: str) -> DictEntry | None:
        for e in self._dicts.get(dict_code, []):
            if e.value == str(value):
                return e
        return None
