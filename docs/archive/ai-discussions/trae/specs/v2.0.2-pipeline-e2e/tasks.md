# Tasks: v2.0.2 Pipeline 端到端实测

## Task 1: 创建全链路 Pipeline 测试脚本
- [x] 新建 `tests/integration/run_full_pipeline.py`
  - Step 1: Register 新用户
  - Step 2: Create Project "旷场实测"
  - Step 3: Create Experiment (paradigm=OF)
  - Step 4: Split 视频 (test_data/旷场/5M_1-4_2026-06-06_09_17_26_0.avi)
  - Step 5: Track 所有子视频
  - Step 6: Analyze (OF 范式, total_min=10)
  - Step 7: Aggregate + Export
  - Step 8: 验证输出文件存在

# Task Dependencies
- Task 1 无依赖，可直接执行
