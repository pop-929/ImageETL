'''
Description: 
Author: pop
E-mail: pop929@qq.com
Date: 2026-03-15 12:19:23
Version: 1.0.1
LastEditTime: 2026-03-15 12:22:09
'''
from __future__ import annotations


def main() -> None:
    """根目录薄入口，仅转发到包入口。"""

    from src.__main__ import main as run_main

    run_main()


if __name__ == "__main__":
    main()
