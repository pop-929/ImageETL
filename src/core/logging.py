from __future__ import annotations
import logging
from rich.logging import RichHandler
from rich.traceback import install as install_rich_traceback


_LOGGING_READY = False
_TRACEBACK_READY = False


def install_traceback() -> None:
    """安装 Rich traceback，使未捕获异常具备可读渲染。"""

    global _TRACEBACK_READY

    if _TRACEBACK_READY:
        return

    install_rich_traceback(show_locals=False)
    _TRACEBACK_READY = True


def initialize_logging(level: int = logging.INFO) -> None:
    """初始化最小日志配置。

    Args:
        level: 根日志级别。
    """

    global _LOGGING_READY

    install_traceback()

    if _LOGGING_READY:
        return

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    if _has_rich_handler(root_logger):
        _LOGGING_READY = True
        return

    # 清理默认 handler，避免 Step 3 的 basicConfig 或测试环境造成重复输出。
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    rich_handler = RichHandler(
        show_time=False,
        show_path=False,
        markup=False,
    )
    rich_handler.setLevel(level)
    rich_handler.setFormatter(logging.Formatter("%(message)s"))
    root_logger.addHandler(rich_handler)
    _LOGGING_READY = True


def _has_rich_handler(logger: logging.Logger) -> bool:
    """检查当前 logger 是否已经挂载 RichHandler。"""

    return any(isinstance(handler, RichHandler) for handler in logger.handlers)