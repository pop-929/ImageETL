from __future__ import annotations

from enum import StrEnum

from ..core.context import WorkspaceContext
from ..core.exceptions import MaintenanceActionPendingError


class MaintenanceAction(StrEnum):
    """支持的维护动作。"""

    REPAIR = "repair"
    REINDEX = "reindex"
    HARDLINK = "hardlink"


def run_maintenance_action(action: MaintenanceAction, context: WorkspaceContext) -> None:
    """执行维护动作的占位分发。"""

    _ = context
    detail_map = {
        MaintenanceAction.REPAIR: "Task 11 将补齐 repair 维护逻辑。",
        MaintenanceAction.REINDEX: "后续维护任务将补齐 reindex 维护逻辑。",
        MaintenanceAction.HARDLINK: "后续维护任务将补齐 hardlink 维护逻辑。",
    }
    raise MaintenanceActionPendingError(action.value, detail=detail_map[action])
