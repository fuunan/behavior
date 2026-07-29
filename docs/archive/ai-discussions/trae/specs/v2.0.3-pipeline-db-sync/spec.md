# Spec: v2.0.3 多范式 Pipeline 验证 + 数据库同步

> **目标版本**: 2.0.3
> **前置版本**: 2.0.2 (仅 OF 实测)
> **更新类型**: Bug Fix + 扩展测试

---

## Why

v2.0.2 只测了 OF 范式，存在两个问题：
1. **Split 后不回写数据库**：分割出 4 象限小鼠，但未写入 mice 表，前端看到空项目
2. **NOR/3CT 未验证**：test_data 中有 NOR×1、3CT×3 真实视频，需要确保都能跑通

## What Changes

- Split API 完成后自动将象限小鼠写入数据库
- 扩展测试脚本覆盖 **全部 4 种范式**: OF + NOR + EPM + 3CT
- 每种范式跑完整 split → track → analyze 流水线

## Impact

- Affected code:
  - `backend/app/services/pipeline_service.py` — split 写入 mice 表
  - `backend/app/api/v1/pipelines.py` — split 端点接收 project_id
  - `tests/integration/run_full_pipeline.py` — 扩展为 4 范式

---

## ADDED Requirements

### Requirement 1: Split 后自动录入小鼠
Split API SHALL 分割完成后将象限小鼠写入数据库。

### Requirement 2: NOR 范式全链路
系统 SHALL 支持 NOR（新物体识别）范式从视频到分析结果的完整流水线。

### Requirement 3: EPM 范式全链路
系统 SHALL 支持 EPM（十字高架）范式从视频到分析结果的完整流水线。

### Requirement 4: 3CT 范式全链路
系统 SHALL 支持 3CT（三箱社交）范式从视频到分析结果的完整流水线，支持 3 个 phase 视频合并分析。

---
