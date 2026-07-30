# 重构阶段 R3 视频预处理内部拆分整体验收报告

> 日期：2026-07-30
> 状态：R3.1、R3.2、R3.3 已通过用户整体验收
> 起点：`refactor-r3.1-accepted-2026-07-30`（提交 `12a60f8`）
> 分支：`codex/refactor-r3-2`

## 1. 阶段范围

### R3.1：稳定服务边界

- 建立 Raw、媒体检查、规划、执行、目录、采集草稿和正式分配七个服务入口；
- REST、Agent/MCP 和媒体解析改为显式选择职责服务；
- 用户于 2026-07-30 完成 R3.1 前端验收。

### R3.2：真实实现迁移

- RawMediaService 直接拥有 Raw 路径、登记、上传、同步、修改和删除保护；
- MediaInspectionService 直接拥有首帧、指定时间帧和时间轴预览；
- PreprocessPlanningService 直接拥有配方与技术切段校验；
- PreprocessExecutionService 直接拥有配方执行和 PreprocessRun/Output 生成；
- PreprocessCatalogService 直接拥有产物查询、预览与来源溯源；
- AcquisitionDraftService 直接拥有采集记录、规则校验、草稿和确认编排；
- AssignmentService 直接拥有 ObservationUnit/AssetAssignment 写入和独立删除。

跨职责依赖通过同一事务中的显式服务引用完成，不再把所有调用转发到共享业务内核。

### R3.3：兼容收敛

- 删除 1761 行 `preprocessing_kernel.py`；
- 删除未被生产代码使用的旧 `PreprocessingService` 兼容类；
- `PreprocessingServices` 缩减为 62 行组装门面；
- 新增 685 行纯 `preprocessing_support.py`，只保存媒体算法、技术标识和
  `PreprocessingContext`，不包含数据库业务用例；
- 故障注入测试改为通过 RawMediaService 正式边界完成；
- 仓库生产代码不再引用 `preprocessing_kernel` 或 `_kernel` 委托。

## 2. 结构结果

七个服务当前规模：

- RawMediaService：341 行；
- MediaInspectionService：83 行；
- PreprocessPlanningService：93 行；
- PreprocessExecutionService：182 行；
- PreprocessCatalogService：166 行；
- AcquisitionDraftService：248 行；
- AssignmentService：185 行。

每个文件可独立定位对应职责，纯视频算法仍可被工作流复用，但数据库写入不再藏在算法
support 或 HTTP 路由中。

## 3. 自动化门禁

结构与预处理定向测试：

```text
21 passed
```

仓库根目录后端全量：

```text
197 passed, 38 existing deprecation warnings
```

第一次全量执行在既有测试 SQLite 启动写入时出现一次 `database is locked`；进程退出后
使用新的临时目录完整重跑通过，未形成可复现产品故障。

前端：

```text
npm run build：通过
Playwright 全量：5 passed (1.6m)
```

浏览器覆盖 Barnes、逐鼠实验、绘图、多鼠预处理与分配，以及
OF/NOR/EPM/3CT 统一工作台。

## 4. 保持不变

- 未修改数据库 schema、主键或正式数据；
- 未修改五个范式输入槽位、就绪规则和指标公式；
- 未从文件名或目录名推断实验语义；
- 未删除 AssetAssignment、ObservationUnit、ExperimentFile 或 manifest；
- 未引入 Artifact Store、Alembic、Worker、Celery、SLEAP 或服务器部署改造；
- 未修改 REST、SDK、MCP 响应和前端操作顺序。

## 5. 后续阶段归属

- Alembic、Artifact Store、路径迁移和双重事实源对账属于 R4；
- 持久化批处理进度、Worker、租约和重试属于 R5；
- Barnes 训练日/轮次数量规则属于经产品确认的范式契约切片；
- R4 规划已保存在独立 `codex/refactor-r4` 分支，R3 整体验收前不继续编码。

## 6. 用户复核建议

本次没有界面和流程变化，完整浏览器用户模拟已通过。用户可重点确认：

1. 同意“纯媒体算法 support 可以共享，但数据库业务用例必须归七个服务”的边界；
2. 同意删除未使用的内部兼容类和 kernel；
3. 同意 R3 整体通过并恢复 R4 规划。

## 7. 用户确认

- [x] R3.1 服务边界和前端流程通过
- [x] R3.2 七个服务真实实现迁移自动化通过
- [x] R3.3 kernel 与旧兼容类收敛自动化通过
- [x] 后端、构建和浏览器全量门禁通过
- [x] 用户同意 R3 整体通过（2026-07-30）
