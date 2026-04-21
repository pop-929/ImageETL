from __future__ import annotations

import re
from enum import IntEnum
from pathlib import PurePosixPath
from typing import ClassVar, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


_WINDOWS_DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")


class AssetStatus(IntEnum):
    """资产生命周期状态机。"""

    NORMAL = 1
    TRASH = 2
    DELETED = 3


class AssetRecord(BaseModel):
    """系统内部流转的轻量资产元数据对象。"""

    model_config: ClassVar[ConfigDict] = ConfigDict(from_attributes=True, extra="forbid")

    id: int | None = None
    file_hash: str = Field(..., min_length=16, max_length=16)
    file_path: str = Field(..., description="相对工作区根目录的 POSIX 风格路径")
    status: AssetStatus = AssetStatus.NORMAL
    meta_json: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def reject_extra_attributes_from_object_input(cls, value: object) -> object:
        """在 attribute-source 输入路径上也拒绝额外字段混入。"""

        if isinstance(value, dict):
            return cast(object, value)

        allowed_fields = set(cls.model_fields)
        attribute_names: set[str] = set()

        for name in dir(value):
            if name.startswith("_"):
                continue

            attribute_value = cast(object, getattr(value, name))
            if callable(attribute_value):
                continue

            attribute_names.add(name)

        extra_attributes = attribute_names - allowed_fields
        if extra_attributes:
            extras = ", ".join(sorted(extra_attributes))
            raise ValueError(f"AssetRecord 禁止额外属性输入: {extras}")

        return value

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


class AssetVectorRecord(BaseModel):
    """`asset_vectors` 表对应的向量合同对象。"""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    asset_id: int = Field(..., ge=1)
    model_name: str = Field(..., min_length=1, max_length=64)
    vector_blob: bytes = Field(..., min_length=1)
    update_timestamp: str = Field(..., min_length=1, max_length=32)
