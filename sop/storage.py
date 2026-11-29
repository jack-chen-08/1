"""attachment 的对象存储桩。

真实对接点（README 第六节）：
    HEAD /api/oss/objects/{key}  -> 200 存在 + x-owner-instance 头
本工单要求：附件必须存在，且属于该 SOP 实例（防跨实例串用）。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StoredFile:
    key: str
    instance_id: str
    size: int = 0
    content_type: str = "application/octet-stream"


class FileStore:
    def __init__(self, files: list[StoredFile] | None = None) -> None:
        self._files: dict[str, StoredFile] = {}
        for f in files or []:
            self.put(f)

    def put(self, f: StoredFile) -> None:
        self._files[f.key] = f

    def get(self, key: str) -> StoredFile | None:
        return self._files.get(str(key))
