from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class CliHelpSmokeTest(unittest.TestCase):
    """验证两个 CLI 入口都能正常输出帮助信息。"""

    def test_root_entry_help_starts_successfully(self) -> None:
        """`python3 main.py --help` 应该成功返回帮助输出。"""

        result = self._run_cli("main.py", "--help")

        self.assertEqual(result.returncode, 0, msg=self._format_failure(result))
        self.assertIn("Usage", result.stdout)
        self.assertIn("init", result.stdout)
        self.assertIn("run", result.stdout)
        self.assertIn("info", result.stdout)
        self.assertIn("maintain", result.stdout)

    def test_package_entry_help_starts_successfully(self) -> None:
        """`python3 -m src --help` 应该成功返回帮助输出。"""

        result = self._run_cli("-m", "src", "--help")

        self.assertEqual(result.returncode, 0, msg=self._format_failure(result))
        self.assertIn("Usage", result.stdout)
        self.assertIn("init", result.stdout)
        self.assertIn("run", result.stdout)
        self.assertIn("info", result.stdout)
        self.assertIn("maintain", result.stdout)

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        """运行 CLI 子进程并捕获输出。"""

        return subprocess.run(
            [sys.executable, *args],
            cwd=PROJECT_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )

    def _format_failure(self, result: subprocess.CompletedProcess[str]) -> str:
        """在断言失败时输出完整上下文，便于定位问题。"""

        return (
            f"returncode={result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


if __name__ == "__main__":
    unittest.main()
