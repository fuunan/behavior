# Tasks: v2.0.1 端到端测试 — 补齐空缺 + 实测验证

## Task 1: 补齐 Experiments CRUD API
- [x] 新建 `backend/app/services/experiment_service.py`
  - `ExperimentService(db)` — `create`, `list_by_project`, `get`, `delete` 方法
- [x] 新建 `backend/app/api/v1/experiments.py`
  - `POST /` (create), `GET /` (list, 支持 ?project_id=), `GET /{id}`, `DELETE /{id}`
- [x] 更新 `backend/app/api/v1/router.py` — 注册 experiments 路由

## Task 2: 补齐 SDK experiments + pipelines 子API
- [x] 修改 `sdk/client.py`
  - 新增 `_ExperimentAPI` — `create`, `list_all`, `get`, `delete` 方法
  - 新增 `_PipelineAPI` — `split`, `track`, `analyze`, `aggregate`, `export` 方法
  - `BehaviorAppClient` 新增 `experiments` 和 `pipelines` property

## Task 3: 补齐 Web 前端 API 层缺口
- [x] 检查 `web/src/api/experiments.ts` 是否存在，不存在则新建
- [x] 检查 `web/src/api/pipelines.ts` 是否与后端完全对齐
- [x] 确保 ExperimentPage.tsx 使用 `api/experiments.ts` 调用

## Task 4: 编写端到端集成测试脚本
- [x] 新建 `tests/integration/__init__.py`
- [x] 新建 `tests/integration/test_e2e_pipeline.py`
  - 测试1: SDK 元数据全链路（register→project→mice→experiment→list→delete）
  - 测试2: Pipeline 分割（使用 test_data/旷场/ 真实视频）
  - 测试3: Pipeline 追踪（使用分割输出）
  - 测试4: Pipeline 分析（OF 范式）
  - 测试5: 聚合 + 导出

## Task 5: API↔UI 接口对照验证
- [x] 生成 API 端点 vs 前端页面/组件 的对照表
- [x] 标记任何 API 有但前端缺失的缺口

# Task Dependencies
- Task 3 依赖于 Task 1 (前端需要实验 API)
- Task 4 依赖于 Task 1 + Task 2 (集成测试需要 API + SDK)
- Task 2 独立，可与 Task 1 并行
- Task 5 依赖于 Task 1-4 全部完成
