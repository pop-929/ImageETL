from __future__ import annotations

import hashlib
import os
import sqlite3
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..core.exceptions import ShadowConflictError


_HEADER_HASH_BYTES = 4096


@dataclass(frozen=True, slots=True)
class FileFingerprint:
    """影子库冲突判断所需的最小文件指纹。"""

    size: int
    mtime: float
    header_hash: str


class ShadowController:
    """管理 shadow mode 启动阶段的本地数据库挂载。"""

    def __init__(self, workspace_uid: str):
        """基于工作区稳定 UID 计算并准备影子库路径。"""

        normalized_uid = workspace_uid.strip()
        if not normalized_uid:
            raise ValueError("workspace_uid 不能为空。")

        self.workspace_uid = normalized_uid
        self.temp_dir = Path(tempfile.gettempdir()) / "ImageETL"
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.temp_path = self.temp_dir / f"{self.workspace_uid}.db"

    def stage(self, source_db: Path) -> Path:
        """在启动阶段准备可用的影子数据库路径。"""

        source_path = source_db.expanduser()
        self._validate_stage_paths(source_path)

        if not source_path.exists():
            return self._initialize_empty_shadow_db()

        if not self.temp_path.exists():
            shutil.copy2(source_path, self.temp_path)
            return self.temp_path

        source_fingerprint = self._fingerprint(source_path)
        shadow_fingerprint = self._fingerprint(self.temp_path)

        if source_fingerprint != shadow_fingerprint:
            raise ShadowConflictError(
                source_path,
                self.temp_path,
                detail=(
                    "检测到影子库与源库指纹不一致。"
                    "请手工删除影子库以丢弃本地进度，或确认后手工覆盖源库。"
                ),
            )

        return self.temp_path

    def commit(self, source_db: Path) -> None:
        """在退出阶段将影子库安全回写到工作区源库。"""

        source_path = source_db.expanduser()
        self._validate_commit_paths(source_path)
        sidecar_path = self._build_sidecar_path(source_path)

        try:
            self._vacuum_shadow_db()
            shutil.copy2(self.temp_path, sidecar_path)
            os.replace(sidecar_path, source_path)
        except Exception:
            self._cleanup_sidecar(sidecar_path)
            raise

    def _initialize_empty_shadow_db(self) -> Path:
        """在缺失源库时创建可直接使用的空影子库文件。"""

        # 源库不存在意味着本次会话从空库启动，运行时真理切换到新的 shadow 文件。
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.temp_path.write_bytes(b"")
        return self.temp_path

    def _validate_stage_paths(self, source_db: Path) -> None:
        """校验 stage 阶段涉及的源库与影子库路径形态。"""

        if not source_db.is_absolute():
            raise ValueError("source_db 必须是绝对路径。")
        if source_db.exists() and not source_db.is_file():
            raise ValueError("source_db 若存在则必须是文件。")
        if self.temp_path.exists() and not self.temp_path.is_file():
            raise ValueError("shadow temp_path 若存在则必须是文件。")

    def _validate_commit_paths(self, source_db: Path) -> None:
        """校验 commit 阶段涉及的源库与影子库路径形态。"""

        if not source_db.is_absolute():
            raise ValueError("source_db 必须是绝对路径。")
        if source_db.exists() and not source_db.is_file():
            raise ValueError("source_db 若存在则必须是文件。")
        if not source_db.parent.exists():
            raise ValueError("source_db 父目录不存在。")
        if not source_db.parent.is_dir():
            raise ValueError("source_db 父路径必须是目录。")
        if not self.temp_path.exists():
            raise ValueError("shadow temp_path 不存在，无法执行回写。")
        if not self.temp_path.is_file():
            raise ValueError("shadow temp_path 必须是文件。")

    def _vacuum_shadow_db(self) -> None:
        """对影子库执行 VACUUM，确保回写前完成压缩。"""

        # 这里故意使用一个极短生命周期的 sqlite3 连接。
        # 若上层仍未释放数据库句柄，VACUUM 会直接失败并按 Fail-Fast 中止回写。
        connection = sqlite3.connect(self.temp_path)
        try:
            connection.execute("VACUUM")
        finally:
            connection.close()

    @staticmethod
    def _build_sidecar_path(source_db: Path) -> Path:
        """构造与源库同目录的 sidecar 文件路径。"""

        return source_db.with_name(f"{source_db.name}.new")

    @staticmethod
    def _cleanup_sidecar(sidecar_path: Path) -> None:
        """在回写失败时尽量清理残留 sidecar，但不掩盖原始异常。"""

        try:
            if sidecar_path.exists():
                sidecar_path.unlink()
        except OSError:
            pass

    @staticmethod
    def _fingerprint(db_path: Path) -> FileFingerprint:
        """计算数据库文件的大小、修改时间与头部摘要。"""

        primary_stat = db_path.stat()
        wal_path = db_path.with_name(f"{db_path.name}-wal")

        total_size = primary_stat.st_size
        latest_mtime = primary_stat.st_mtime
        header_chunks: list[bytes] = []

        with db_path.open("rb") as db_file:
            header_chunks.append(db_file.read(_HEADER_HASH_BYTES))

        if wal_path.exists():
            wal_stat = wal_path.stat()
            total_size += wal_stat.st_size
            latest_mtime = max(latest_mtime, wal_stat.st_mtime)
            with wal_path.open("rb") as wal_file:
                header_chunks.append(wal_file.read(_HEADER_HASH_BYTES))

        header_hash = hashlib.md5(
            b"".join(header_chunks),
            usedforsecurity=False,
        ).hexdigest()
        return FileFingerprint(
            size=total_size,
            mtime=latest_mtime,
            header_hash=header_hash,
        )