# VERSION 1.0.0 UPDATE GUIDE

> **目标版本**: 1.0.0
> **前置版本**: 0.3.0.1（当前已实现版本）
> **更新类型**: 底层架构完全重写（文件系统数据库 + 表格主视图）
> **设计日期**: 2026-07-20
> **备注**: 本指南是 1.0.0 的唯一实现依据。`doc/versions_update_guide/VERSION_0.3.x*.md` 中的设计（文件管理表格、metadata去重、模式识别、多文件夹追踪、Flow修复）均已整合到本指南中，0.3.x 指南仅作设计历史保留，**不再单独实施**。

---

## 一、为什么要 1.0.0

### 当前架构的根本问题

v0.3.0.1 以"处理步骤"组织一切：

```
Tab1 Split → Tab2 Track → Tab3 Analyze
  所有鼠      所有鼠        所有鼠
  一起切      一起追        一起算
```

"小鼠"没有实体。它的视频散在 `split/`，追踪数据散在 `tracked/`，分析结果散在 `analyzed/`，metadata 飘在 `mice_metadata.csv` 里——没有东西把这些聚合在一起。

### 1.0.0 的核心转变

**从"处理步骤中心"变为"小鼠中心"**：

```
项目文件夹
├── WT-C1-1/           ← 一只鼠 = 一个文件夹
│   ├── mouse.json     ← metadata + 处理状态
│   ├── OF_0701/       ← 一次实验 = 一个子文件夹
│   └── 3CT_0703/
├── WT-C1-2/
└── KO-C1-1/
```

**三个关键决策**：
1. **文件系统即数据库** — 不维护 JSON 注册表，文件夹结构本身就是数据
2. **表格主视图** — 一行一只鼠，实验为动态列，状态格可点击
3. **底栏操作面板** — 分割/追踪/分析/标定/结果统一在底部滑出，不切 Tab

---

## 二、文件系统数据模型

### 2.1 目录结构

```
MyProject/                           ← 一个项目 = 一个文件夹
│
├── WT-C1-1/                         ← 小鼠文件夹（文件夹名 = mouse_id）
│   ├── mouse.json                   ← 该鼠 metadata + 全部处理状态
│   │
│   ├── OF_20260701/                 ← 旷场实验（{行为类型}_{日期}）
│   │   ├── video.mp4                ← 分割后的单鼠视频
│   │   ├── tracking.csv             ← 追踪数据
│   │   ├── background.png           ← 背景图（供标定）
│   │   ├── calibration.json         ← 标定参数
│   │   └── analyzed/
│   │       ├── all.csv              ← 分析结果：汇总行
│   │       ├── sep.csv              ← 分析结果：逐帧
│   │       ├── route.png            ← 轨迹图
│   │       └── heatmap.png          ← 热力图
│   │
│   ├── NOR_20260715/                ← 新物体识别实验
│   │   └── ...
│   │
│   └── 3CT_20260720/                ← 三箱实验（多阶段）
│       ├── phase1/
│       │   ├── video.mp4
│       │   └── tracking.csv
│       ├── phase2/
│       │   ├── video.mp4
│       │   └── tracking.csv
│       └── phase3/
│           ├── video.mp4
│           └── tracking.csv
│
├── WT-C1-2/
│   ├── mouse.json
│   └── OF_20260701/
│
├── KO-C1-1/                         ← 只有 metadata，还没实验
│   └── mouse.json
│
└── indicator.csv                    ← 汇总结果（自动生成）
```

### 2.2 mouse.json 格式

```json
{
  "mouse_id": "WT-C1-1",
  "metadata": {
    "cage": "C1",
    "sex": "M",
    "genotype": "WT",
    "treatment": "Saline"
  },
  "experiments": {
    "OF_20260701": {
      "type": "OF",
      "date": "2026-07-01",
      "files": {
        "video": "OF_20260701/video.mp4",
        "tracking": "OF_20260701/tracking.csv",
        "background": "OF_20260701/background.png",
        "calibration": "OF_20260701/calibration.json",
        "analysis": {
          "all": "OF_20260701/analyzed/all.csv",
          "sep": "OF_20260701/analyzed/sep.csv",
          "route": "OF_20260701/analyzed/route.png"
        }
      },
      "status": {
        "split": true,
        "tracked": true,
        "calibrated": true,
        "analyzed": true
      }
    },
    "3CT_20260720": {
      "type": "3CT",
      "date": "2026-07-20",
      "phases": ["phase1", "phase2", "phase3"],
      "files": {
        "phase1": {
          "video": "3CT_20260720/phase1/video.mp4",
          "tracking": "3CT_20260720/phase1/tracking.csv"
        },
        "phase2": { "video": "...", "tracking": "..." },
        "phase3": { "video": "...", "tracking": "..." }
      },
      "status": {
        "split": true,
        "tracked": { "phase1": true, "phase2": false, "phase3": false },
        "analyzed": false
      }
    }
  }
}
```

### 2.3 构建规则

- mouse.json **由 App 维护**，它是文件系统的缓存/索引，不是替代品
- 启动时扫描项目文件夹重建 mouse.json（文件系统是唯一真相源）
- mouse.json 损坏/丢失 → 可从文件系统完全重建
- 路径全部使用**相对于小鼠文件夹的路径**

### 2.4 与旧结构的对比

| v0.3.0 | v1.0.0 |
|--------|--------|
| `split/WT-C1-1_1.mp4` | `WT-C1-1/OF_0701/video.mp4` |
| `tracked/csv/WT-C1-1_1.csv` | `WT-C1-1/OF_0701/tracking.csv` |
| `analyzed/WT-C1-1_all.csv` | `WT-C1-1/OF_0701/analyzed/all.csv` |
| `mice_metadata.csv`（一张总表） | `mouse.json`（每鼠独立） |

---

## 三、UI 架构

### 3.1 整体布局：三面板

```
┌─ 工具栏 ─────────────────────────────────────────────────────┐
│ 🐭 MyProject  [+鼠] [导入] [批处理▼]  过滤:[基因型▼][状态▼]  │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ☑│🐭 名称   │笼│性│基因型│ OF_0701  │ NOR_0715 │[+实验]   │
│  ─│─────────│──│─│─────│─────────│─────────│──────────│
│  ☑│ WT-C1-1│C1│M│ WT  │ ✅ 完成 │ ✅ 完成 │          │
│    │ 📹 video.mp4 (2.3MB) 📊 tracking.csv (45KB)          │
│    │ 📈 analyzed/route.png                                 │
│  □│ WT-C1-2│C1│F│ WT  │ ✅ 完成 │ —       │          │
│  □│ KO-C1-1│C2│M│ KO  │ ⏳ 追踪 │ —       │          │
│  ☑│ KO-C1-2│C2│F│ KO  │ —       │ —       │          │
│                                                              │
│  选中 3 只 → [分割] [追踪] [分析] [标定] [一键处理]         │
│                                                              │
├─ ┌─ 🔧 操作面板 ───────────────────────────────────────┐    │
│  │ 追踪: WT-C1-1 OF_0701 ████████████████████ 100% ✅  │    │
│  │ 追踪: KO-C1-1 OF_0701 ████████░░░░░░░░░░░░  67% ⏳  │    │
│  │                                     [取消全部]      │    │
│  └─────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────┘
```

关键交互：
- **顶栏**：项目路径、过滤、全局操作
- **表格**：每行一只鼠，实验为动态列
- **行展开**：双击展开，显示该鼠文件详情 + metadata
- **底栏**：操作面板，可折叠

### 3.2 状态格语义

| 显示 | 含义 | 点击行为 |
|------|------|---------|
| `✅ 完成` | split+track+analyze 全部完成 | 展开实验结果预览 |
| `⏳ 追踪中` | 视频已分割，追踪进行中 | 展开追踪进度 |
| `⏳ 分析中` | 追踪完成，分析进行中 | 展开分析进度 |
| `📹 已分割` | 仅视频就绪 | 底栏打开追踪界面 |
| `—` | 该实验未开始 | 底栏打开分割/导入界面 |
| `❌ 失败` | 某步出错 | 展开错误详情，可重试 |

### 3.3 操作面板

底部 `QDockWidget`，内含 `QStackedWidget` 切换 5 种界面：

#### 3.3.1 分割面板

```
┌─ 分割 ───────────────────────────────────────────────┐
│ 源视频: [选择合并视频...]                             │
│ 目标: → WT-C1-1 / [OF_20260701 ▼]                    │
│ 模式: ○ 四分分割  ○ 掩膜截取                          │
│ 裁剪: 开头 [0]秒  结尾 [0]秒                         │
│                                              [开始]  │
└──────────────────────────────────────────────────────┘
```

分割完成后：
- 自动命名输出（`{原文件名}_{象限}.mp4`）
- 填充文件管理表格 → 用户可重命名/归类
- 应用后写入小鼠文件夹，更新 mouse.json

#### 3.3.2 追踪面板

```
┌─ 追踪 ───────────────────────────────────────────────┐
│ 将追踪 3 只鼠 × 实验 OF_20260701                     │
│                                                      │
│  WT-C1-1 ████████████████████ 100% ✅               │
│  WT-C1-2 ████████████████████ 100% ✅               │
│  KO-C1-1 ████████░░░░░░░░░░░░  67% ⏳               │
│                                                      │
│                               [暂停] [取消]          │
└──────────────────────────────────────────────────────┘
```

逐鼠处理，每个鼠完成后更新 mouse.json + 刷新表格状态格。

#### 3.3.3 分析面板

```
┌─ 分析 ───────────────────────────────────────────────┐
│ 将分析 3 只鼠 × 实验 OF_20260701                     │
│ 类型: [旷场 OF ▼]    时长: [5] 分钟                  │
│                                                      │
│  WT-C1-1 ████████████████████ 100% ✅               │
│  WT-C1-2 ⏳ 等待...                                  │
│  KO-C1-1 ⏳ 等待...                                  │
│                                                      │
│                               [暂停] [取消]          │
└──────────────────────────────────────────────────────┘
```

分析完成后重新聚合 indicator.csv。

#### 3.3.4 标定面板

```
┌─ 标定 ───────────────────────────────────────────────┐
│ 🐭 WT-C1-1 / OF_20260701                             │
│                                                      │
│ [标定界面 — 复用现有 OF/NOR/EPM/3CT 标定组件]        │
│                                                      │
│                                         [保存标定]   │
└──────────────────────────────────────────────────────┘
```

标定参数存入 `OF_20260701/calibration.json`，供后续分析读取。

#### 3.3.5 结果面板

```
┌─ 结果 ───────────────────────────────────────────────┐
│ 实验: [OF_20260701 ▼]                    [导出 CSV]  │
│                                                      │
│ 小鼠     │总距离│速度│中央时间│中央距离│...          │
│ WT-C1-1 │1150.8│3.2 │156.2  │ 234.5  │             │
│ WT-C1-2 │ 987.3│2.8 │142.1  │ 198.2  │             │
│ KO-C1-1 │   —  │ —  │  —    │   —    │ ← 未分析    │
│                                                      │
│ 基于 2/3 只已完成小鼠                                │
└──────────────────────────────────────────────────────┘
```

### 3.4 行展开（双击）

```
│  ☑│ KO-C1-1│C2│M│ KO  │ ⏳ 追踪 │ —       │
│   ├─ 🐭 metadata ────────────────────────────────── │
│   │  笼号: C2  性别: M  基因型: KO  处理: Drug      │
│   │  [编辑 metadata]                                │
│   │                                                 │
│   ├─ 📹 OF_20260701 ─────────────────────────────── │
│   │  video.mp4 (2.3MB)   tracking.csv (45KB)        │
│   │  background.png      calibration.json           │
│   │  📈 analyzed/                                    │
│   │    all.csv  sep.csv  route.png  heatmap.png     │
│   │                                                 │
│   └─ [+新建实验] [删除此鼠]                         │
```

### 3.5 文件管理（内嵌于分割完成后的弹窗）

分割完成后，操作面板中弹出文件管理子面板：

```
┌─ 分割完成: 4 个文件 ─────────────────────────────────┐
│ 源视频│象限│当前文件名  │新文件名│子目录  │           │
│ V1    │ 1  │V1_1      │WT-C1-1│OF_0701 │           │
│ V1    │ 2  │V1_2      │WT-C1-2│OF_0701 │           │
│ [自动识别] [按列归类:阶段▼][执行]                     │
│                                          [应用并关联]│
└──────────────────────────────────────────────────────┘
```

- [自动识别] → 模式检测对话框（PatternVerifyDialog，0.3.4 设计）
- "应用并关联" → 文件移入对应小鼠文件夹 + 更新 mouse.json

---

## 四、完整工作流

### 4.1 新建项目

```
1. App 启动 → [新建项目] / [打开项目]
2. 选择（或创建）项目文件夹
3. App 扫描文件夹 → 构建表格
4. [+添加鼠] → 输入 mouse_id → 创建文件夹 + mouse.json
```

### 4.2 标准流程（一次实验）

```
1. 表格勾选 4 只鼠
2. [分割] → 选合并视频 → 四分分割 → 文件管理 → 应用
   → 4 个视频分别写入各鼠的 OF_0701/
3. 表格状态更新: OF_0701 → "📹 已分割"
4. [追踪] → 底栏显示逐鼠进度 → 完成
   → 各鼠 OF_0701/tracking.csv + background.png
5. 表格状态更新: OF_0701 → "⏳ 待分析"
6. [标定] → 选 1 只鼠标定 → 保存
7. [分析] → 选类型 OF → 底栏逐鼠分析 → 完成
   → 各鼠 OF_0701/analyzed/*
8. 表格状态更新: OF_0701 → "✅ 完成"
9. 点击 [结果] → 查看汇总 indicator.csv
```

### 4.3 断点续跑

```
场景: 用户已有 WT-C1-1/OF_0701/video.mp4（从别处获取的视频）

1. 表格选中 WT-C1-1，OF_0701 列为 "—"
2. [导入视频] → 选文件 → 复制到 WT-C1-1/OF_0701/video.mp4
3. 状态: "📹 已分割"
4. 后续追踪/分析正常进行
```

### 4.4 追加新实验

```
场景: 项目已有 10 只鼠的 OF 数据，现在要做 NOR

1. 点击表头 [+实验] → 输入 "NOR_20260715" → 行为类型 "NOR"
2. 所有鼠行新增 NOR_20260715 列，初始状态 "—"
3. 勾选鼠 → [分割] → 选新视频 → 完成
```

---

## 五、项目文件架构

当前 v0.3.0.1 所有源码平铺在根目录。1.0.0 按 Python 包标准重组，分层清晰，依赖单向。

### 5.1 目标目录树

```
BehaviorApp/
├── main.py                           # 入口：from behavior_app.app import main; main()
├── requirements.txt
├── pyproject.toml                    # 打包配置
│
├── behavior_app/                     # 主包
│   ├── __init__.py
│   │
│   ├── app.py                        # QApplication + MainWindow 入口
│   │
│   ├── ui/                           # UI 层（依赖 PySide6）
│   │   ├── __init__.py
│   │   ├── main_window.py            # QMainWindow 骨架 + 工具栏 + 全局信号
│   │   ├── mouse_table.py            # MouseTableModel + 状态委托
│   │   ├── operation_panel.py        # QDockWidget 容器 + QStackedWidget 切换
│   │   ├── panels/                   # 操作面板子页面
│   │   │   ├── __init__.py
│   │   │   ├── split_panel.py        # 分割面板（源视频选择/模式/裁剪/开始）
│   │   │   ├── file_manager.py       # 文件管理子面板（重命名/归类表 + 模式识别）
│   │   │   ├── track_panel.py        # 追踪面板（逐鼠进度条）
│   │   │   ├── analyze_panel.py      # 分析面板（类型选择 + 逐鼠进度条）
│   │   │   ├── calibrate_panel.py    # 标定面板（嵌入标定子组件）
│   │   │   └── result_panel.py       # 结果面板（汇总表 + 导出CSV）
│   │   ├── dialogs/                  # 对话框
│   │   │   ├── __init__.py
│   │   │   ├── pattern_verify.py     # PatternVerifyDialog（0.3.4 设计）
│   │   │   ├── mouse_edit.py         # 编辑 metadata
│   │   │   └── import_old.py         # 旧项目导入向导
│   │   └── calibration/              # 标定子组件（从 main.py 拆出）
│   │       ├── __init__.py
│   │       ├── calib_base.py         # 标定基类（导航/绘制）
│   │       ├── calib_of.py
│   │       ├── calib_nor.py
│   │       ├── calib_epm.py
│   │       └── calib_3ct.py
│   │
│   ├── models/                       # 数据模型（纯 Python，无 Qt）
│   │   ├── __init__.py
│   │   ├── project.py                # Project — 项目路径/小鼠列表/实验类型
│   │   ├── mouse.py                  # Mouse — mouse_id/metadata/实验列表/状态
│   │   └── experiment.py             # Experiment — 类型/文件路径/处理状态
│   │
│   ├── core/                         # 核心逻辑（纯函数，无 Qt）
│   │   ├── __init__.py
│   │   ├── scanner.py                # ProjectScanner — 扫描重建 mouse.json
│   │   ├── aggregator.py             # IndicatorAggregator — 聚合结果
│   │   ├── splitter.py               # split_one_video + _quadrant_has_motion
│   │   ├── tracker.py                # track_one_mouse（从 common_utils 移入）
│   │   ├── metadata.py               # auto_detect_meta + detect_filename_pattern
│   │   └── file_utils.py             # find_file_recursive + trim_video 等
│   │
│   ├── workers/                      # QThread 子类
│   │   ├── __init__.py
│   │   ├── split_worker.py           # SplitWorker
│   │   ├── mask_split_worker.py      # MaskSplitWorker
│   │   ├── track_worker.py           # TrackWorker
│   │   └── batch_processor.py        # BatchProcessor（1.0.0 新增）
│   │
│   ├── plugins/                      # 分析插件（纯计算，无 Qt）
│   │   ├── __init__.py
│   │   ├── of_plugin.py              # OFAnalysisWorker + combine_of_results
│   │   ├── nor_plugin.py             # NORAnalysisWorker + combine_nor_results
│   │   ├── epm_plugin.py             # EPMAnalysisWorker + combine_epm_results
│   │   └── three_chamber_plugin.py   # ThreeChamberAnalysisWorker + combine_3ct_results
│   │
│   └── resources/                    # 静态资源
│       └── icons/
│
├── tests/                            # 测试
│   ├── __init__.py
│   ├── test_scanner.py
│   ├── test_splitter.py
│   ├── test_metadata.py
│   └── test_aggregator.py
│
└── doc/                              # 文档（不变）
    ├── prompt/
    ├── versions/
    └── versions_update_guide/
```

### 5.2 分层依赖规则

```
ui/ ──────────→ models/ ──────────→ core/
  │  (Qt许可)     │  (纯Python)      │  (纯Python)
  │               │                  │
  ├──────────────→ workers/ ←───────┤
  │               │  (QThread)       │
  │               │                  │
  └──────────────→ plugins/ ←───────┘
                   (纯计算)
```

- `core/` 和 `plugins/` **禁止** import `PySide6` 或 `ui/` 中的任何模块
- `workers/` 可以 import `PySide6.QtCore`（QThread），但**禁止** import `ui/`
- `models/` 纯 Python 数据类，被所有层 import
- `ui/` 可以 import 任何模块

### 5.3 旧代码映射

| 旧文件（平铺根目录） | 新位置（包结构） |
|---------------------|-----------------|
| `main.py`（UI部分） | `ui/main_window.py` + `ui/mouse_table.py` + `ui/panels/*.py` |
| `main.py`（标定逻辑） | `ui/calibration/calib_*.py` |
| `common_utils.py` | `core/splitter.py` + `core/tracker.py` + `core/metadata.py` + `core/file_utils.py` + `core/scanner.py` + `core/aggregator.py` |
| `common_workers.py` | `workers/split_worker.py` + `workers/mask_split_worker.py` + `workers/track_worker.py` |
| `of_plugin.py` | `plugins/of_plugin.py` |
| `nor_plugin.py` | `plugins/nor_plugin.py` |
| `epm_plugin.py` | `plugins/epm_plugin.py` |
| `three_chamber_plugin.py` | `plugins/three_chamber_plugin.py` |

### 5.4 入口文件

```python
# main.py（项目根目录，唯一顶层文件）
import sys
from behavior_app.app import main

if __name__ == "__main__":
    sys.exit(main())
```

```python
# behavior_app/app.py
from PySide6.QtWidgets import QApplication
from behavior_app.ui.main_window import MainWindow

def main():
    app = QApplication([])
    app.setApplicationName("BehaviorApp")
    window = MainWindow()
    window.show()
    return app.exec()
```

---

## 六、可复用的 0.3.x 设计组件

以下组件设计已在 0.3.x 指南中详细定义，1.0.0 直接复用：

| 组件 | 来源 | 说明 |
|------|------|------|
| `split_one_video(video_path, output_dir)` | 0.3.2 §6.1 | 返回 `(ids, outputs, skip_info)` |
| `SplitWorker(raw_dir, output_dir, trim_start, trim_end)` | 0.3.2 §6.2.1 | 遍历 raw_dir 所有视频，逐个调 split_one_video |
| `TrackWorker` — 子目录镜像输出 + calib_frames | 0.3.3 §6.2 | 输出 csv/bg 到子目录，同步背景帧 |
| `find_file_recursive(base_dir, filename)` | 0.3.3 §6.1.1 | 递归文件查找 |
| `auto_detect_meta(filename)` | 0.3.3 §6.1.2 | 静态正则识别（metadata 表填充用） |
| `detect_filename_pattern(filenames)` | 0.3.4 §6.1.1 | 动态模式检测 |
| `PatternVerifyDialog` | 0.3.4 §6.2.3 | 模式验证对话框 |
| 分析插件递归 glob 改造 | 0.3.3 §6.3 | OF/NOR/EPM/3CT 插件 CSV 扫描 |
| `_sync_3ct_sources()` | 0.3.3 §6.2.9 | 3CT 数据源自动填充 |

---

## 七、新增的公共模块

### 6.1 `common_utils.py` — 新增 `ProjectScanner`

```python
class ProjectScanner:
    """扫描项目文件夹，构建 mice 数据"""
    
    @staticmethod
    def scan(project_dir):
        """扫描项目目录，返回:
        {
            "mice": {
                "WT-C1-1": {
                    "path": "WT-C1-1",
                    "mouse_json": {...},       # 解析后的 mouse.json
                    "experiments": [           # 从文件夹结构检测
                        {"name": "OF_20260701", "type": "OF", ...}
                    ]
                }
            },
            "experiment_types": ["OF", "NOR", "3CT"]  # 所有实验中出现的类型
        }
        """
    
    @staticmethod
    def read_mouse_json(mouse_dir):
        """读取 mouse.json，不存在则返回默认结构"""
    
    @staticmethod
    def write_mouse_json(mouse_dir, data):
        """写入 mouse.json"""
    
    @staticmethod
    def add_experiment(mouse_dir, exp_name, exp_type):
        """为小鼠新增实验子文件夹 + 更新 mouse.json"""
```

### 6.2 `common_utils.py` — 新增 `IndicatorAggregator`

```python
class IndicatorAggregator:
    """从所有小鼠的 analyzed/ 结果聚合 indicator.csv"""
    
    @staticmethod
    def aggregate(project_dir, experiment_name):
        """
        扫描 project_dir 下每只鼠的 {experiment_name}/analyzed/*_all.csv
        聚合为 project_dir/indicator_{experiment_name}.csv
        """
```

---

## 八、main.py 重写范围

### 7.1 UI 组件清单

| 组件 | 类型 | 说明 |
|------|------|------|
| 主窗口 | `QMainWindow` | 取代 `QWidget` |
| 工具栏 | `QToolBar` | 项目路径、添加鼠、导入、批处理、过滤下拉 |
| 小鼠表格 | `QTableView` + 自定义 `QAbstractTableModel` | 核心视图 |
| 状态格委托 | `QStyledItemDelegate` | 渲染 ✅⏳❌— 状态格，含颜色 + 点击处理 |
| 行展开 | `QTableView.setIndexWidget` 或内嵌 `QTreeView` | 双击展开详情 |
| 操作面板 | `QDockWidget` 含 `QStackedWidget` | 底栏 5 页（分割/追踪/分析/标定/结果） |
| 分割页 | `QWidget` | 源视频选择 + 模式选择 + 裁剪 + 开始按钮 |
| 文件管理子页 | `QTableWidget` | 分割完成后内嵌的重命名/归类表（复用 0.3.2 设计） |
| 追踪页 | `QWidget` + 进度条 | 逐鼠追踪进度 |
| 分析页 | `QWidget` + 进度条 + 类型下拉 | 逐鼠分析进度 |
| 标定页 | 复用现有标定组件 | OF/NOR/EPM/3CT 标定 UI 嵌入 |
| 结果页 | `QTableWidget` | 汇总表格 + 导出按钮 |

### 7.2 自定义 TableModel

```python
class MouseTableModel(QAbstractTableModel):
    """
    列:
    - 固定列: checkbox, 名称, 笼号, 性别, 基因型, 处理
    - 动态列: 每个实验一个状态列
    
    数据源: ProjectScanner.scan() 的结果
    """
    
    def __init__(self, project_data):
        self._data = project_data
        self._mice = list(project_data["mice"].keys())
        self._experiments = project_data.get("experiment_types", [])
    
    def columnCount(self):
        return 6 + len(self._experiments)  # 固定6列 + 动态实验列
    
    def data(self, index, role):
        if role == Qt.DisplayRole:
            # 实验列：返回状态字符串
            ...
        elif role == Qt.DecorationRole:
            # 实验列：返回状态颜色图标
            ...
    
    def add_experiment(self, exp_name):
        """动态追加实验列"""
        self.beginInsertColumns(...)
        self._experiments.append(exp_name)
        self.endInsertColumns()
```

### 7.3 批处理流程

```python
class BatchProcessor(QObject):
    """管理批量处理的队列和进度"""
    
    progress = Signal(str, int, int)  # mouse_id, current, total
    finished = Signal()
    
    def run_split(self, mice, raw_video, experiment):
        """对选中的鼠，从一个合并视频中分割"""
    
    def run_track(self, mice, experiment):
        """逐鼠追踪"""
    
    def run_analyze(self, mice, experiment, behavior_type):
        """逐鼠分析"""
```

---

## 九、向后兼容与迁移

### 8.1 旧项目导入

提供"导入旧项目"功能：

```
[导入旧项目] → 选择旧的 out_dir（含 split/tracked/analyzed 结构）
→ App 解析：
  1. 扫描 split/ 下所有视频 → 识别 mouse_id
  2. 扫描 tracked/csv/ → 匹配 tracking 数据
  3. 扫描 analyzed/ → 匹配分析结果
  4. 读取 mice_metadata.csv
→ 重组为新结构：
  为每个 mouse_id 创建文件夹
  将文件复制到对应位置
  生成 mouse.json
```

### 8.2 降级策略

如果导入失败，保留原目录不动，在原位创建一个 `1.0.0_migration.log` 记录失败原因。

### 8.3 同时运行

1.0.0 安装后不覆盖旧版。用户可并行使用两个版本。旧版继续访问旧的平铺目录，新版访问新的项目目录。

---

## 十、技术约束

| 类别 | 技术 | 备注 |
|------|------|------|
| GUI | PySide6 (Qt6) | QMainWindow + QTableView + QDockWidget |
| 视频 | OpenCV 4.8+ | 不变 |
| 数据 | pandas / numpy / scipy | 不变 |
| 打包 | PyInstaller | 不变 |
| 文件系统 | 原生 os/shutil/glob | 扫描 + 读写 |

**现有 Worker 和 Plugin 不使用 PySide6，不需要任何修改。**

---

## 十一、实施步骤

### 阶段一：项目骨架 + 数据层

| 步 | 文件 | 操作 | 行数 |
|----|------|------|------|
| 1 | `behavior_app/__init__.py` | 空包初始化 | 1 |
| 2 | `behavior_app/app.py` | QApplication + MainWindow 入口 | ~10 |
| 3 | `main.py` | 根入口文件（一行 import） | 3 |
| 4 | `pyproject.toml` | 打包配置 | ~10 |
| 5 | `behavior_app/models/` | `project.py` + `mouse.py` + `experiment.py` 数据类 | ~80 |
| 6 | `behavior_app/core/scanner.py` | ProjectScanner — 扫描项目文件夹 | ~100 |
| 7 | `behavior_app/core/aggregator.py` | IndicatorAggregator | ~40 |
| 8 | `behavior_app/core/splitter.py` | split_one_video（从 common_utils 移入+重写） | ~65 |
| 9 | `behavior_app/core/tracker.py` | track_one_mouse（从 common_utils 移入） | ~50 |
| 10 | `behavior_app/core/metadata.py` | auto_detect_meta + detect_filename_pattern + extract_by_pattern | ~120 |
| 11 | `behavior_app/core/file_utils.py` | find_file_recursive + trim_video + parse_filename | ~40 |

### 阶段二：Worker 层

| 步 | 文件 | 操作 | 行数 |
|----|------|------|------|
| 12 | `behavior_app/workers/split_worker.py` | SplitWorker（从 common_workers 移入） | ~30 |
| 13 | `behavior_app/workers/mask_split_worker.py` | MaskSplitWorker（移入） | ~40 |
| 14 | `behavior_app/workers/track_worker.py` | TrackWorker — 子目录镜像 + calib_frames（移入+改造） | ~50 |
| 15 | `behavior_app/workers/batch_processor.py` | BatchProcessor — 批处理编排 | ~60 |

### 阶段三：插件适配

| 步 | 文件 | 操作 | 行数 |
|----|------|------|------|
| 16 | `behavior_app/plugins/of_plugin.py` | CSV glob recursive + bg recursive find（移入+改造） | ~5 |
| 17 | `behavior_app/plugins/nor_plugin.py` | 同上 | ~6 |
| 18 | `behavior_app/plugins/epm_plugin.py` | 同上 | ~5 |
| 19 | `behavior_app/plugins/three_chamber_plugin.py` | CSV glob recursive（移入+改造） | ~5 |

### 阶段四：UI 层（全新）

| 步 | 文件 | 操作 | 行数 |
|----|------|------|------|
| 20 | `behavior_app/ui/main_window.py` | QMainWindow + 工具栏 + 信号连接 | ~80 |
| 21 | `behavior_app/ui/mouse_table.py` | MouseTableModel + 状态委托 | ~120 |
| 22 | `behavior_app/ui/operation_panel.py` | QDockWidget + QStackedWidget | ~30 |
| 23 | `behavior_app/ui/panels/split_panel.py` | 分割面板 | ~50 |
| 24 | `behavior_app/ui/panels/file_manager.py` | 文件管理子面板 + 模式识别集成 | ~90 |
| 25 | `behavior_app/ui/panels/track_panel.py` | 追踪面板 | ~50 |
| 26 | `behavior_app/ui/panels/analyze_panel.py` | 分析面板 | ~50 |
| 27 | `behavior_app/ui/panels/calibrate_panel.py` | 标定面板 | ~40 |
| 28 | `behavior_app/ui/panels/result_panel.py` | 结果面板 | ~50 |
| 29 | `behavior_app/ui/dialogs/pattern_verify.py` | PatternVerifyDialog | ~60 |
| 30 | `behavior_app/ui/dialogs/mouse_edit.py` | 编辑 metadata 对话框 | ~30 |
| 31 | `behavior_app/ui/dialogs/import_old.py` | 旧项目导入向导 | ~80 |
| 32 | `behavior_app/ui/calibration/` | 5 个标定文件（从 main.py 拆出） | ~200 |

### 阶段五：测试

| 步 | 文件 | 操作 | 行数 |
|----|------|------|------|
| 33 | `tests/test_scanner.py` | ProjectScanner 测试 | ~30 |
| 34 | `tests/test_splitter.py` | split_one_video 测试 | ~20 |
| 35 | `tests/test_metadata.py` | 模式识别测试 | ~30 |
| 36 | `tests/test_aggregator.py` | 聚合测试 | ~20 |

### 总览

| 层 | 文件数 | 预估行数 |
|----|--------|---------|
| 骨架 + 数据层 | ~12 | ~520 |
| Worker 层 | 4 | ~180 |
| 插件适配 | 4 | ~21 |
| UI 层 | 13 | ~930 |
| 测试 | 4 | ~100 |
| **合计** | **~37** | **~1751** |

**⚠️ 跨 4+ 文件、远超 300 行，强制建议启用测试 Agent。建议分阶段实施，每阶段验证后再进入下一阶段。**

---

## 十二、风险与缓解

| 风险 | 缓解 |
|------|------|
| main.py 重写量极大（~790 行） | 分阶段实施：先数据层+Worker层验证，再上 UI |
| 表格模型复杂（动态列 + 状态委托） | 先写最小可用版（固定列），再迭代动态列 |
| 旧项目导入可能失败 | 导入过程中原文件不动，只复制，失败可重试 |
| 批处理逐鼠可能比原来慢 | 追踪/分析本身是主要耗时，逐鼠切换开销可忽略 |
| 文件系统操作并发安全 | 批处理逐鼠串行，不引入文件系统并发 |

---

*本指南由 AI 助手（产品经理/架构师）编写，交付开发 Agent 执行实现。*

*所有 0.3.x 更新指南（VERSION_0.3.2 ~ VERSION_0.3.4）在本指南生效后仅作设计历史保留，不再单独实施。*
