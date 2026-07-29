# Tasks: v2.1.1 前端动态探查

## Task 1: 编写全场景动态测试脚本
- [x] 新建 `tests/integration/test_ui_flow_dynamic.py`
  覆盖 16 场景:
  **Happy Path × 5**: Register→Login→Projects | Mice list | PipelineConfig→CreateExp→Run | Experiment→Aggregate→Export | Tools→Configs
  **跨页切换 × 4**: 切换项目刷新列表 | 创建后删除 | 添加鼠标 | 创建实验后查询
  **边界异常 × 5**: 未登录 | 无效ID | 缺字段 | 无效范式 | 无token
  **数据一致性 × 2**: mouse_count核对 | Pipeline状态更新

## Task 2: 运行测试 + 输出中断报告
- [ ] 确保后端 localhost:8000 运行
- [ ] 运行脚本，输出每个场景 ✅/❌ + 错误详情
- [ ] 写入 breakpoints.md

## Task 3: 分类中断点
- [ ] Critical/Medium/Low 分类
- [ ] 输出下一阶段修复清单

# Dependencies
- Task 2→3 依赖于 Task 1
- 本 Spec 只诊断不修复
