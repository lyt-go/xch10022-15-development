"""分期申请领域服务：组合陶片的批量分期复核与入库把关。

一次分期申请（批次）保留三类材料：
1. 陶片本体（``ceramic_sherd``）：清洗状态、器型证据与当前分期；
2. 组合证据（``ceramic_assemblage``）：成员陶片与成员核定结果；
3. 逐项签收结果（本模块）：每片陶片一条签收结论及其阻断/补证原因。

硬规则：
- 同一有效陶片只能有一条当前分期，不同鉴定人对重叠陶片的签收判冲突，不覆盖；
- 成员未核定的组合只能整体补证，不能按两件独立器物计入正式成果；
- 重送同一批沿用既有分期凭据与当时成员，不新签第二套结论；
- 入库只认已核定分期与已核定组合，清洗/核定未完成的给出可操作补证项。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

SHERD_MODULE = "ceramic_sherd"
ASSEMBLAGE_MODULE = "ceramic_assemblage"
ARTIFACT_MODULE = "artifact_register"
PHASING_MODULE = "phasing_application"

# 逐项签收结论
SIGNED = "已签收"          # 形成当前分期凭据
PENDING_EVIDENCE = "待补证"  # 清洗或组合核定未完成，给出补证项
CONFLICT = "冲突阻断"       # 与其他鉴定人的既有当前分期冲突
BLOCKED = "不予签收"        # 数据本身不成立（陶片不存在、缺分期等）

# 批次整体状态
BATCH_DONE = "全部签收"
BATCH_PARTIAL = "部分签收待补证"
BATCH_CONFLICT = "签收冲突"


class PhasingApplicationService(BaseModuleService):
    MODULE = PHASING_MODULE
    ENTITY = "分期申请"
    OPERATION_TERM = "提交分期"
    LIST_FIELDS = ["批次编号", "鉴定人", "申请陶片", "批次状态", "签收统计", "申请说明"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = [BATCH_PARTIAL, BATCH_DONE, BATCH_CONFLICT]
    ACTION_RULES: dict[str, str] = {}

    # ------------------------------------------------------------------ 查询
    @staticmethod
    def _sherd_rows() -> list[dict[str, Any]]:
        return store.rows(SHERD_MODULE)

    @staticmethod
    def _assemblage_rows() -> list[dict[str, Any]]:
        return store.rows(ASSEMBLAGE_MODULE)

    def _find_sherd(self, code: str) -> dict[str, Any] | None:
        return next((row for row in self._sherd_rows() if row.get("陶片编号") == code), None)

    def _find_assemblage(self, code: str) -> dict[str, Any] | None:
        return next((row for row in self._assemblage_rows() if row.get("组合编号") == code), None)

    def _assemblage_of(self, sherd_code: str) -> dict[str, Any] | None:
        return next(
            (row for row in self._assemblage_rows() if sherd_code in (row.get("成员陶片") or [])),
            None,
        )

    @staticmethod
    def _next_id(rows: list[dict[str, Any]]) -> int:
        return max((int(row.get("id", 0)) for row in rows), default=0) + 1

    @staticmethod
    def _now() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # -------------------------------------------------------------- 批量申请
    def apply_phasing(
        self,
        appraiser: str,
        items: list[dict[str, str]],
        note: str = "",
    ) -> tuple[dict[str, Any] | None, list[str]]:
        appraiser = (appraiser or "").strip()
        if not appraiser:
            return None, ["鉴定人不能为空"]
        if not items:
            return None, ["申请陶片不能为空"]
        codes = [str(item.get("陶片编号", "")).strip() for item in items]
        if any(not code for code in codes):
            return None, ["存在缺少陶片编号的申请项"]
        if len(set(codes)) != len(codes):
            return None, ["同一批次内陶片编号重复，须逐片唯一签收"]

        touched = [PHASING_MODULE, SHERD_MODULE, ASSEMBLAGE_MODULE, ARTIFACT_MODULE]
        with store.edit_many(touched):
            batches = store.rows(PHASING_MODULE)
            batch_id = self._next_id(batches)
            batch_no = f"PA-{batch_id:04d}"
            results: list[dict[str, Any]] = []

            for item, code in zip(items, codes):
                period = str(item.get("申请分期", "")).strip()
                evidence = str(item.get("依据", "")).strip()
                results.append(
                    self._sign_one(batch_no, appraiser, code, period, evidence)
                )

            counts = {
                SIGNED: sum(r["签收状态"] == SIGNED for r in results),
                PENDING_EVIDENCE: sum(r["签收状态"] == PENDING_EVIDENCE for r in results),
                CONFLICT: sum(r["签收状态"] == CONFLICT for r in results),
                BLOCKED: sum(r["签收状态"] == BLOCKED for r in results),
            }
            if counts[CONFLICT]:
                batch_status = BATCH_CONFLICT
            elif counts[PENDING_EVIDENCE] or counts[BLOCKED]:
                batch_status = BATCH_PARTIAL
            else:
                batch_status = BATCH_DONE

            batch = {
                "id": batch_id,
                "status": batch_status,
                "pending": batch_status != BATCH_DONE,
                "abnormal": bool(counts[CONFLICT]),
                "批次编号": batch_no,
                "鉴定人": appraiser,
                "申请陶片": codes,
                "批次状态": batch_status,
                "申请分期": {r["陶片编号"]: r.get("申请分期", "") for r in results},
                "签收统计": f"签收{counts[SIGNED]} / 待补证{counts[PENDING_EVIDENCE]} / "
                          f"冲突{counts[CONFLICT]} / 阻断{counts[BLOCKED]}",
                "签收结果": results,
                "申请说明": note,
                "提交时间": self._now(),
            }
            batches.append(batch)
            self._sync_assemblage_phasing()
            return batch, []

    def _sign_one(
        self, batch_no: str, appraiser: str, code: str, period: str, evidence: str
    ) -> dict[str, Any]:
        base: dict[str, Any] = {
            "陶片编号": code,
            "申请分期": period,
            "依据": evidence,
            "批次编号": batch_no,
            "鉴定人": appraiser,
            "签收时间": self._now(),
        }
        sherd = self._find_sherd(code)
        if sherd is None:
            return {**base, "签收状态": BLOCKED, "凭据编号": "",
                    "阻断原因": f"陶片{code}不存在，无法签收"}

        credential = sherd.get("当前分期凭据") or {}
        if credential:
            # 规则三：同一鉴定人重送沿用凭据，不新签；不同鉴定人重叠签收判冲突。
            if credential.get("鉴定人") == appraiser:
                return {**base, "签收状态": SIGNED, "凭据编号": credential.get("凭据编号", ""),
                        "阻断原因": "", "是否沿用": True,
                        "提示": f"沿用既有分期凭据{credential.get('凭据编号')}，未重复签发"}
            return {**base, "签收状态": CONFLICT, "凭据编号": "",
                    "阻断原因": f"陶片{code}已存在{credential.get('鉴定人')}的当前分期"
                              f"（凭据{credential.get('凭据编号')}），同一陶片只能有一条当前分期，"
                              "须先由原鉴定人撤回或组织复核，不得覆盖签收"}

        if sherd.get("清洗状态") != "已清洗":
            return {**base, "签收状态": PENDING_EVIDENCE, "凭据编号": "",
                    "补证项": f"陶片{code}仍为「{sherd.get('清洗状态', '未清洗')}」，"
                            "请先完成清洗登记并补拍清洗后器型照片，再重新提交分期",
                    "阻断原因": "清洗未完成，器型证据不能最终确认"}

        assemblage = self._assemblage_of(code)
        if assemblage is not None and assemblage.get("核定状态") != "已核定":
            return {**base, "签收状态": PENDING_EVIDENCE, "凭据编号": "",
                    "组合编号": assemblage.get("组合编号"),
                    "补证项": f"陶片{code}隶属未核定组合{assemblage.get('组合编号')}，"
                            "请待全部成员清洗后执行组合成员核定，再随组合整体提交分期，"
                            "不得按独立器物单独计入",
                    "阻断原因": "组合成员未核定"}

        if not period:
            return {**base, "签收状态": BLOCKED, "凭据编号": "",
                    "阻断原因": f"陶片{code}已具备签收条件，但申请分期为空，须补填分期结论"}

        cred_no = f"CRED-{code}-{self._next_id(store.rows(PHASING_MODULE)):04d}"
        members = sorted(assemblage.get("成员陶片", [])) if assemblage else []
        snapshot = {
            "凭据编号": cred_no,
            "陶片编号": code,
            "分期": period,
            "鉴定人": appraiser,
            "批次编号": batch_no,
            "组合编号": assemblage.get("组合编号", "") if assemblage else "",
            "组合成员": members,
            "器型类型": sherd.get("器型类型", ""),
            "证据独立性": sherd.get("证据独立性", ""),
            "依据": evidence,
            "签收时间": base["签收时间"],
        }
        sherd["当前分期"] = period
        sherd["当前分期凭据"] = snapshot
        sherd["status"] = "已分期"
        sherd["pending"] = False
        sherd.setdefault("签收记录", []).append(snapshot)
        return {**base, "签收状态": SIGNED, "凭据编号": cred_no,
                "组合编号": snapshot["组合编号"], "阻断原因": "", "是否沿用": False}

    def _sync_assemblage_phasing(self) -> None:
        """成员全部签收且分期一致时，把组合推进到已分期，供组合入库使用。"""
        for assemblage in self._assemblage_rows():
            members = assemblage.get("成员陶片") or []
            if not members or assemblage.get("核定状态") != "已核定":
                continue
            periods, creds = [], []
            for code in members:
                sherd = self._find_sherd(code)
                if sherd is None or not sherd.get("当前分期凭据"):
                    periods, creds = [], []
                    break
                periods.append(sherd["当前分期"])
                creds.append(sherd["当前分期凭据"]["凭据编号"])
            if periods and len(set(periods)) == 1:
                assemblage["当前分期"] = periods[0]
                assemblage["当前分期凭据"] = {
                    "分期": periods[0],
                    "成员凭据": creds,
                    "成员陶片": members,
                }
                assemblage["status"] = "已分期"
                assemblage["pending"] = False

    # -------------------------------------------------------------- 清洗/核定
    def clean_sherd(self, sherd_id: int) -> tuple[dict[str, Any] | None, str]:
        with store.edit_many([SHERD_MODULE]):
            sherd = store.find(SHERD_MODULE, sherd_id)
            if sherd is None:
                return None, f"陶片 {sherd_id} 不存在"
            if sherd.get("清洗状态") == "已清洗":
                return sherd, f"陶片{sherd.get('陶片编号')}已是清洗完成状态，未重复登记"
            sherd["清洗状态"] = "已清洗"
            sherd["status"] = "待鉴定"
            sherd["pending"] = True
            return sherd, f"陶片{sherd.get('陶片编号')}清洗登记完成，可重新提交分期"

    def confirm_assemblage(
        self, assemblage_id: int, reviewer: str
    ) -> tuple[dict[str, Any] | None, str]:
        reviewer = (reviewer or "").strip() or "组合核定人"
        with store.edit_many([ASSEMBLAGE_MODULE, SHERD_MODULE]):
            assemblage = store.find(ASSEMBLAGE_MODULE, assemblage_id)
            if assemblage is None:
                return None, f"陶片组合 {assemblage_id} 不存在"
            if assemblage.get("核定状态") == "已核定":
                return assemblage, f"组合{assemblage.get('组合编号')}已核定，未重复核定"
            dirty = [
                code for code in (assemblage.get("成员陶片") or [])
                if (sherd := self._find_sherd(code)) is None
                or sherd.get("清洗状态") != "已清洗"
            ]
            if dirty:
                return None, (
                    f"组合{assemblage.get('组合编号')}成员{('、'.join(dirty))}尚未完成清洗，"
                    "请先完成清洗登记并补齐器型证据后再核定成员"
                )
            assemblage["核定状态"] = "已核定"
            assemblage["核定人"] = reviewer
            assemblage["status"] = "已核定"
            assemblage["pending"] = False
            return assemblage, f"组合{assemblage.get('组合编号')}成员核定完成，可整体提交分期"

    # ------------------------------------------------------------------ 入库
    def _artifact_rows(self) -> list[dict[str, Any]]:
        return store.rows(ARTIFACT_MODULE)

    def warehouse_sherd(self, sherd_id: int) -> tuple[dict[str, Any] | None, str]:
        with store.edit_many([SHERD_MODULE, ASSEMBLAGE_MODULE, ARTIFACT_MODULE]):
            sherd = store.find(SHERD_MODULE, sherd_id)
            if sherd is None:
                return None, f"陶片 {sherd_id} 不存在"
            code = sherd.get("陶片编号")
            credential = sherd.get("当前分期凭据") or {}
            if not credential:
                return None, (
                    f"陶片{code}缺少已核定分期凭据，不能入库；"
                    "请先完成清洗/组合核定并取得分期签收，再办理入库"
                )
            assemblage = self._assemblage_of(code)
            if assemblage is not None and assemblage.get("核定状态") == "已核定":
                return None, (
                    f"陶片{code}是已核定组合{assemblage.get('组合编号')}的成员，"
                    "应随组合按一件器物入库，单独入库会把同一器物重复计数"
                )
            # 规则三：凭据已入库则幂等返回，不重复建档。
            for artifact in self._artifact_rows():
                if artifact.get("分期凭据编号") == credential.get("凭据编号"):
                    return artifact, (
                        f"陶片{code}已凭{credential.get('凭据编号')}入库（遗物{artifact.get('遗物编号')}），"
                        "沿用原分期凭据，未重复建档"
                    )
            artifact = self._build_artifact(
                sherd, credential,
                name=f"{sherd.get('器型类型', '陶器')}-{code}",
                extra={"来源陶片": code},
            )
            self._artifact_rows().append(artifact)
            sherd["status"] = "已入库"
            sherd["pending"] = False
            return artifact, f"陶片{code}按独立器物入库，标注分期「{credential.get('分期')}」"

    def warehouse_assemblage(self, assemblage_id: int) -> tuple[dict[str, Any] | None, str]:
        with store.edit_many([ASSEMBLAGE_MODULE, SHERD_MODULE, ARTIFACT_MODULE]):
            assemblage = store.find(ASSEMBLAGE_MODULE, assemblage_id)
            if assemblage is None:
                return None, f"陶片组合 {assemblage_id} 不存在"
            code = assemblage.get("组合编号")
            if assemblage.get("核定状态") != "已核定":
                return None, (
                    f"组合{code}尚未完成成员核定，不能入库；请先完成成员清洗与组合核定，"
                    "未核定组合不得按多件独立器物计入成果"
                )
            for artifact in self._artifact_rows():
                if artifact.get("来源组合") == code:
                    return artifact, (
                        f"组合{code}已入库（遗物{artifact.get('遗物编号')}），"
                        "按一件器物计，未重复建档、未多算成员"
                    )
            members = assemblage.get("成员陶片") or []
            missing_cred = [
                m for m in members
                if (sherd := self._find_sherd(m)) is None or not sherd.get("当前分期凭据")
            ]
            if missing_cred:
                return None, (
                    f"组合{code}成员{('、'.join(missing_cred))}尚无已签收分期，"
                    "请重新提交分期申请完成逐片签收后再办理组合入库"
                )
            periods = {self._find_sherd(m)["当前分期"] for m in members}
            if len(periods) != 1:
                return None, f"组合{code}成员分期不一致（{('、'.join(sorted(periods)))}），须复核统一后再入库"

            lead = self._find_sherd(members[0])
            credential = lead["当前分期凭据"]
            artifact = self._build_artifact(
                lead, credential,
                name=assemblage.get("组合名称", f"组合器物-{code}"),
                extra={
                    "来源组合": code,
                    "成员陶片": members,
                    "成员分期凭据": [self._find_sherd(m)["当前分期凭据"]["凭据编号"] for m in members],
                    "器物计数": 1,
                },
            )
            self._artifact_rows().append(artifact)
            for member_code in members:
                member = self._find_sherd(member_code)
                member["status"] = "已入库"
                member["pending"] = False
            assemblage["status"] = "已入库"
            assemblage["pending"] = False
            assemblage["当前分期凭据"] = assemblage.get("当前分期凭据") or credential
            return artifact, (
                f"组合{code}按一件器物入库（成员{('、'.join(members))}合并计数，未按两件重复计入），"
                f"标注分期「{credential.get('分期')}」"
            )

    def _build_artifact(
        self, sherd: dict[str, Any], credential: dict[str, Any],
        name: str, extra: dict[str, Any],
    ) -> dict[str, Any]:
        artifact_id = self._next_id(self._artifact_rows())
        artifact = {
            "id": artifact_id,
            "status": "已入库",
            "pending": False,
            "abnormal": False,
            "遗物编号": f"ARTI-CERA-{artifact_id:04d}",
            "出土地点": sherd.get("所属探方", ""),
            "出土层位": sherd.get("出土层位", ""),
            "遗物类型": "陶器",
            "器物名称": name,
            "完整程度": "组合复原器" if extra.get("来源组合") else "残片（独立证据成器）",
            "登记人": credential.get("鉴定人", ""),
            "备注说明": f"依分期凭据{credential.get('凭据编号')}入库归档",
            # 归档时冻结分期凭据快照与当时成员，后续改动不影响已入库标注。
            "分期": credential.get("分期", ""),
            "分期凭据编号": credential.get("凭据编号", ""),
            "分期凭据": credential,
            "入库时间": self._now(),
        }
        artifact.update(extra)
        return artifact

    # 通用登记入口不开放：分期批次只能走专用申请接口，保证逐项签收材料完整。
    def create_entry(self, values):  # noqa: D401
        return None, ["分期申请须通过 /api/phasing_application/apply 专用接口提交"]
