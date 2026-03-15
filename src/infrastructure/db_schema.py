from __future__ import annotations

import sqlalchemy as sa


__all__ = ["metadata_obj", "t_assets", "t_vectors", "init_schema"]


# 全局元数据注册表，后续 DatabaseManager 直接依赖此处完成建表。
metadata_obj = sa.MetaData()


t_assets = sa.Table(
    "assets",
    metadata_obj,
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("file_hash", sa.String(16), unique=True, nullable=False, index=True),
    # 仅存相对工作区根目录的 POSIX 路径，禁止绝对路径或平台专属分隔符入库。
    sa.Column("file_path", sa.String(1024), nullable=False),
    sa.Column("status", sa.Integer, default=1, nullable=False, index=True),
    sa.Column("meta_json", sa.JSON, nullable=False, server_default="{}"),
    sqlite_autoincrement=True,
)


t_vectors = sa.Table(
    "asset_vectors",
    metadata_obj,
    sa.Column(
        "asset_id",
        sa.Integer,
        sa.ForeignKey("assets.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    sa.Column("model_name", sa.String(64), primary_key=True),
    sa.Column("vector_blob", sa.LargeBinary, nullable=False),
    sa.Column("update_timestamp", sa.String(32), nullable=False),
)


def init_schema(engine: sa.Engine) -> None:
    """按 Phase 2 设计文档幂等初始化数据库物理表结构。"""

    metadata_obj.create_all(engine)