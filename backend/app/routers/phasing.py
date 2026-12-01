"""陶器分期复核专用接口：批量申请、清洗补证、组合核定与入库把关。

这些动作跨多个模块且含逐项签收，不适合通用动作接口，
因此在资源路由之外单独成组，并先于通用路由注册。
"""
from __future__ import annotations

from fastapi import APIRouter

from app.schemas import (
    ActionResult,
    AssemblageConfirmPayload,
    PhasingApplyPayload,
)
from app.services import service_for
from app.services.phasing_application import PhasingApplicationService

router = APIRouter(prefix="/api/phasing_application", tags=["陶器分期复核"])


def phasing_service() -> PhasingApplicationService:
    service = service_for("phasing_application")
    assert isinstance(service, PhasingApplicationService)
    return service


@router.post("/apply", response_model=ActionResult)
def apply_phasing(payload: PhasingApplyPayload) -> ActionResult:
    service = phasing_service()
    items = [item.model_dump() for item in payload.陶片]
    batch, errors = service.apply_phasing(
        payload.鉴定人, items, payload.申请说明 or ""
    )
    if errors:
        return ActionResult(ok=False, message="；".join(errors))
    return ActionResult(
        ok=True, message=f"分期申请{batch['批次编号']}已提交：{batch['签收统计']}", entry=batch
    )


@router.post("/sherds/{sherd_id}/clean", response_model=ActionResult)
def clean_sherd(sherd_id: int) -> ActionResult:
    entry, message = phasing_service().clean_sherd(sherd_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/assemblages/{assemblage_id}/confirm", response_model=ActionResult)
def confirm_assemblage(assemblage_id: int, payload: AssemblageConfirmPayload) -> ActionResult:
    entry, message = phasing_service().confirm_assemblage(assemblage_id, payload.核定人)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/sherds/{sherd_id}/warehouse", response_model=ActionResult)
def warehouse_sherd(sherd_id: int) -> ActionResult:
    entry, message = phasing_service().warehouse_sherd(sherd_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/assemblages/{assemblage_id}/warehouse", response_model=ActionResult)
def warehouse_assemblage(assemblage_id: int) -> ActionResult:
    entry, message = phasing_service().warehouse_assemblage(assemblage_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)
