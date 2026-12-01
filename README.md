# 考古发掘资料管理系统

考古学家、发掘技师和文物修复师共同管理考古发掘探方，记录出土遗物遗存，鉴定修复后按发掘规程编制报告归档。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 遗址登记 | `site_register` | 遗址档案 | 遗址编号、遗址名称、所属年代 |
| 探方布设 | `trench_layout` | 探方档案 | 探方编号、所属遗址、边长尺寸 |
| 地层记录 | `stratum_record` | 地层档案 | 所属探方、层位编号、土层描述 |
| 遗物登记 | `artifact_register` | 遗物档案 | 遗物编号、出土地点、出土层位 |
| 遗迹记录 | `feature_record` | 遗迹档案 | 遗迹编号、所属探方、遗迹类型 |
| 摄影记录 | `photography_log` | 照片档案 | 拍摄对象、拍摄类型、拍摄角度 |
| 绘图档案 | `drawing_archive` | 绘图记录 | 绘图编号、绘图对象、绘图类型 |
| 土样采集 | `soil_sample_tag` | 土样档案 | 样品编号、取样探方、取样层位 |
| 测年鉴定 | `dating_test` | 测年记录 | 送检样品、测年方法、测年结果 |
| 文物修复 | `restoration_record` | 修复档案 | 修复对象、病害类型、修复方法 |
| 保存环境 | `conservation_env` | 环境记录 | 保存空间、温度读数、湿度读数 |
| 陶器类型学 | `ceramic_typology` | 类型记录 | 器物编号、器型类型、纹饰描述 |
| 陶片本体 | `ceramic_sherd` | 陶片档案 | 陶片编号、清洗状态、证据独立性、当前分期凭据 |
| 陶片组合 | `ceramic_assemblage` | 组合证据 | 组合编号、成员陶片、核定人、核定状态 |
| 分期申请 | `phasing_application` | 分期批次 | 批次编号、鉴定人、逐项签收结果、签收统计 |
| 发掘日志 | `daily_journal` | 日志档案 | 发掘日期、所属探方、工作内容 |
| 测绘记录 | `survey_mapping` | 测绘数据 | 测绘对象、测绘方法、控制点数量 |
| 田野报告 | `field_report` | 报告档案 | 报告编号、所属遗址、报告章节 |
| 学术论文 | `academic_paper` | 论文档案 | 论文标题、研究遗址、作者团队 |
| 合作团队 | `cooperation_team` | 团队档案 | 团队名称、所属机构、参与人员 |
| 公众传播 | `public_outreach` | 传播资料 | 资料名称、传播主题、目标受众 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 陶器分期复核（组合陶片批量入口）

陶器类型学原先没有批量复核组合陶片的入口。`ceramic_sherd`（陶片本体）、
`ceramic_assemblage`（组合证据）、`phasing_application`（分期申请）三个模块在
`PhasingView.vue`（路由 `/phasing`）组成一个复核工作台，一次分期申请同时保留
陶片本体、组合证据和逐项签收结果。领域逻辑集中在
`app/services/phasing_application.py`，跨模块写入走 `store.edit_many` 单事务，
`BEGIN IMMEDIATE` 保证并发签收串行化。

四条硬规则：

1. **同一有效陶片只有一条当前分期。** 不同鉴定人对重叠陶片的签收判「冲突阻断」，
   不覆盖既有凭据；同一鉴定人重送沿用原凭据（`是否沿用`），不新签第二套结论。
2. **成员未核定的组合不能按两件独立器物计入成果。** 组合成员须全部清洗并经成员
   核定，未核定时成员陶片只能整体补证，单件入库与组合入库都会被阻断。
3. **保留上次已入库的分期凭据与当时成员。** 入库时把凭据快照、组合成员冻结到
   遗物档案；重送同一批或重复入库均幂等返回，不重复建档、不重复计数。
4. **入库关联已核定分期与组合成员再决定标注。** 无凭据、未核定组合、成员分期
   不一致一律不予入库；待清洗件返回可操作「补证项」（先清洗登记/补组合核定），
   不拿临时判断入库。

专用接口（先于通用资源路由注册）：

| 接口 | 作用 |
| --- | --- |
| `POST /api/phasing_application/apply` | 批量提交分期申请，返回每片陶片的逐项签收结果 |
| `POST /api/phasing_application/sherds/{id}/clean` | 陶片清洗登记（补证前置） |
| `POST /api/phasing_application/assemblages/{id}/confirm` | 组合成员核定 |
| `POST /api/phasing_application/sherds/{id}/warehouse` | 独立证据陶片单件入库 |
| `POST /api/phasing_application/assemblages/{id}/warehouse` | 已核定组合按一件器物入库 |

签收状态取值：`已签收`、`待补证`、`冲突阻断`、`不予签收`；批次状态取值：
`全部签收`、`部分签收待补证`、`签收冲突`。陶片的分期/入库与组合的核定/分期/入库
已从通用动作入口收口，只能经上述专用接口办理，以保证凭据完整。

场景脚本（含断言）：`backend/tests/e2e_phasing.py`，覆盖「P2 未清洗时申请
P1/P2/P3 → P3 单件入库与组合入库尝试 → P2 清洗后重提未办部分 → 确认 P3 未重签、
组合标注未多算」全流程，运行方式：

```bash
cd backend
WORKBENCH_DB=/tmp/wb_e2e.sqlite3 .venv/bin/python tests/e2e_phasing.py
```
