from __future__ import annotations

import re
from enum import IntEnum
from pathlib import PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


_WINDOWS_DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")


class AssetStatus(IntEnum):
    """资产生命周期状态机。"""

    NORMAL = 1
    TRASH = 2
    DELETED = 3


class AssetRecord(BaseModel):
    """系统内部流转的轻量资产元数据对象。"""

    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    file_hash: str = Field(..., min_length=16, max_length=16)
    file_path: str = Field(..., description="相对工作区根目录的 POSIX 风格路径")
    status: AssetStatus = AssetStatus.NORMAL
    meta_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("file_path")
    @classmethod
    def validate_file_path(cls, value: str) -> str:
        """校验数据库入库路径必须为相对工作区根目录的 POSIX 风格。"""

        # 路径约束必须在模型层直接失败，禁止把绝对路径或平台特定路径写入数据库。
        if not value:
            raise ValueError("file_path 不能为空。")
        if value != value.strip():
            raise ValueError("file_path 不能包含首尾空白。")
        if "\\" in value:
            raise ValueError("file_path 必须使用 POSIX 风格路径，禁止反斜杠。")
        if _WINDOWS_DRIVE_PATTERN.match(value):
            raise ValueError("file_path 禁止包含盘符。")

        posix_path = PurePosixPath(value)
        normalized = posix_path.as_posix()

        if posix_path.is_absolute() or value.startswith("/"):
            raise ValueError("file_path 必须是相对路径，禁止绝对路径。")
        if normalized in {"", "."}:
            raise ValueError("file_path 必须指向工作区内的具体文件。")
        if value != normalized:
            raise ValueError("file_path 必须是规范的 POSIX 相对路径。")
        if ".." in posix_path.parts:
            raise ValueError("file_path 禁止包含父目录跳转。")

        return value