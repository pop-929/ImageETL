from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


SUPPORTED_INBOX_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".heic"}
)


@dataclass(frozen=True)
class PendingInboxFile:
    """描述 `Inbox` 中待进入后续处理阶段的候选文件。"""

    absolute_path: Path
    workspace_relative_path: str


def scan_inbox(workspace_root: Path) -> list[PendingInboxFile]:
    """递归扫描 `Inbox` 并返回白名单命中的候选文件。

    Args:
        workspace_root: 工作区根目录。

    Returns:
        list[PendingInboxFile]: 以工作区相对路径排序后的候选文件列表。
    """

    inbox_root = workspace_root / "Inbox"
    pending_files: list[PendingInboxFile] = []

    for current_root, _dirnames, filenames in os.walk(inbox_root):
        current_dir = Path(current_root)

        for filename in filenames:
            absolute_path = current_dir / filename
            suffix = absolute_path.suffix.lower()
            if suffix not in SUPPORTED_INBOX_EXTENSIONS:
                continue

            workspace_relative_path = absolute_path.relative_to(workspace_root).as_posix()
            pending_files.append(
                PendingInboxFile(
                    absolute_path=absolute_path,
                    workspace_relative_path=workspace_relative_path,
                )
            )

    return sorted(pending_files, key=lambda item: item.workspace_relative_path)
