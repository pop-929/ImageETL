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
    DatabaseConnectionError,
    InvalidWorkspaceError,
    ShadowConflictError,
)
from .logging import initialize_logging
from ..infrastructure.db import DatabaseManager
from ..infrastructure.fs_shadow import ShadowController
from ..infrastructure.system import HardwareCheck, LockManager


class WorkspaceContext:
    """持有当前运行会话状态的工作区上下文。

    Attributes:
        runtime: 来自 CLI 的运行时配置。
        app: 从 config.yaml 加载的静态配置根模型。
        db_manager: 未来用于管理活动数据库句柄的运行时对象。
        shadow_controller: 未来用于管理影子库生命周期的运行时对象。
        active_db_path: 当前会话实际使用的数据库路径。
    """

    def __init__(self, runtime_cfg: RuntimeConfig, app_cfg: AppConfig):
        """初始化上下文对象。

        Args:
            runtime_cfg: 运行时配置。
            app_cfg: 静态业务配置。
        """

        self.runtime = runtime_cfg
        self.app = app_cfg
        self.db_manager: DatabaseManager | None = None
        self.shadow_controller: ShadowController | None = None
        self.active_db_path = runtime_cfg.metadata_db_path
        self._lock_manager: LockManager | None = None
        self._shadow_commit_enabled = False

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
            ShadowConflictError: 后续阶段挂载影子库时发现冲突。
            DatabaseConnectionError: 后续阶段接入数据库时连接或初始化失败。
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
            context._initialize_runtime_resources()
            context._shadow_commit_enabled = True
            yield context
        finally:
            context._teardown_runtime_resources()

    def get_db_connection_string(self) -> str:
        """返回当前会话活动数据库的 SQLite 连接串。

        Returns:
            str: 指向活动数据库文件的 SQLAlchemy 连接串。
        """

        return f"sqlite:///{self.active_db_path.as_posix()}"

    @property
    def active_db_mode(self) -> str:
        """返回当前会话活动数据库模式。"""

        if self.shadow_controller is not None:
            return "shadow"
        return "direct"

    def _teardown_runtime_resources(self) -> None:
        """按固定顺序释放 Phase 2 运行时资源边界。"""

        pending_error: Exception | None = None

        try:
            self._dispose_database_manager()
        except Exception as exc:
            pending_error = exc

        if pending_error is None:
            try:
                self._commit_shadow_database()
            except Exception as exc:
                pending_error = exc

        try:
            self._release_lock()
        except Exception as exc:
            if pending_error is None:
                pending_error = exc

        if pending_error is not None:
            raise pending_error

    def _initialize_runtime_resources(self) -> None:
        """按 Phase 2 顺序挂载影子库并初始化数据库。"""

        self.active_db_path = self._resolve_active_db_path()
        self.db_manager = DatabaseManager(self.active_db_path)

    def _resolve_active_db_path(self) -> Path:
        """根据运行时配置解析当前会话实际使用的数据库路径。"""

        source_db_path = self.runtime.metadata_db_path

        if not self.runtime.shadow_mode:
            self.shadow_controller = None
            return source_db_path

        shadow_controller = ShadowController(self.app.workspace.uid)
        active_db_path = shadow_controller.stage(source_db_path)
        self.shadow_controller = shadow_controller
        return active_db_path

    def _dispose_database_manager(self) -> None:
        """释放当前会话挂载的数据库资源。"""

        if self.db_manager is None:
            return

        try:
            self.db_manager.dispose()
        finally:
            self.db_manager = None

    def _commit_shadow_database(self) -> None:
        """在安全释放数据库句柄后执行影子库回写。"""

        if not self._shadow_commit_enabled:
            self.shadow_controller = None
            return
        if self.shadow_controller is None:
            return

        try:
            self.shadow_controller.commit(self.runtime.metadata_db_path)
        finally:
            self.shadow_controller = None
            self._shadow_commit_enabled = False

    def _release_lock(self) -> None:
        """释放当前工作区锁。"""

        if self._lock_manager is None:
            return

        try:
            self._lock_manager.release()
        finally:
            self._lock_manager = None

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