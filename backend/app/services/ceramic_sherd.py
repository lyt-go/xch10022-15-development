"""陶片本体领域服务：保留每一片陶片的本体信息、清洗状态与当前分期凭据。

分期签收由 ``phasing_application`` 服务在同一事务内写回本模块，
本服务只负责本体登记、查询和清洗状态流转；分期与入库必须保留逐项
签收凭据，因此不收口在通用动作里，统一引导到分期复核专用接口。
"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.store import store


class CeramicSherdService(BaseModuleService):
    MODULE = "ceramic_sherd"
    ENTITY = "陶片本体"
    OPERATION_TERM = "清洗登记"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "陶片编号", "所属探方", "出土层位", "部位", "器型类型", "纹饰描述",
        "胎质描述", "清洗状态", "证据独立性", "当前分期", "当前分期凭据", "备注说明",
    ]
    REQUIRED_FIELDS = ["陶片编号", "所属探方", "出土层位", "部位"]
    STATUS_ORDER = ["待清洗", "待鉴定", "已分期", "已入库"]
    # 通用动作只开放清洗；确认分期/入库归档走分期复核专用接口以保留签收凭据。
    ACTION_RULES = {"清洗登记": "待鉴定"}
    NEGATIVE_ACTIONS = []

    def _create_entry(self, values):
        entry, missing = super()._create_entry(values)
        if entry is not None:
            entry.setdefault("清洗状态", "待清洗")
            entry.setdefault("当前分期", "")
            entry.setdefault("当前分期凭据", "")
            entry.setdefault("签收记录", [])
        return entry, missing

    def run_action(self, entry_id, action):
        if action not in self.ACTION_RULES:
            return None, (
                f"动作「{action}」不属于{self.ENTITY}可执行范围；"
                "分期签收与入库归档请在「陶器分期复核」工作台办理，以保留逐项签收凭据"
            )
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if entry.get("清洗状态") == "已清洗":
                return entry, f"陶片{entry.get('陶片编号')}已是清洗完成状态，未重复登记"
            entry["清洗状态"] = "已清洗"
            entry["status"] = self.ACTION_RULES[action]
            entry["pending"] = True
            entry["abnormal"] = False
            return entry, f"陶片{entry.get('陶片编号')}清洗登记完成，可重新提交分期"
