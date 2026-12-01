"""分期复核端到端场景脚本：直接驱动领域服务，验证四条硬规则。

用独立的临时数据库，不污染 runtime 下的开发库。
运行：WORKBENCH_DB=/tmp/wb_e2e.sqlite3 .venv/bin/python tests/e2e_phasing.py
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import service_for  # noqa: E402
from app.store import store  # noqa: E402

phasing = service_for("phasing_application")
sherd_svc = service_for("ceramic_sherd")
asm_svc = service_for("ceramic_assemblage")
artifact_svc = service_for("artifact_register")


def line(title: str) -> None:
    print(f"\n{'=' * 72}\n{title}\n{'=' * 72}")


def print_batch(batch: dict) -> None:
    print(f"批次 {batch['批次编号']} | {batch['批次状态']} | {batch['签收统计']}")
    for r in batch["签收结果"]:
        detail = r.get("凭据编号") or r.get("补证项") or r.get("阻断原因")
        print(f"  - {r['陶片编号']}: {r['签收状态']} | {detail}")


def sherd(code: str) -> dict:
    return next(r for r in sherd_svc.list_entries(size=100)[0] if r["陶片编号"] == code)


# ---------------------------------------------------------------- 0. 初始状态
line("0. 初始数据：P2 清洗中，ASM-01 未核定")
for r in sherd_svc.list_entries(size=100)[0]:
    print(f"  陶片 {r['陶片编号']} 清洗={r['清洗状态']} 状态={r['status']} 当前分期={r['当前分期'] or '无'}")
for r in asm_svc.list_entries(size=100)[0]:
    print(f"  组合 {r['组合编号']} 核定={r['核定状态']} 成员={r['成员陶片']}")

# -------------------------------- 1. P2 未清洗时，甲申请 P1/P2/P3 分期
line("1. 鉴定人甲在 P2 未清洗时申请 P1/P2/P3 分期")
batch1, errors = phasing.apply_phasing(
    "鉴定人甲",
    [
        {"陶片编号": "P1", "申请分期": "龙山晚期", "依据": "口沿绳纹"},
        {"陶片编号": "P2", "申请分期": "龙山晚期", "依据": "口沿绳纹"},
        {"陶片编号": "P3", "申请分期": "龙山早期", "依据": "篮纹鼓腹盆"},
    ],
    "首轮批量复核",
)
assert not errors, errors
print_batch(batch1)
p1, p2, p3 = sherd("P1"), sherd("P2"), sherd("P3")
assert not p1["当前分期凭据"], "P1 隶属未核定组合，不得签收"
assert not p2["当前分期凭据"], "P2 未清洗，不得签收"
assert p3["当前分期凭据"] and p3["当前分期"] == "龙山早期", "P3 证据独立，应签收"
p3_cred = p3["当前分期凭据"]["凭据编号"]
print(f"  断言通过：仅 P3 取得凭据 {p3_cred}，P1/P2 待补证")

# -------------------------------- 2. 两人重叠签收冲突：乙对 P3 再签
line("2. 鉴定人乙对重叠陶片 P3 提交不同分期 → 冲突阻断，不覆盖")
batch2, errors = phasing.apply_phasing(
    "鉴定人乙",
    [{"陶片编号": "P3", "申请分期": "仰韶晚期", "依据": "不同看法"}],
    "与甲重叠的复核",
)
assert not errors, errors
print_batch(batch2)
p3 = sherd("P3")
assert p3["当前分期"] == "龙山早期", "冲突时不得覆盖甲的当前分期"
assert p3["当前分期凭据"]["鉴定人"] == "鉴定人甲"
assert len(p3["签收记录"]) == 1, "冲突签收不得生成第二套凭据"
print("  断言通过：P3 仍只有甲的一条当前分期，乙的签收被冲突阻断")

# -------------------------------- 3. 甲重送同一批 → 幂等，不新签两套
line("3. 鉴定人甲重送同一批 P1/P2/P3 → P3 沿用凭据，不重复签发")
batch3, errors = phasing.apply_phasing(
    "鉴定人甲",
    [
        {"陶片编号": "P1", "申请分期": "龙山晚期", "依据": "口沿绳纹"},
        {"陶片编号": "P2", "申请分期": "龙山晚期", "依据": "口沿绳纹"},
        {"陶片编号": "P3", "申请分期": "龙山早期", "依据": "篮纹鼓腹盆"},
    ],
    "重送同一批",
)
assert not errors, errors
print_batch(batch3)
p3 = sherd("P3")
assert len(p3["签收记录"]) == 1, "重送不得新增凭据"
p3_result = next(r for r in batch3["签收结果"] if r["陶片编号"] == "P3")
assert p3_result.get("是否沿用") is True and p3_result["凭据编号"] == p3_cred
print("  断言通过：P3 沿用原凭据，签收记录仍为 1 条")

# -------------------------------- 4. 入库尝试：P3 入库 vs 组合入库
line("4a. P3 单独入库（证据独立、凭据齐全）→ 应成功")
art, msg = phasing.warehouse_sherd(p3["id"])
print(" ", msg)
assert art is not None and art["分期凭据编号"] == p3_cred
assert art["分期"] == "龙山早期"

line("4b. 再次对 P3 入库 → 幂等，不重复建档")
art2, msg = phasing.warehouse_sherd(p3["id"])
print(" ", msg)
assert art2["id"] == art["id"]
assert len([a for a in artifact_svc.list_entries(size=100)[0] if a.get("分期凭据编号") == p3_cred]) == 1

line("4c. 组合 ASM-01 入库（未核定、P2 无分期）→ 应阻断并给补证")
asm = asm_svc.list_entries(size=100)[0][0]
art3, msg = phasing.warehouse_assemblage(asm["id"])
print(" ", msg)
assert art3 is None

line("4d. P1 单独入库（组合未核定、自身无凭据）→ 应阻断")
art4, msg = phasing.warehouse_sherd(p1["id"])
print(" ", msg)
assert art4 is None

# -------------------------------- 5. P2 清洗、组合核定
asm = asm_svc.list_entries(size=100)[0][0]
line("5a. P2 未清洗时核定组合 ASM-01 → 阻断并给出补证项")
asm_block, msg = phasing.confirm_assemblage(asm["id"], "组合核定人丙")
print(" ", msg)
assert asm_block is None

line("5b. 完成 P2 清洗登记")
s, msg = phasing.clean_sherd(p2["id"])
print(" ", msg)
assert s["清洗状态"] == "已清洗"

line("5c. 成员全部清洗后核定组合 → 成功")
asm2, msg = phasing.confirm_assemblage(asm["id"], "组合核定人丙")
print(" ", msg)
assert asm2["核定状态"] == "已核定"

line("5d. 重复核定同一组合 → 幂等，不重复记录")
asm3, msg = phasing.confirm_assemblage(asm["id"], "组合核定人丙")
print(" ", msg)
assert asm3["id"] == asm2["id"]

# -------------------------------- 6. 重新提交未办部分 P1/P2
line("6. P2 清洗后，甲重新提交未办部分 P1/P2 分期")
batch4, errors = phasing.apply_phasing(
    "鉴定人甲",
    [
        {"陶片编号": "P1", "申请分期": "龙山晚期", "依据": "口沿绳纹"},
        {"陶片编号": "P2", "申请分期": "龙山晚期", "依据": "清洗后确认绳纹"},
    ],
    "清洗后补提",
)
assert not errors, errors
print_batch(batch4)
p1, p2 = sherd("P1"), sherd("P2")
assert p1["当前分期凭据"] and p2["当前分期凭据"]
assert p1["当前分期"] == p2["当前分期"] == "龙山晚期"
asm = asm_svc.list_entries(size=100)[0][0]
assert asm["status"] == "已分期" and asm["当前分期"] == "龙山晚期"
print("  断言通过：P1/P2 逐片签收，组合随成员一致分期推进到「已分期」")

# -------------------------------- 7. 乙再对 P2 签收 → 仍冲突
line("7. 乙对 P2 重叠签收 → 冲突阻断")
batch5, errors = phasing.apply_phasing(
    "鉴定人乙", [{"陶片编号": "P2", "申请分期": "二里岗期", "依据": "异议"}], "冲突复验"
)
print_batch(batch5)
assert sherd("P2")["当前分期凭据"]["鉴定人"] == "鉴定人甲"
assert len(sherd("P2")["签收记录"]) == 1

# -------------------------------- 8. 组合入库：按一件计，不多算
line("8. 组合 ASM-01 入库 → 一件器物，成员合并计数")
art5, msg = phasing.warehouse_assemblage(asm["id"])
print(" ", msg)
assert art5 is not None and art5["器物计数"] == 1
assert art5["成员陶片"] == ["P1", "P2"]
assert art5["分期"] == "龙山晚期"

line("8b. 组合重复入库 → 幂等，未多算")
art6, msg = phasing.warehouse_assemblage(asm["id"])
print(" ", msg)
assert art6["id"] == art5["id"]

line("8c. 组合成员 P1 再单独入库 → 阻断，防止一件器物重复计数")
art7, msg = phasing.warehouse_sherd(p1["id"])
print(" ", msg)
assert art7 is None

# -------------------------------- 9. 最终核对
line("9. 最终归档核对")
for r in sherd_svc.list_entries(size=100)[0]:
    cred = r.get("当前分期凭据") or {}
    print(f"  陶片 {r['陶片编号']}: 状态={r['status']} 分期={r['当前分期'] or '无'} "
          f"凭据={cred.get('凭据编号', '无')} 签收条数={len(r['签收记录'])}")
for r in artifact_svc.list_entries(size=100)[0]:
    if r.get("分期凭据编号"):
        print(f"  入库遗物 {r['遗物编号']}: 名称={r['器物名称']} 分期={r['分期']} "
              f"计数={r.get('器物计数', 1)} 来源组合={r.get('来源组合', '独立')}")
batches, total = phasing.list_entries(size=100)
print(f"  分期批次共 {total} 条；P3 签收记录始终 1 条（未重签）；组合入库仅 1 件（未多算）")
assert len(sherd("P3")["签收记录"]) == 1
warehoused = [a for a in artifact_svc.list_entries(size=100)[0] if a.get("分期凭据编号")]
assert len(warehoused) == 2  # P3 一件 + 组合一件
print("\n全部断言通过 ✔")
