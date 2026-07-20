# 项目版本报告 v0.1.0

> **项目名称**: 动物行为学分析平台 (Animal Behavior Analysis Platform)
> **版本号**: 0.1.0
> **报告日期**: 2026-07-20
> **运行环境**: Python 3.10+ / Windows / PySide6

---

## 一、项目概述

本平台是一套面向动物行为学实验的桌面端视频分析工具，支持**旷场实验 (OF)**、**新物体识别 (NOR)**、**十字高架迷宫 (EPM)** 三种经典行为学范式的全流程自动化分析。

核心工作流：**原始视频 → 视频分割（分笼/掩膜裁剪）→ 小鼠追踪（背景差分）→ 区域标定（手工/自动）→ 行为学指标计算 → 可视化输出**

---

## 二、技术栈

| 类别 | 技术 | 用途 |
|------|------|------|
| GUI 框架 | PySide6 (Qt6) | 桌面端图形界面 |
| 视频处理 | OpenCV 4.8+ | 视频读写、背景差分追踪、掩膜处理 |
| 数据处理 | pandas 2.0+, numpy 1.24+ | CSV数据处理、统计计算 |
| 科学计算 | scipy 1.10+ | 高斯滤波、层次聚类 |
| 几何计算 | shapely 2.0+ | EPM 多边形区域判定 |
| 可视化 | matplotlib 3.7+ | 图表输出（声明依赖，实际目前主要用 OpenCV 绑图） |
| 打包部署 | PyInstaller | 单文件 EXE 打包 |

---

## 三、架构总览

```
BehaviorApp/
├── main.py                 # [核心] 主窗口 + 三标签页 + 掩膜绘制对话框 + MovableRect
├── common_utils.py         # [公共] 图像I/O(中文路径)、文件名解析、视频分割/裁剪/追踪
├── common_workers.py       # [公共] 后台工作线程：SplitWorker / MaskSplitWorker / TrackWorker
├── of_plugin.py            # [OF插件] 旷场分析核心 + OFAnalysisWorker + OFPlugin(遗留)
├── nor_plugin.py           # [NOR插件] 新物体识别分析 + NORAnalysisWorker + 自动检测 + NORPlugin(遗留)
├── epm_plugin.py           # [EPM插件] 十字高架分析 + EPMAnalysisWorker + 掩膜生成 + EPMPlugin(遗留)
├── requirements.txt        # Python依赖清单
├── run.bat                 # 一键启动脚本（自动安装依赖）
├── build_exe.bat           # PyInstaller 打包脚本
└── doc/
    └── VERSION_0.1.0.md    # [本文件] 版本报告
```

### 3.1 模块依赖关系

```
main.py (BehaviorApp)
  ├── common_workers.py  ← common_utils.py
  │     ├── SplitWorker        (四分分割模式)
  │     ├── MaskSplitWorker    (掩膜截取模式)
  │     └── TrackWorker        (背景差分追踪)
  ├── of_plugin.py       ← common_utils.py
  │     └── OFAnalysisWorker   (旷场指标计算 + 绘图)
  ├── nor_plugin.py      ← common_utils.py
  │     └── NORAnalysisWorker  (NOR指标计算 + DI/PI + 绘图)
  └── epm_plugin.py      ← common_utils.py + shapely
        └── EPMAnalysisWorker  (EPM开闭臂分类 + 绘图)
```

### 3.2 用户界面架构

```
BehaviorApp (QMainWindow)
  ├── QTabWidget
  │   ├── Tab 1: "视频分割"
  │   │   ├── 路径设置 (Raw视频目录 / 输出目录)
  │   │   ├── 分割模式选择 (四分分割 / 掩膜截取)
  │   │   ├── MaskDrawDialog (掩膜绘制：矩形/圆形/多边形)
  │   │   ├── 时间裁剪设置 (截去开头/结尾)
  │   │   └── 分割进度
  │   ├── Tab 2: "追踪"
  │   │   ├── 分割状态显示
  │   │   ├── 追踪设置 + 进度
  │   │   ├── 加载已分割视频入口
  │   │   └── 小鼠信息表 (可编辑元数据, CSV导入/导出)
  │   └── Tab 3: "参数配置与分析"
  │       ├── 行为学类型选择 (OF / NOR / EPM)
  │       ├── 加载已有数据入口
  │       ├── 标定导航 (上一只/下一只)
  │       ├── 区域标定操作按钮 (动态切换)
  │       │   ├── OF: 画旷场矩形 + 自动检测 + 比例尺
  │       │   ├── NOR: 标记旧/新物体 + Arena矩形 + 比例尺
  │       │   └── EPM: 画开臂/闭臂框 + 删除 + 比例尺
  │       ├── MovableRect 图形编辑器 (拖拽/缩放/方向键微调)
  │       ├── 数值微调面板 (X1,Y1,X2,Y2)
  │       ├── 保存/应用全部标定
  │       └── 分析运行 + 进度 + 结果汇总
  └── MaskDrawDialog (QDialog, Tab1 掩膜绘制)
       └── QGraphicsView + 鼠标交互 (矩形/圆形/多边形)
```

---

## 四、功能清单

### 4.1 视频分割 (Tab 1)

| 功能 | 状态 | 说明 |
|------|------|------|
| 四分分割 | ✅ 完成 | 将四合一画面均分为 4 个独立视频 |
| 掩膜截取（矩形） | ✅ 完成 | 手绘矩形框选区域裁剪 |
| 掩膜截取（圆形） | ✅ 完成 | 手绘圆形区域裁剪，区域外填黑 |
| 掩膜截取（多边形） | ✅ 完成 | 手绘多边形区域裁剪，区域外填黑 |
| 时间裁剪 | ✅ 完成 | 支持截去视频开头/结尾 |
| CV 命名解析 | ✅ 完成 | 自动解析 Group_Range_old/new_OF 格式文件名 |

### 4.2 小鼠追踪 (Tab 2)

| 功能 | 状态 | 说明 |
|------|------|------|
| 背景差分追踪 | ✅ 完成 | 随机采样 100 帧取均值作背景，逐帧差分找轮廓质心 |
| 掩膜限定追踪 | ✅ 完成 | 非矩形形状区域外噪点排除 |
| CSV 坐标输出 | ✅ 完成 | Frame / X / Y |
| 背景图生成 | ✅ 完成 | 保存为 PNG 供标定使用 |
| 元数据管理 | ✅ 完成 | 小鼠信息表，支持双向 CSV 导入/导出，动态增删列 |
| 跳步加载 | ✅ 完成 | 支持加载已分割视频直接追踪 |

### 4.3 区域标定 (Tab 3)

| 功能 | 状态 | 说明 |
|------|------|------|
| 逐只标定导航 | ✅ 完成 | 上一只/下一只切换，自动保存 |
| 可拖拽矩形编辑 | ✅ 完成 | 支持拖拽移动、四角缩放、方向键微移、Shift 大步 |
| 数值微调面板 | ✅ 完成 | X1/Y1/X2/Y2 SpinBox 精确调节 |
| 自动检测 Arena (OF) | ✅ 完成 | 基于轨迹 1%-99% 分位数自动推算 |
| 自动检测物体 (NOR) | ✅ 完成 | HoughCircles + 自适应阈值轮廓双重策略 |
| NOR 模型训练 | ✅ 完成 | 从多只标定聚合均值/标准差，预测新鼠物体位置 |
| 比例尺校准 | ✅ 完成 | 两点测距换算 pixel/cm |
| 保存/加载标定 | ✅ 完成 | JSON 持久化，分类存储 (of_calibrations/ calibrations/ epm_calibrations) |
| 应用到全部 | ✅ 完成 | 快速复制当前标定至所有小鼠 |
| EPM 十字掩膜生成 | ✅ 完成 | 标定保存时自动生成追踪掩膜 |

### 4.4 行为学分析 (Tab 3)

| 范式 | 核心指标 | 输出 | 状态 |
|------|----------|------|------|
| **OF 旷场** | 总距离、速度、运动速度、不动时间、中心时间/距离/进入次数、外周时间 | _all.csv, _sep.csv, indicator.csv, 轨迹图, 热力图 | ✅ |
| **NOR 新物体识别** | DI (辨别指数)、PI (偏好指数)、新旧物体探索时间/距离、总探索时间、质控标记 | _all.csv, _sep.csv, indicator.csv, DI表, 轨迹图, 热力图 | ✅ |
| **EPM 十字高架** | 开臂时间/进入次数/时间百分比、闭臂时间/进入次数、中心区时间、总距离、速度 | _all.csv, _sep.csv, indicator.csv, 轨迹图, 热力图 | ✅ |

---

## 五、关键设计决策

### 5.1 架构演进

当前代码处于 **v1 → v2 重构过渡期**：

- **v1 (遗留)**: 每种行为学范式使用独立 Plugin 类 (`OFPlugin`, `NORPlugin`, `EPMPlugin`)，各自构建独立的 Tab2 (标定) 和 Tab3 (分析) 界面。代码分散，UI 重复。
- **v2 (当前)**: 已将三种范式的 UI 统一整合到 `main.py` 的单一 `BehaviorApp` 类中，通过 `combo_type` 下拉框动态切换操作面板。**Plugin 类代码保留但基本不再使用**，仅分析 Worker 线程 (`OFAnalysisWorker` 等) 仍从 plugin 文件导入。

### 5.2 已知问题

1. **代码重复**: `MovableRect` 类在 `main.py`, `of_plugin.py`, `nor_plugin.py`, `epm_plugin.py` 中各有独立副本，功能高度相似但细节有差异（如颜色设置方式不同）。
2. **遗留代码**: `OFPlugin`, `NORPlugin`, `EPMPlugin` 类的方法（如 `build_calibration_tab`, `build_analysis_tab` 等）保留了完整的旧版 UI 逻辑，但 v2 已不再调用。建议后续版本清理。
3. **路径管理分散**: `raw_dir`, `out_dir`, `split_dir`, `bg_dir`, `csv_dir`, `analyzed_dir` 等多个路径变量分散在各处，缺乏统一的路径管理器。
4. **中文路径**: 已通过 `imread_cn`/`imwrite_cn` 解决 OpenCV 中文路径问题，但 `cv2.VideoCapture` / `cv2.VideoWriter` 等 API 的中文路径兼容性尚未覆盖。

---

## 六、部署与运行

### 6.1 开发环境启动

```batch
run.bat
```
- 自动检查 Python 版本
- 自动执行 `pip install -r requirements.txt`
- 启动 `python main.py`

### 6.2 打包为 EXE

```batch
build_exe.bat
```
- 使用 PyInstaller 单文件打包 (`--onefile --windowed`)
- 输出: `dist/BehaviorApp.exe`

### 6.3 依赖清单

| 包名 | 最低版本 |
|------|----------|
| PySide6 | 6.5 |
| pandas | 2.0 |
| numpy | 1.24 |
| matplotlib | 3.7 |
| scipy | 1.10 |
| opencv-python | 4.8 |
| shapely | 2.0 |

---

## 七、未来规划

| 优先级 | 规划内容 | 目标版本 |
|--------|----------|----------|
| 高 | 清理遗留 Plugin 类重复代码，统一 MovableRect | 0.2.0 |
| 高 | 抽象 PathManager 统一管理所有 I/O 路径 | 0.2.0 |
| 高 | 解决视频 API 中文路径兼容性 | 0.2.0 |
| 中 | 添加 Y 迷宫、水迷宫等新范式支持 | 0.3.0 |
| 中 | 统计检验模块（t-test, ANOVA 自动报告） | 0.3.0 |
| 中 | 批量数据导入（Excel 实验记录表） | 0.4.0 |
| 低 | matplotlib 交互式图表替代 OpenCV 绑图 | 0.5.0 |
| 低 | 国际化 (i18n) 支持 | 1.0.0 |
| 低 | 用户配置持久化 (QSettings) | 1.0.0 |

---

## 八、代码统计

| 文件 | 行数 | 职责 |
|------|------|------|
| `main.py` | 1657 | 主窗口 + 三标签页 + 掩膜对话框 |
| `common_utils.py` | 362 | 图像IO、文件名解析、视频裁剪/追踪核心 |
| `common_workers.py` | 186 | 后台工作线程 |
| `of_plugin.py` | 890 | 旷场分析 + 遗留UI |
| `nor_plugin.py` | 1574 | NOR分析 + 自动检测 + 模型训练 + 遗留UI |
| `epm_plugin.py` | 1065 | EPM分析 + 掩膜生成 + 遗留UI |
| **总计** | **~5700** | |

---

*本文档随项目迭代持续更新。版本号规则：主版本号.次版本号.修订号 (Semantic Versioning 2.0)*
