from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.exceptions import ShadowConflictError
from src.infrastructure.fs_shadow import ShadowController


class ShadowControllerTest(unittest.TestCase):
    """验证 Task 4 需要冻结的 shadow 冲突边界。"""

    def test_stage_rejects_fingerprint_conflict(self) -> None:
        """源库与影子库指纹不一致时必须 Fail-Fast。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            source_db = temp_root / "workspace" / ".image_etl" / "metadata.db"
            source_db.parent.mkdir(parents=True, exist_ok=True)
            _ = source_db.write_bytes(b"source-db")

            with patch("tempfile.gettempdir", return_value=str(temp_root / "shadow-temp")):
                controller = ShadowController("demo1234")
                _ = controller.temp_path.write_bytes(b"shadow-db")

                with self.assertRaises(ShadowConflictError):
                    _ = controller.stage(source_db)


if __name__ == "__main__":
    _ = unittest.main()
