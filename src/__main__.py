'''
Description: 
Author: pop
E-mail: pop929@qq.com
Date: 2026-03-15 12:02:37
Version: 1.0.1
LastEditTime: 2026-03-15 12:05:44
'''
from __future__ import annotations

from .core.logging import initialize_logging
from .ui.cli import main as cli_main


def main() -> None:
    """初始化诊断设施并委托给 CLI 入口。"""

    initialize_logging()
    cli_main()


if __name__ == "__main__":
    main()
