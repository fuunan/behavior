# Checklist: v2.1.1 前端动态探查

## Happy Path (5 journeys)
- [x] Register + Login + List Projects
- [x] List Mice 字段完整
- [x] PipelineConfigs + Create Experiment + Run Pipeline
- [x] Experiment Detail + Aggregate + Export
- [x] Tools + Configs

## Cross-page Navigation (4 scenarios)
- [x] 切换项目→小鼠列表更新(无旧数据残留)
- [x] 切换项目→实验列表更新
- [x] 创建→查看→删除→列表刷新
- [x] 添加小鼠→列表新增

## Error / Edge Cases (5 scenarios)
- [x] 未登录→401
- [x] 不存在的项目→空数组
- [x] 缺必填字段→422
- [x] 不存在的范式→空数组
- [x] 无token访问→401

## Data Consistency (2 checks)
- [x] mouse_count == mice.length
- [x] Pipeline完成→experiment.status更新

## Breakpoints Report
- [x] 写入 breakpoints.md
- [x] 0个中断点，全部通过
