# Spec: v2.0.2 Pipeline 端到端实测 — 真实视频分割→追踪→分析→结果输出

> **目标版本**: 2.0.2
> **前置版本**: 2.0.1 (端到端元数据测试完成)
> **更新类型**: 修订号 — Pipeline 全链路实测 + 结果输出验证

---

## Why

v2.0.1 完成了元数据 CRUD 链路测试，但 split → track → analyze 的 Pipeline 链未用真实视频跑通。用户要求：
1. 使用 `test_data/旷场/` 真实视频跑完整流水线
2. 模拟真实用户使用场景（注册→创建项目→上传视频→执行分析→查看结果）
3. 在测试文件夹中看到最终分析结果文件

## What Changes

- 创建独立端到端 Pipeline 测试脚本 `tests/integration/run_full_pipeline.py`
- 使用 `test_data/旷场/5M_1-4_2026-06-06_09_17_26_0.avi`（OF 范式，604MB）
- 完整流程：Register → Login → CreateProject → CreateExperiment → Split → Track → Analyze → Verify Output
- 输出目录：`data/files/experiments/{id}/` 含子视频、CSV、PNG
- 最终结果：`data/files/experiments/{id}/analyzed/indicator.csv`

## Impact

- Affected specs: v2.0.1-e2e-testing (延续 Pipeline 测试)
- Affected code: `tests/integration/run_full_pipeline.py` — **新建**

---

## ADDED Requirements

### Requirement 1: 真实视频 Pipeline 全链路
系统 SHALL 支持使用真实 4 象限视频跑通 split → track → analyze 全链路，输出可验证的结果文件。

#### Scenario: OF 旷场视频全流程
- **WHEN** 运行 `tests/integration/run_full_pipeline.py`
- **THEN** `data/files/experiments/{id}/` 下生成 4 个象限子视频、4 个 tracking CSV、4 个 background PNG
- **AND** `data/files/experiments/{id}/analyzed/indicator.csv` 包含各鼠分析指标

### Requirement 2: 结果可验证
系统 SHALL 确保 Pipeline 输出文件可直接查看验证。

#### Scenario: 检查输出文件
- **WHEN** 脚本运行完成
- **THEN** indicator.csv 存在且含 total_dist、center_time、velocity 等 OF 指标
- **AND** 至少有一份 route.png / heatmap.png（从 tracking CSV 绘制）

---

## MODIFIED Requirements

无。

## REMOVED Requirements

无。
