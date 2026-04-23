'''
Description: 
Author: pop
E-mail: pop929@qq.com
Date: 2026-03-15 12:02:37
Version: 1.0.1
LastEditTime: 2026-03-15 12:05:44
'''
from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable, Sequence


_HELP_FLAGS = {"-h", "--help"}
_RUNTIME_DEPENDENCIES: tuple[tuple[str, str], ...] = (
    ("rich", "rich"),
    ("typer", "typer"),
    ("yaml", "PyYAML"),
    ("pydantic", "pydantic"),
    ("sqlalchemy", "SQLAlchemy"),
)


def main() -> None:
    """初始化诊断设施并委托给 CLI 入口。"""

    missing_dependencies = _find_missing_runtime_dependencies()
    if missing_dependencies and _is_help_request(sys.argv[1:]):
        _print_minimal_help(missing_dependencies)
        return

    initialize_logging, cli_main = _load_cli_entrypoints(missing_dependencies)
    initialize_logging()
    cli_main()


def _find_missing_runtime_dependencies() -> list[str]:
    """返回当前解释器中缺失的运行依赖包名。"""

    missing: list[str] = []

    for module_name, package_name in _RUNTIME_DEPENDENCIES:
        if importlib.util.find_spec(module_name) is None:
            missing.append(package_name)

    return missing


def _is_help_request(argv: Sequence[str]) -> bool:
    """判断当前调用是否只是在请求 CLI 帮助。"""

    return any(argument in _HELP_FLAGS for argument in argv)


def _load_cli_entrypoints(
    missing_dependencies: Sequence[str],
) -> tuple[Callable[[], None], Callable[[], None]]:
    """延迟加载完整 CLI 入口，并在依赖缺失时给出明确错误。"""

    try:
        from .core.logging import initialize_logging
        from .ui.cli import main as cli_main
    except ModuleNotFoundError as exc:
        if missing_dependencies:
            dependency_text = ", ".join(missing_dependencies)
            raise SystemExit(
                "缺少项目运行依赖，无法启动完整 CLI。"
                f"请先安装: {dependency_text}。"
            ) from exc
        raise

    return initialize_logging, cli_main


def _print_minimal_help(missing_dependencies: Sequence[str]) -> None:
    """在运行依赖缺失时输出最小帮助信息。"""

    dependency_text = ", ".join(missing_dependencies)
    help_text = "\n".join(
        (
            "ImageETL CLI (minimal bootstrap help)",
            "",
            "Usage: python3 main.py [OPTIONS] COMMAND [ARGS]...",
            "       python3 -m src [OPTIONS] COMMAND [ARGS]...",
            "",
            "Commands:",
            "  init  初始化工作区骨架。",
            "  run   启动 bootstrap 就绪态运行入口。",
            "  info  输出工作区与运行时诊断信息。",
            "  maintain  维护工作区索引与派生数据。",
            "",
            f"Missing runtime dependencies: {dependency_text}",
            "Install project dependencies declared in pyproject.toml to get full Typer/Rich help output.",
        )
    )
    print(help_text)


if __name__ == "__main__":
    main()
