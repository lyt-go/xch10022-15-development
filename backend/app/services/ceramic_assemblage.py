"""陶片组合领域服务：记录组合证据与成员，并维护成员核定状态。

未核定的组合只是候选证据，不能按多件独立器物计入正式成果；
成员全部清洗并经成员核定后，组合才能进入分期与组合入库环节。
核定、分期与入库均经 ``phasing_application`` 专用接口办理，
通用动作入口保持关闭，避免无核定人、无凭据地改动组合状态。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CeramicAssemblageService(BaseModuleService):
    MODULE = "ceramic_assemblage"
    ENTITY = "陶片组合"
    OPERATION_TERM = "核定组合"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "组合编号", "组合名称", "成员陶片", "组合依据", "核定人",
        "核定状态", "当前分期", "当前分期凭据", "备注说明",
    ]
    REQUIRED_FIELDS = ["组合编号", "组合名称", "成员陶片", "组合依据"]
    STATUS_ORDER = ["待核定", "已核定", "已分期", "已入库"]
    # 核定/分期/入库都在分期复核专用接口办理，通用动作不开放。
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS = []

    def _create_entry(self, values):
        entry, missing = super()._create_entry(values)
        if entry is not None:
            members = entry.get("成员陶片") or []
            if isinstance(members, str):
                members = [part.strip() for part in members.split(",") if part.strip()]
                entry["成员陶片"] = members
            entry.setdefault("核定状态", "未核定")
            entry.setdefault("核定人", "")
            entry.setdefault("当前分期", "")
            entry.setdefault("当前分期凭据", "")
        return entry, missing

    def run_action(self, entry_id, action):
        return None, (
            f"动作「{action}」不属于{self.ENTITY}可执行范围；"
            "成员核定、分期与组合入库请在「陶器分期复核」工作台办理"
        )
