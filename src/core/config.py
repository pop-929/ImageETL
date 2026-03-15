from __future__ import annotations
from enum import StrEnum
from pathlib import Path
from typing import Literal
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    StrictStr,
    field_validator,
)


DEFAULT_CONFIG_VERSION = "1.0"


class ScenarioEnum(StrEnum):
    """支持的业务场景枚举。"""

    ANIME = "anime"
    COSER = "coser"
    AGENCY = "agency"


class DeduplicationConfig(BaseModel):
    """去重策略配置。"""

    model_config = ConfigDict(strict=True, extra="forbid")

    algorithm: Literal["minhash"] = "minhash"
    num_perm: int = Field(default=128, ge=64, le=256)
    min_jaccard_threshold: float = Field(default=0.85, ge=0.5, le=1.0)


class QualityControlConfig(BaseModel):
    """画质优选相关配置。"""

    model_config = ConfigDict(strict=True, extra="forbid")

    min_resolution_ratio: float = Field(default=0.9, ge=0.0)
    upscale_ratio: float = Field(default=1.2, ge=1.0)
    count_tolerance: int = Field(default=5, ge=0)


class LogicGates(BaseModel):
    """来自 config.yaml 的业务规则。"""

    model_config = ConfigDict(strict=True, extra="forbid")

    deduplication: DeduplicationConfig = Field(default_factory=DeduplicationConfig)
    quality_control: QualityControlConfig = Field(default_factory=QualityControlConfig)


class WorkspaceConfig(BaseModel):
    """工作区静态配置主体。"""

    model_config = ConfigDict(extra="forbid")

    version: StrictStr
    name: StrictStr
    uid: StrictStr
    scenario: ScenarioEnum
    created_at: StrictStr
    ai_models: dict[str, str] = Field(
        default_factory=lambda: {
            "clip": "ViT-B-32/openai",
            "arcface": "buffalo_l",
        }
    )
    logic_gates: LogicGates = Field(default_factory=LogicGates)


class AppConfig(BaseModel):
    """从 YAML 加载的静态配置。"""

    model_config = ConfigDict(extra="forbid")

    workspace: WorkspaceConfig


class RuntimeConfig(BaseModel):
    """来自 CLI 的运行时瞬态配置。"""

    model_config = ConfigDict(strict=True)

    workspace_root: Path
    device: Literal["cpu", "cuda", "openvino"]
    shadow_mode: bool = False
    ai_concurrency: PositiveInt = 1

    @field_validator("workspace_root")
    @classmethod
    def normalize_workspace_root(cls, value: Path) -> Path:
        """统一在边界上归一化路径。"""

        return value.expanduser().resolve()

    @property
    def metadata_dir_path(self) -> Path:
        """返回工作区元数据目录路径。"""

        return self.workspace_root / ".image_etl"

    @property
    def metadata_db_path(self) -> Path:
        """返回 metadata.db 路径。"""

        return self.metadata_dir_path / "metadata.db"

    @property
    def config_file_path(self) -> Path:
        """返回 config.yaml 路径。"""

        return self.metadata_dir_path / "config.yaml"

    @property
    def lock_file_path(self) -> Path:
        """返回 .lock 路径。"""

        return self.metadata_dir_path / ".lock"


def build_default_app_config(
    *,
    name: str,
    scenario: ScenarioEnum,
    uid: str,
    created_at: str,
) -> AppConfig:
    """构造初始化工作区时使用的默认静态配置。

    Args:
        name: 工作区可读名称。
        scenario: 工作区场景枚举。
        uid: 初始化时生成的稳定标识。
        created_at: ISO8601 创建时间戳。

    Returns:
        AppConfig: 带默认 workspace 根节点的配置对象。
    """

    return AppConfig(
        workspace=WorkspaceConfig(
            version=DEFAULT_CONFIG_VERSION,
            name=name,
            uid=uid,
            scenario=scenario,
            created_at=created_at,
            logic_gates=LogicGates(),
        )
    )