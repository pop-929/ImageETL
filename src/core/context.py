from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Self
from pydantic import ValidationError
from .config import AppConfig, RuntimeConfig
from .exceptions import (
    ConfigError,
    ConfigFileMissingError,
    ConfigValidationError,
    InvalidWorkspaceError,
)
from .logging import initialize_logging
from ..infrastructure.system import HardwareCheck, LockManager


class WorkspaceContext:
    """持有当前运行会话状态的工作区上下文。

    Attributes:
        runtime: 来自 CLI 的运行时配置。
        app: 从 config.yaml 加载的静态配置根模型。
    """

    def __init__(self, runtime_cfg: RuntimeConfig, app_cfg: AppConfig):
        """初始化上下文对象。

        Args:
            runtime_cfg: 运行时配置。
            app_cfg: 静态业务配置。
        """

        self.runtime = runtime_cfg
        self.app = app_cfg
        self._lock_manager: LockManager | None = None

    @classmethod
    @contextmanager
    def bootstrap(cls, runtime_cfg: RuntimeConfig) -> Generator[Self, None, None]:
        """按 Phase 1 启动顺序构建工作区上下文。

        Args:
            runtime_cfg: 来自 CLI 的运行时配置。

        Yields:
            WorkspaceContext: 可供后续 Phase 使用的运行上下文。

        Raises:
            InvalidWorkspaceError: 工作区目录结构非法。
            ConfigError: 配置缺失、依赖缺失或读取失败。
            ConfigValidationError: 配置内容无法通过解析或模型校验。
            SystemExit: 设备校验失败时立即退出。
        """

        # 先做硬件熔断，避免无意义地触碰用户工作区。
        HardwareCheck.validate_device(runtime_cfg.device)

        app_cfg = cls.load_app_config(runtime_cfg)
        lock_manager = LockManager(runtime_cfg.lock_file_path)
        lock_manager.acquire()
        initialize_logging()

        context = cls(runtime_cfg=runtime_cfg, app_cfg=app_cfg)
        context._lock_manager = lock_manager

        try:
            yield context
        finally:
            if context._lock_manager is not None:
                context._lock_manager.release()
                context._lock_manager = None

    def get_db_connection_string(self) -> str:
        """返回当前工作区的 SQLite 连接串。

        Returns:
            str: 指向 metadata.db 的 SQLAlchemy 连接串。
        """

        return f"sqlite:///{self.runtime.metadata_db_path.as_posix()}"

    @classmethod
    def load_app_config(cls, runtime_cfg: RuntimeConfig) -> AppConfig:
        """读取并校验 config.yaml。

        Args:
            runtime_cfg: 当前运行时配置。

        Returns:
            AppConfig: 通过校验的静态配置对象。

        Raises:
            InvalidWorkspaceError: 工作区基础目录不存在或非法。
            ConfigError: 配置读取依赖缺失或文件读取失败。
            ConfigFileMissingError: 配置文件不存在。
            ConfigValidationError: YAML 解析或 Pydantic 校验失败。
        """

        workspace_root = runtime_cfg.workspace_root
        metadata_dir = runtime_cfg.metadata_dir_path
        config_path = runtime_cfg.config_file_path

        if not workspace_root.exists():
            raise InvalidWorkspaceError(workspace_root, detail="工作区路径不存在。")
        if not workspace_root.is_dir():
            raise InvalidWorkspaceError(workspace_root, detail="工作区根路径必须是目录。")
        if metadata_dir.exists() and not metadata_dir.is_dir():
            raise InvalidWorkspaceError(metadata_dir, detail=".image_etl 必须是目录。")
        if not metadata_dir.exists():
            raise InvalidWorkspaceError(
                workspace_root,
                detail="缺少 .image_etl 目录，请先执行 init。",
            )
        if not config_path.exists():
            raise ConfigFileMissingError(
                config_path,
                detail="未发现 config.yaml，请先执行 init。",
            )
        if not config_path.is_file():
            raise InvalidWorkspaceError(config_path, detail="config.yaml 必须是文件。")

        payload = cls._read_yaml_payload(config_path)

        try:
            return AppConfig.model_validate(payload)
        except ValidationError as exc:
            raise ConfigValidationError(
                config_path,
                detail=f"配置模型校验失败: {exc}",
            ) from exc

    @staticmethod
    def _read_yaml_payload(config_path: Path) -> object:
        """读取 YAML 并返回原始数据。

        Args:
            config_path: 配置文件路径。

        Returns:
            object: 由 YAML 解出的原始对象。

        Raises:
            ConfigError: 依赖缺失或文件读取失败。
            ConfigValidationError: YAML 语法非法。
        """

        try:
            import yaml
        except ImportError as exc:  # pragma: no cover - 依赖缺失路径
            raise ConfigError(
                config_path,
                detail="缺少 PyYAML，无法读取 config.yaml。",
            ) from exc

        try:
            with config_path.open("r", encoding="utf-8") as config_file:
                return yaml.safe_load(config_file)
        except OSError as exc:
            raise ConfigError(config_path, detail=f"读取配置失败: {exc}") from exc
        except yaml.YAMLError as exc:
            raise ConfigValidationError(
                config_path,
                detail=f"YAML 解析失败: {exc}",
            ) from exc