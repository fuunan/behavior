# Meta-Agent 持久记忆

> 此文件在每次会话结束时自动写入，新会话开始时自动读取。
> 记录对话状态、关键决策和当前进度。
> 最多保留 500 字，超出的旧条目会被自动清理。

## 当前进度

v1.0.0 核心架构已全面重构完成，通过导入和 UI 实例化验证。

**已完成（本次会话）**：
- 数据模型层扩充：Mouse（19字段）/Project（+colony数据）/Strain/Cage/BreedingPair/Litter/LifeEvent
- 核心层：ProjectScanner 完整扫描 colony/ + mouse.json 新字段，CommandExecutor（10+ 个 API）
- UI 层：双 Tab（鼠房管理/行为学实验），5 个操作面板全部接通（分割含象限分配表/追踪/分析/标定/结果+导出）
- 清理：删除 doc/prompt/，更新 CURRENT.md → v1.0.0

**关键决策**：
- 文件系统即数据库：鼠文件夹 = 实体，colony/ 管理品系笼位繁殖。不引入 SQLite
- 统一命令层：CommandExecutor = UI 面板和未来 Agent 共用 API
- 绘图：内置轻量预览（柱状/箱线/散点），导出 GraphPad/R 格式。不做完整绘图引擎
- 标定面板：框架已就位（范式切换+加载/保存），交互式 ROI（QGraphicsView 拖拽）留待下轮
- 旧版提示词已删除，legacy/ 代码保留

**下一步**：
- 鼠详情面板（生命周期 + 实验历史弹出）
- 标定面板 QGraphicsView 交互式 ROI 绘制
- 繁殖管理页面
- 用 test_data/ 目录做完整流程测试
