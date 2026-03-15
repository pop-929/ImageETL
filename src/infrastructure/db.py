from __future__ import annotations

import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

import sqlalchemy as sa

from ..core.exceptions import DatabaseConnectionError
from .db_schema import init_schema


class DatabaseManager:
    """管理 SQLite Engine、连接配置注入与基础读写上下文。"""

    def __init__(self, db_path: Path):
        """初始化数据库引擎并确保 Schema 已存在。"""

        self.db_path = self._validate_db_path(db_path)
        self.engine = self._create_engine()

        try:
            init_schema(self.engine)
        except Exception as exc:
            self._dispose_after_init_failure()
            raise DatabaseConnectionError(
                self.db_path,
                detail=f"初始化数据库 Schema 失败: {exc}",
            ) from exc

    @staticmethod
    def _validate_db_path(db_path: Path) -> Path:
        """按 Fail-Fast 原则校验数据库文件路径。"""

        candidate = db_path.expanduser()

        if not candidate.is_absolute():
            raise DatabaseConnectionError(candidate, detail="数据库路径必须是绝对路径。")

        parent_dir = candidate.parent
        if not parent_dir.exists():
            raise DatabaseConnectionError(candidate, detail="数据库父目录不存在。")
        if not parent_dir.is_dir():
            raise DatabaseConnectionError(candidate, detail="数据库父路径必须是目录。")
        if candidate.exists() and candidate.is_dir():
            raise DatabaseConnectionError(candidate, detail="数据库路径不能指向目录。")

        return candidate

    def _create_engine(self) -> sa.Engine:
        """创建带有 PRAGMA 注入的 SQLite Engine。"""

        try:
            engine = sa.create_engine(f"sqlite:///{self.db_path.as_posix()}")
        except Exception as exc:
            raise DatabaseConnectionError(
                self.db_path,
                detail=f"创建 SQLite Engine 失败: {exc}",
            ) from exc

        @sa.event.listens_for(engine, "connect")
        def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()

            try:
                journal_mode = cursor.execute("PRAGMA journal_mode=WAL;").fetchone()
                if journal_mode is None or str(journal_mode[0]).lower() != "wal":
                    raise RuntimeError(f"journal_mode 期望 wal，实际为 {journal_mode!r}")

                cursor.execute("PRAGMA synchronous=NORMAL;")
                synchronous = cursor.execute("PRAGMA synchronous;").fetchone()
                if synchronous is None or int(synchronous[0]) != 1:
                    raise RuntimeError(f"synchronous 期望 NORMAL(1)，实际为 {synchronous!r}")

                cursor.execute("PRAGMA foreign_keys=ON;")
                foreign_keys = cursor.execute("PRAGMA foreign_keys;").fetchone()
                if foreign_keys is None or int(foreign_keys[0]) != 1:
                    raise RuntimeError(f"foreign_keys 期望 ON(1)，实际为 {foreign_keys!r}")
            except Exception as exc:
                raise DatabaseConnectionError(
                    self.db_path,
                    detail=f"连接建立时注入 SQLite PRAGMA 失败: {exc}",
                ) from exc
            finally:
                cursor.close()

        return engine

    @contextmanager
    def transaction(self) -> Generator[sa.Connection, None, None]:
        """提供写事务作用域。"""

        transaction_context = None

        try:
            transaction_context = self.engine.begin()
            connection = transaction_context.__enter__()
        except Exception as exc:
            raise DatabaseConnectionError(
                self.db_path,
                detail=f"获取写事务连接失败: {exc}",
            ) from exc

        try:
            yield connection
        except Exception:
            if transaction_context is not None:
                transaction_context.__exit__(*sys.exc_info())
            raise
        else:
            if transaction_context is not None:
                transaction_context.__exit__(None, None, None)

    @contextmanager
    def reader(self) -> Generator[sa.Connection, None, None]:
        """提供只读连接作用域。"""

        reader_context = None

        try:
            reader_context = self.engine.connect()
            connection = reader_context.__enter__()
        except Exception as exc:
            raise DatabaseConnectionError(
                self.db_path,
                detail=f"获取只读连接失败: {exc}",
            ) from exc

        try:
            yield connection
        except Exception:
            if reader_context is not None:
                reader_context.__exit__(*sys.exc_info())
            raise
        else:
            if reader_context is not None:
                reader_context.__exit__(None, None, None)

    def dispose(self) -> None:
        """释放 Engine 连接池与相关句柄。"""

        try:
            self.engine.dispose()
        except Exception as exc:
            raise DatabaseConnectionError(
                self.db_path,
                detail=f"释放数据库连接池失败: {exc}",
            ) from exc

    def _dispose_after_init_failure(self) -> None:
        """在初始化失败时尽量释放已创建的连接资源。"""

        try:
            self.engine.dispose()
        except Exception:
            pass