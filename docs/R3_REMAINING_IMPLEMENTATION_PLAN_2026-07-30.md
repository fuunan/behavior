# R3 剩余实施计划：R3.2 与 R3.3

> 日期：2026-07-30
> 状态：R3.2/R3.3 实现与自动化门禁完成，等待用户整体验收
> 起点：`refactor-r3.1-accepted-2026-07-30`（提交 `12a60f8`）
> 分支：`codex/refactor-r3-2`

## 1. 重新界定 R3

R3.1 已完成七个服务边界、适配层迁移和用户验收，但真实实现仍集中在约 1760 行的
`preprocessing_kernel.py`。因此 R3.1 是“稳定接口建立”，不是 R3 整体结束。

R3 剩余工作分为：

- R3.2：把真实业务实现迁入七个职责服务；
- R3.3：删除实现 kernel 和未使用兼容门面，收敛依赖方向；
- R3 整体验收：重新执行全部门禁并由用户确认。

## 2. R3.2：真实实现迁移

### 2.1 共享基础

建立轻量 `PreprocessingContext`，只保存同一事务使用的：

- `AsyncSession`；
- `LocalFileStore`；
- Raw library root。

媒体算法、路径规范化、校验值、预览和变换函数进入无数据库业务职责的纯工具模块。
工具模块不得导入 FastAPI 路由、实验语义服务或七个职责服务。

### 2.2 七个服务的所有权

- RawMediaService：Raw 路径、登记、上传、查询、同步、修改和删除保护；
- MediaInspectionService：Raw 帧、时间轴扫描和技术预览；
- PreprocessPlanningService：配方创建、查询和技术切段校验；
- PreprocessExecutionService：读取 Raw 与配方、执行变换、生成 PreprocessRun/Output；
- PreprocessCatalogService：产物查询、预览和 Raw 到正式分配的只读溯源；
- AcquisitionDraftService：采集记录、规则校验、草稿生成和确认编排；
- AssignmentService：ObservationUnit 与兼容 AssetAssignment 的写入、查询和独立删除。

跨职责调用使用显式依赖：

- inspection、execution、catalog、assignment 可使用 RawMediaService 解析 Raw 路径；
- acquisition draft 可使用 AssignmentService 确认用户选择；
- 服务不得相互反向调用或导入 API 路由。

## 3. R3.3：兼容层收敛

- 删除 `preprocessing_kernel.py`；
- 删除未被生产代码使用的旧 `PreprocessingService` 兼容类；
- `PreprocessingServices` 只负责构造上下文和组装七个服务；
- 旧测试改为通过正式服务边界注入故障；
- `_activity_mask`、`_materialize_video`、`_preview_frame` 暂由门面重导出，
  保持工作流与既有测试兼容，后续调用方可单独迁移到纯工具模块；
- 仓库内不得再出现 `preprocessing_kernel` 或 `_kernel` 委托。

## 4. 明确不进入 R3

- Alembic、Artifact Store、绝对路径迁移和正式数据库回填属于 R4；
- AssetAssignment 与 ObservationUnit 的物理 schema 收敛属于 R4；
- 预处理批处理持久化、Worker、租约和重试属于 R5；
- Barnes 训练日/轮次数量规则属于需产品确认的范式契约切片；
- 不修改数据库 schema、范式输入槽位、指标公式、页面流程或真实用户数据。

## 5. 结构门禁

- 七个职责服务不得导入 `preprocessing_kernel`；
- 七个职责服务不得保存 `_kernel` 或只做 `*args/**kwargs` 转发；
- `preprocessing_kernel.py` 不存在；
- `PreprocessingServices` 组装显式依赖，不承载领域实现；
- API、Agent、媒体解析、SDK/MCP 不依赖纯工具模块中的数据库细节；
- 服务与纯工具模块均不得导入 `backend.app.api`。

## 6. 功能门禁

- 保留 R3.1 的 Raw、媒体检查、配方、执行、目录、采集草稿与分配测试；
- 保留跨鼠分配独立删除与 Raw 引用删除保护；
- 保留无权限历史路径同步降级；
- 增加服务直接调用测试，证明实际实现不经 kernel；
- 根目录后端全量、前端构建、预处理 Playwright 和全量 Playwright 通过。

## 7. R3 整体完成条件

R3 只有在 R3.2 与 R3.3 均完成、结构门禁和功能门禁通过、用户确认后，才能创建新的
R3 整体 accepted 提交与标签。现有 `refactor-r3-accepted-2026-07-30` 仅指向 R3.1
提交，最终收尾时应更正为精确的 R3.1 标签并为完整 R3 创建新的验收标签。
