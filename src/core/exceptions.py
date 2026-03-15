'''
Description: 
Author: pop
E-mail: pop929@qq.com
Date: 2026-03-08 16:36:07
Version: 1.0.1
LastEditTime: 2026-03-08 20:02:43
'''
from __future__ import annotations
from pathlib import Path


class ImageETLError(Exception):
    """ImageETL 领域基类异常。"""


class WorkspaceBootstrapError(ImageETLError):
    """工作区启动阶段失败。"""


class InvalidWorkspaceError(WorkspaceBootstrapError):
    """工作区结构缺失或非法。"""

    def __init__(self, workspace_root: Path, detail: str | None = None) -> None:
        message = f"无效工作区: {workspace_root}"
        if detail:
            message = f"{message}。{detail}"
        super().__init__(message)
        self.workspace_root = workspace_root
        self.detail = detail


class ConfigError(WorkspaceBootstrapError):
    """配置相关异常基类。"""

    def __init__(self, config_path: Path, detail: str | None = None) -> None:
        message = f"配置错误: {config_path}"
        if detail:
            message = f"{message}。{detail}"
        super().__init__(message)
        self.config_path = config_path
        self.detail = detail


class ConfigFileMissingError(ConfigError):
    """配置文件不存在。"""


class ConfigValidationError(ConfigError):
    """配置内容无法通过模型校验。"""


class WorkspaceLockedError(WorkspaceBootstrapError):
    """工作区已被其他进程锁定。"""

    def __init__(
        self,
        lock_path: Path,
        *,
        pid: str = "Unknown/Corrupted",
        hostname: str = "Unknown/Corrupted",
        timestamp: str = "Unknown/Corrupted",
        detail: str | None = None,
    ) -> None:
        message = (
            f"工作区已锁定: {lock_path}。"
            f"持有者 pid={pid}, hostname={hostname}, timestamp={timestamp}。"
            f"若确认为陈旧锁，请手工删除: {lock_path}。"
        )
        if detail:
            message = f"{message} {detail}"
        super().__init__(message)
        self.lock_path = lock_path
        self.pid = pid
        self.hostname = hostname
        self.timestamp = timestamp
        self.detail = detail


class HardwareValidationError(WorkspaceBootstrapError):
    """硬件后端校验失败。"""

    def __init__(self, device: str, detail: str | None = None) -> None:
        message = f"硬件后端不可用: {device}"
        if detail:
            message = f"{message}。{detail}"
        super().__init__(message)
        self.device = device
        self.detail = detail