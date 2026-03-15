from __future__ import annotations
import json
import os
import socket
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..core.exceptions import HardwareValidationError, WorkspaceLockedError


class HardwareCheck:
    """运行时后端可用性校验。"""

    _PROVIDER_MAP: dict[str, str] = {
        "cuda": "CUDAExecutionProvider",
        "openvino": "OpenVINOExecutionProvider",
    }

    @staticmethod
    def validate_device(device_name: str) -> None:
        """按 Fail-Fast 原则校验设备后端并在失败时立即退出。

        Args:
            device_name: 目标后端名称，支持 cpu/cuda/openvino。

        Raises:
            HardwareValidationError: 当设备不可用、依赖缺失或传入非法后端时立即失败。
        """

        normalized = device_name.strip().lower()
        if normalized == "cpu":
            return

        if normalized not in HardwareCheck._PROVIDER_MAP:
            raise HardwareValidationError(
                device_name,
                detail="仅支持 cpu/cuda/openvino，且不会自动降级。",
            )

        provider_name = HardwareCheck._PROVIDER_MAP[normalized]
        try:
            import onnxruntime as ort
        except ImportError as exc:  # pragma: no cover - 依赖缺失路径
            raise HardwareValidationError(
                normalized,
                detail="onnxruntime 未安装，无法校验所请求后端。",
            ) from exc

        providers = set(ort.get_available_providers())
        if provider_name not in providers:
            provider_list = ", ".join(sorted(providers)) or "<none>"
            raise HardwareValidationError(
                normalized,
                detail=(
                    f"请求 provider={provider_name} 不可用，当前可用: {provider_list}。"
                    "不会自动回退到其他后端。"
                ),
            )


class LockManager:
    """文件系统级排他锁，使用原子创建避免竞态。"""

    _UNKNOWN = "Unknown/Corrupted"

    def __init__(self, lock_path: Path):
        """初始化锁管理器。

        Args:
            lock_path: 工作区锁文件路径。
        """

        self.lock_path = lock_path
        self._acquired = False

    def acquire(self) -> None:
        """原子获取锁并写入可诊断元数据。

        Raises:
            WorkspaceLockedError: 锁已存在时抛出，并附带持有者信息。
            OSError: 写锁文件、落盘或路径操作失败时透传。
        """

        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        payload = self._build_metadata_payload()

        try:
            with self.lock_path.open("x", encoding="utf-8") as lock_file:
                json.dump(payload, lock_file, ensure_ascii=True)
                lock_file.flush()
                os.fsync(lock_file.fileno())
        except FileExistsError:
            self._raise_lock_conflict()

        self._acquired = True

    def release(self) -> None:
        """释放当前实例已获取的锁。

        Notes:
            仅当本实例成功 acquire 后才执行删除，避免误删其他实例锁。

        Raises:
            OSError: unlink 失败时透传，不吞掉系统错误。
        """

        if not self._acquired:
            return

        self.lock_path.unlink()
        self._acquired = False

    def _raise_lock_conflict(self) -> None:
        """解析已有锁并抛出可操作冲突异常。"""

        raise self.build_lock_error(self.lock_path)

    @classmethod
    def build_lock_error(cls, lock_path: Path) -> WorkspaceLockedError:
        """基于现有锁文件内容构造冲突异常。

        Args:
            lock_path: 锁文件路径。

        Returns:
            WorkspaceLockedError: 含锁持有者信息的异常对象。
        """

        metadata = cls.read_lock_metadata(lock_path)

        return WorkspaceLockedError(
            lock_path,
            pid=metadata["pid"],
            hostname=metadata["hostname"],
            timestamp=metadata["timestamp"],
            detail=f"If this is a stale lock, manually delete: {lock_path}",
        )

    @classmethod
    def read_lock_metadata(cls, lock_path: Path) -> dict[str, str]:
        """读取锁文件元数据，损坏时回退到 Unknown/Corrupted。

        Args:
            lock_path: 锁文件路径。

        Returns:
            dict[str, str]: 包含 pid、hostname、timestamp 的字典。
        """

        pid = cls._UNKNOWN
        hostname = cls._UNKNOWN
        timestamp = cls._UNKNOWN

        try:
            with lock_path.open("r", encoding="utf-8") as lock_file:
                content = lock_file.read().strip()
            if content:
                data = json.loads(content)
                if isinstance(data, dict):
                    pid = cls._stringify_field(data.get("pid"), default=cls._UNKNOWN)
                    hostname = cls._stringify_field(
                        data.get("hostname"), default=cls._UNKNOWN
                    )
                    timestamp = cls._stringify_field(
                        data.get("timestamp"), default=cls._UNKNOWN
                    )
        except (OSError, json.JSONDecodeError, ValueError):
            # 读取失败或内容损坏时保持 Unknown/Corrupted。
            pass

        return {
            "pid": pid,
            "hostname": hostname,
            "timestamp": timestamp,
        }

    @staticmethod
    def _build_metadata_payload() -> dict[str, Any]:
        """构造并返回锁文件元数据。"""

        return {
            "pid": os.getpid(),
            "hostname": socket.gethostname(),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def _stringify_field(value: Any, *, default: str) -> str:
        """将字段安全转成字符串，空值回退到默认值。"""

        if value is None:
            return default
        text = str(value).strip()
        return text or default
