from __future__ import annotations

from enum import StrEnum

from ..core.context import WorkspaceContext
from ..core.exceptions import MaintenanceActionPendingError
from ..infrastructure.library_repair import LibraryRepairer, RepairResult


class MaintenanceAction(StrEnum):
    """支持的维护动作。"""

    REPAIR = "repair"
    REINDEX = "reindex"
    HARDLINK = "hardlink"


def run_maintenance_action(action: MaintenanceAction, context: WorkspaceContext) -> RepairResult:
    """执行维护动作分发，并在 `repair` 时返回统计结果。"""

    if action is MaintenanceAction.REPAIR:
        return LibraryRepairer(context).run()

    detail_map = {
        MaintenanceAction.REINDEX: "后续维护任务将补齐 reindex 维护逻辑。",
        MaintenanceAction.HARDLINK: "后续维护任务将补齐 hardlink 维护逻辑。",
    }
    raise MaintenanceActionPendingError(action.value, detail=detail_map[action])
