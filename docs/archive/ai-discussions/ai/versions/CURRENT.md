# 当前版本

> **版本号**: 1.0.0
> **更新日期**: 2026-07-22
> **上一版本**: 0.3.4
> **更新类型**: 主版本架构重写（鼠房管理 + 行为分析平台）

---

## 版本概述

v1.0.0 将 BehaviorApp 从"行为学分析工具"升级为"鼠房管理 + 行为学实验分析 + 结果存储"的综合平台。

### 核心变更

1. **数据模型重构** — 新增 Strain/Cage/BreedingPair/Litter/LifeEvent 等鼠房管理模型，扩充 Mouse/Project
2. **文件系统即数据库** — `鼠文件夹/实验名/` 层级结构，project_dir/colony/ 管理品系笼位繁殖
3. **双 Tab UI** — 鼠房管理 Tab + 行为学实验 Tab，工具栏动态切换
4. **小鼠表格主视图** — 行=鼠，列=实验状态，状态格可点击，库存看板
5. **5 个操作面板接通** — 分割（含象限分配）/ 追踪 / 分析 / 标定 / 结果聚合+导出
6. **CommandExecutor API** — UI 和未来 Agent 共用的统一命令层
7. **跨批次自由组合** — 结果面板勾选任意实验批次聚合+导出

---

## 受影响范围

| 文件 | 变更类型 | 说明 |
|------|---------|------|
| behavior_app/models/__init__.py | 重写 | 扩充 Mouse/Project，新增 Strain/Cage/BreedingPair/Litter/LifeEvent/MouseParents/BatchAssignment |
| behavior_app/models/mouse.py | 重写 | Mouse/MouseParents/LifeEvent 重导出 |
| behavior_app/models/experiment.py | 重写 | Experiment/BatchAssignment 重导出 |
| behavior_app/models/project.py | 重写 | Project/Strain/Cage/BreedingPair/Litter 重导出 |
| behavior_app/core/scanner.py | 重写 | v1.0.0 完整扫描：colony/ + mouse.json 新字段 + scan_dict 兼容 |
| behavior_app/core/commands.py | 新建 | CommandExecutor 统一命令层 |
| behavior_app/core/__init__.py | 填充 | 空文件补内容 |
| behavior_app/ui/main_window.py | 重写 | 双 Tab + 工具栏动态切换 + 鼠房管理表格 + 库存看板 |
| behavior_app/ui/mouse_table.py | 保留 | 复用现有实现 |
| behavior_app/ui/operation_panel.py | 重写 | 占位 QLabel → 5 个真实子面板 |
| behavior_app/ui/panels/split_panel.py | 重写 | 视频添加 + 象限分配表 + 自动分配 + 分割执行 |
| behavior_app/ui/panels/track_panel.py | 重写 | 实验选择 + 逐鼠进度条追踪 |
| behavior_app/ui/panels/analyze_panel.py | 重写 | 参数设置 + 逐鼠进度条分析 + 自动聚合 |
| behavior_app/ui/panels/calibrate_panel.py | 重写 | 统一标定框架（范式切换 + 加载/保存占位） |
| behavior_app/ui/panels/result_panel.py | 重写 | 批次勾选 + 跨批次聚合表 + CSV/Tidy 导出 |
| plugins/__init__.py | 填充 | 空文件补内容 |
| doc/prompt/ | 删除 | 旧版提示词已无用 |

---

## 更新日志

- [v1.0.0] 鼠房管理 + 行为分析 UI 全面接通
- [v1.0.0] CommandExecutor API 统一命令层
- [v1.0.0] 双 Tab 架构 + 5 操作面板
- [v1.0.0] 跨批次结果聚合 + 多格式导出

---

> 历史版本: `git log -- .ai/versions/CURRENT.md`
