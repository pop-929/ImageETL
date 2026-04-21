from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.core.exceptions import WorkspaceLockedError
from src.infrastructure.system import LockManager


class LockManagerTest(unittest.TestCase):
    """验证 Task 4 需要冻结的锁冲突边界。"""

    def test_acquire_rejects_existing_lock_with_metadata(self) -> None:
        """锁文件已存在时应抛出带诊断元数据的冲突异常。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            lock_path = Path(temp_dir) / ".image_etl" / ".lock"
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            _ = lock_path.write_text(
                json.dumps(
                    {
                        "pid": 4321,
                        "hostname": "qa-host",
                        "timestamp": "2026-04-20T00:00:00+00:00",
                    }
                ),
                encoding="utf-8",
            )

            manager = LockManager(lock_path)

            with self.assertRaises(WorkspaceLockedError) as context:
                manager.acquire()

            error = context.exception
            self.assertEqual(error.pid, "4321")
            self.assertEqual(error.hostname, "qa-host")
            self.assertEqual(error.timestamp, "2026-04-20T00:00:00+00:00")

    def test_build_lock_error_tolerates_corrupted_metadata(self) -> None:
        """损坏锁文件也应回退为可读的冲突异常。"""

        with tempfile.TemporaryDirectory() as temp_dir:
            lock_path = Path(temp_dir) / ".image_etl" / ".lock"
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            _ = lock_path.write_text("{broken json", encoding="utf-8")

            error = LockManager.build_lock_error(lock_path)

            self.assertEqual(error.pid, "Unknown/Corrupted")
            self.assertEqual(error.hostname, "Unknown/Corrupted")
            self.assertEqual(error.timestamp, "Unknown/Corrupted")


if __name__ == "__main__":
    _ = unittest.main()
