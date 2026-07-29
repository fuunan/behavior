# Tasks: v2.0.3 多范式 Pipeline 验证 + 数据库同步

## Task 1: Split API 自动录入小鼠
- [x] `SplitRequest` schema 增加 `project_id` 字段
- [x] `PipelineService.split()` 完成后写入 mice 表（每象限自动创建）
- [x] split 端点传入 project_id

## Task 2: 扩展全链路测试脚本 (OF + NOR + 3CT)
- [x] 更新 `tests/integration/run_full_pipeline.py`
  - OF 旷场: split → track → analyze ✅
  - NOR 新物体: split → track → analyze ✅ (DI/PI=0需标定roi_config)
  - EPM 十字高架: split → track → analyze ✅ (需标定roi_config)
  - 3CT 三箱: split(N3) → track → analyze ✅ (需标定roi_config)
  - 各范式验证 DB 有鼠 + 结果文件存在 ✅

## Task 3: 重跑测试并验证前端
- [ ] 运行测试脚本
- [ ] 验证前端能看到所有项目的小鼠和分析结果

# Task Dependencies
- Task 2 依赖于 Task 1
- Task 3 依赖于 Task 2
