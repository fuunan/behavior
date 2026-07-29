# Spec: v2.0.1 端到端测试 — 补齐空缺 + 实测验证

> **目标版本**: 2.0.1
> **前置版本**: 2.0.0 (Phase A-E 全部完成)
> **更新类型**: 修订号 — 补齐实验CRUD + SDK方法 + 端到端集成测试

---

## Why

v2.0.0 五个 Phase 完成后，缺少端到端验证。经探索发现 3 个遗留问题：

1. **实验 CRUD API 缺失**: router 未注册 experiments 路由，前端无法创建/查看实验
2. **SDK 方法不完整**: 缺少 `experiments.*` 和 `pipelines.*` 子API，Agent 无法通过 SDK 调用完整流水线
3. **test_data 目录有真实视频**: OF×1 / NOR×1 / 3CT×3（EPM 为空），可做真实数据跑通测试

## What Changes

- 新增 experiments CRUD API 路由 + Service
- 扩展 SDK 增加 `experiments` 和 `pipelines` 子API
- 扩展 Web 前端 `api/experiments.ts` + `api/pipelines.ts` 补齐缺口
- 新建端到端测试脚本 `tests/integration/test_e2e_pipeline.py`（使用 SDK 跑完整流水线）
- 编写 API↔UI 接口对照表文档

## Impact

- Affected specs: v2.0.0-architecture-plan (延续)
- Affected code:
  - `backend/app/services/experiment_service.py` — **新建**
  - `backend/app/api/v1/experiments.py` — **新建**
  - `backend/app/api/v1/router.py` — 注册 experiments 路由
  - `sdk/client.py` — 新增 `_ExperimentAPI` + `_PipelineAPI`
  - `web/src/api/experiments.ts` — 补齐（如果缺失）
  - `web/src/api/pipelines.ts` — 已存在，检查完整性
  - `tests/integration/test_e2e_pipeline.py` — **新建**

---

## ADDED Requirements

### Requirement 1: Experiments CRUD API
系统 SHALL 提供完整的实验 CRUD REST API。

#### Scenario: 创建实验
- **WHEN** 用户 POST `/api/v1/experiments` 含 `name`, `paradigm`, `project_id`
- **THEN** 返回实验对象（含 id, status="pending"）

#### Scenario: 列出项目下的实验
- **WHEN** 用户 GET `/api/v1/experiments?project_id=1`
- **THEN** 返回该项目下所有实验列表

#### Scenario: 删除实验
- **WHEN** 用户 DELETE `/api/v1/experiments/{id}`
- **THEN** 实验及关联数据被删除

### Requirement 2: SDK 补齐 experiments + pipelines 子API
Python SDK (BehaviorAppClient) SHALL 提供 `client.experiments.*` 和 `client.pipelines.*` 方法。

#### Scenario: SDK 调用实验 CRUD
- **WHEN** Agent 调用 `client.experiments.create(project_id=1, name="OF_0730", paradigm="OF")`
- **THEN** 返回实验 dict

#### Scenario: SDK 调用流水线
- **WHEN** Agent 调用 `client.pipelines.split(experiment_id=1, raw_video_paths=["/data/raw.mp4"])`
- **THEN** 返回分割结果

### Requirement 3: 端到端集成测试
系统 SHALL 提供集成测试脚本，使用 test_data 目录中真实视频跑通完整流水线。

#### Scenario: SDK 端到端（仅 metadata 层，不含视频处理）
- **WHEN** 运行集成测试
- **THEN** 验证 register → login → create_project → add_mice → create_experiment → list_experiments → aggregate → export 全链路通过

#### Scenario: Pipeline 分割+追踪+分析 (真实视频)
- **WHEN** 使用 test_data/旷场/ 中的真实视频
- **THEN** split → track → analyze 三步均成功返回结果

### Requirement 4: API↔UI 接口对照验证
系统 SHALL 保证每个 API 端点在前端 UI 中有对应的调用点。

---

## MODIFIED Requirements

无。

## REMOVED Requirements

无。
