from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import sqlalchemy as sa
from pydantic import ValidationError

from src.domain.models import AssetRecord, AssetVectorRecord, AssetStatus
from src.infrastructure.db import DatabaseManager


class DatabaseContractTest(unittest.TestCase):
    """验证 Task 3 冻结后的数据库合同。"""

    def test_database_schema_uses_assets_plus_asset_vectors_only(self) -> None:
        """Schema 必须固定为 `assets + asset_vectors` 两表分离。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            db_manager = DatabaseManager(Path(temp_dir) / "metadata.db")

            try:
                inspector = sa.inspect(db_manager.engine)

                self.assertEqual(
                    set(inspector.get_table_names()),
                    {"assets", "asset_vectors"},
                )

                asset_columns = {
                    column["name"] for column in inspector.get_columns("assets")
                }
                self.assertEqual(
                    asset_columns,
                    {"id", "file_hash", "file_path", "status", "meta_json"},
                )
                self.assertFalse({"model_name", "vector_blob", "update_timestamp"} & asset_columns)

                vector_columns = {
                    column["name"] for column in inspector.get_columns("asset_vectors")
                }
                self.assertEqual(
                    vector_columns,
                    {"asset_id", "model_name", "vector_blob", "update_timestamp"},
                )

                self.assertEqual(
                    inspector.get_pk_constraint("asset_vectors")["constrained_columns"],
                    ["asset_id", "model_name"],
                )

                foreign_keys = inspector.get_foreign_keys("asset_vectors")
                self.assertEqual(len(foreign_keys), 1)
                self.assertEqual(foreign_keys[0]["constrained_columns"], ["asset_id"])
                self.assertEqual(foreign_keys[0]["referred_table"], "assets")
                self.assertEqual(foreign_keys[0]["referred_columns"], ["id"])
                self.assertEqual(foreign_keys[0].get("options", {}).get("ondelete"), "CASCADE")
            finally:
                db_manager.dispose()

    def test_asset_record_rejects_vector_specific_fields(self) -> None:
        """`assets` 主表模型禁止混入向量表字段。"""

        with self.assertRaises(ValidationError):
            _ = AssetRecord.model_validate(
                {
                    "file_hash": "0123456789abcdef",
                    "file_path": "Library/demo.png",
                    "status": AssetStatus.NORMAL,
                    "meta_json": {},
                    "model_name": "clip:ViT-B-32/openai",
                    "update_timestamp": "2026-04-20T00:00:00+00:00",
                }
            )

    def test_asset_record_rejects_vector_specific_attributes_from_object_input(self) -> None:
        """`assets` 主表模型也必须拒绝属性对象上的向量字段混入。"""

        class RowLike:
            id: int = 1
            file_hash: str = "0123456789abcdef"
            file_path: str = "Library/demo.png"
            status: AssetStatus = AssetStatus.NORMAL
            meta_json: dict[str, object] = {}
            model_name: str = "clip:ViT-B-32/openai"
            update_timestamp: str = "2026-04-20T00:00:00+00:00"

        with self.assertRaises(ValidationError):
            _ = AssetRecord.model_validate(RowLike(), from_attributes=True)

    def test_asset_record_rejects_invalid_database_paths(self) -> None:
        """DB 路径合同必须拒绝非相对 POSIX 路径。"""

        invalid_paths = (
            "/absolute/demo.png",
            "C:/demo.png",
            "Library\\demo.png",
            "../demo.png",
            "./demo.png",
            " Library/demo.png ",
            "",
        )

        for invalid_path in invalid_paths:
            with self.subTest(file_path=invalid_path):
                with self.assertRaises(ValidationError):
                    _ = AssetRecord.model_validate(
                        {
                            "file_hash": "0123456789abcdef",
                            "file_path": invalid_path,
                            "status": AssetStatus.NORMAL,
                            "meta_json": {},
                        }
                    )

    def test_asset_vector_record_tracks_model_identity_and_timestamp(self) -> None:
        """向量合同必须显式表达模型身份与更新时间。"""

        record = AssetVectorRecord(
            asset_id=1,
            model_name="clip:ViT-B-32/openai",
            vector_blob=b"\x00\x01",
            update_timestamp="2026-04-20T00:00:00+00:00",
        )

        self.assertEqual(record.asset_id, 1)
        self.assertEqual(record.model_name, "clip:ViT-B-32/openai")
        self.assertEqual(record.vector_blob, b"\x00\x01")
        self.assertEqual(record.update_timestamp, "2026-04-20T00:00:00+00:00")


if __name__ == "__main__":
    _ = unittest.main()
