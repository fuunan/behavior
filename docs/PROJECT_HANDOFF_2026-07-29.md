# MouseTrack / BehaviorApp 项目总交接文档

更新时间：2026-07-29  
实际开发目录：`D:\app\BehaviorApp`  
当前产品名：前端暂定 `MouseTrack`，Python 包、API 和部分桌面文案仍为 `BehaviorApp`  
适用对象：接手本项目的其他 AI、开发者或后续新对话

> 本文是截至 2026-07-29 的最高优先级交接材料。  
> `docs/CURRENT_REAL_ANALYSIS_HANDOFF.md` 是 2026-07-26 的历史快照，其中“服务未运行、
> 项目 22 尚未建立”等内容已经失效。

## 1. 一页结论

项目已经不是原型，而是一个可以启动、可以操作五种行为学范式、具备真实数据和
自动化测试的单机工作站。主链路为：

`Raw 素材库 → 视频预处理 → 分配到逐鼠实验记录 → 标定 → 追踪与分析 → 轨迹预览/修正 → 结果 → 统计绘图与导出`

截至交接时：

- 正式项目 ID 22 已包含 17 只小鼠及五种范式的逐鼠实验记录。
- OF、NOR、EPM、3CT 均已有 17 只小鼠的持久化分析结果。
- Barnes 的 17 条正式任务全部失败，统一错误为：
  `'dict' object has no attribute 'empty'`。
- 正式批次 1 状态为 `completed`，但“批次完成”只表示队列结束，不代表每条任务成功。
- GPU 路径实际使用 CuPy 前景处理，任务记录中显示 `cuda_cupy`；尚不是完整的
  OpenCV CUDA/NVDEC/NVENC 实现。
- 绘图数据集已改为随“小鼠管理中的统计就绪规则”动态更新，代码和测试已完成，
  但当前 8000 端口上的 Python 进程启动早于这次改动，需要重启后才会加载新后端。
- 自动化测试当前通过：`176 passed`；浏览器端到端测试：`5 passed`。

下一位接手者最优先应处理：

1. 重启当前服务，使动态绘图后端生效；
2. 在 UI 手工验证一个现有数据集随小鼠结果修订自动更新；
3. 修复 Barnes 的 `dict.empty` 类型错误并先用 1 只鼠打通；
4. 再继续解决 EPM/3CT 的真实轨迹质量，而不是继续扩张功能面。

## 2. 不可违反的产品决策

修改预处理、范式、分析或绘图前，必须先读：

- `AGENTS.md`
- `docs/PRODUCT_REQUIREMENTS_BASELINE_V2_3.md`
- `docs/MODULE_DEVELOPMENT_CONTRACT.md`

已经由用户确认的核心决策如下。

### 2.1 单机优先

- 当前面向独立研究人员；
- 单机模式不需要登录，数据不上传；
- 云端协作、在线实时分析和闭环控制属于后续阶段；
- 当前交付标准仍是单机端到端可用。

### 2.2 小鼠是归档主轴

项目只是研究容器，正式业务归档顺序为：

`项目 → 小鼠 → 逐鼠实验记录 → 输入槽位/视频 → 分析修订 → 统计就绪结果`

不能恢复成“先建立固定成员实验批次，再给每只鼠分配”的旧逻辑。

### 2.3 预处理与实验语义分离

- 预处理是独立工作台，相当于把 Raw 变成可辨认的技术子单元；
- 预处理时不要求选择项目；
- 不允许仅凭文件名自动写入小鼠、阶段、训练日或轮次；
- 用户在分配阶段确认：
  `小鼠 → 已有/当场新建实验记录 → 输入槽位 → 日/轮次（如有）`；
- Raw 采集规则可以生成自动分配草稿，但正式写入仍需用户确认。

### 2.4 绘图数据集动态更新

最新冻结规则覆盖旧文档中的“不可变快照”：

- 小鼠管理负责确认多次实验如何进入统计：
  指定一次、最近一次、均值、中位数、去最高最低、全部场次等；
- 统计绘图只选“实验类型 → 项目 → 小鼠”，不再次决定重复实验处理；
- 已有数据集随小鼠管理规则和所纳入记录的最新分析修订动态更新；
- 数据集 ID 和绘图项目保持不变；
- 每次渲染产物仍固定保存内容哈希、同步版本、来源分析 ID、绘图配方和时间，
  以保证论文图可追溯。

### 2.5 人工复核是非阻塞轨迹预览

- 分析成功后立即持久化结果，不应因人工页面阻塞 Agent、批量分析或绘图；
- 该页面主要用于播放轨迹、调速、定位断轨/跳点和人工修正难例；
- 用户发现明显问题后自行调整参数重跑；
- 轨迹修正必须生成新分析修订并留下审计，不得悄悄覆盖原结果；
- 后续可把修正数据沉淀为训练集。

## 3. 实际运行环境与入口

### 3.1 当前进程

交接盘点时：

- API 地址：`http://127.0.0.1:8000`
- 健康检查：正常
- 进程 PID：`38380`
- 命令：
  `C:\anaconda\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`
- 启动时间：2026-07-28 20:38:51
- 正式批次 1：已结束，没有正在运行的视频任务。

该进程早于 2026-07-28 晚间的动态绘图后端改动，重启前后端仍运行旧代码。
`web/dist` 已重新构建，静态前端文件已经是新版本。

### 3.2 推荐启动方式

桌面版：

```powershell
Set-Location D:\app\BehaviorApp
.\run.bat
```

或：

```powershell
Set-Location D:\app\BehaviorApp
python main.py
```

开发 API：

```powershell
Set-Location D:\app\BehaviorApp
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

开发前端：

```powershell
Set-Location D:\app\BehaviorApp\web
npm install
npm run dev
```

### 3.3 环境配置

当前 `.env`：

```text
COMPUTE_BACKEND=cuda_opencv
GPU_WORKER_ENABLED=true
```

可用策略：

- `auto`：优先 GPU，失败时允许 CPU；
- `cpu_opencv`：强制 CPU；
- `cuda_opencv`：要求 GPU。

注意：配置名仍叫 `cuda_opencv`，但当前正式任务记录的实际后端是 `cuda_cupy`。

GPU 检查：

```powershell
python scripts/verify_gpu_runtime.py
```

GPU 安装辅助：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install_gpu_windows.ps1
```

## 4. 项目结构

```text
D:\app\BehaviorApp
├─ backend/
│  ├─ app/
│  │  ├─ analysis/          五范式指标分析与通用跳点质控
│  │  ├─ api/v1/            REST、统一工作流、批量、绘图、Agent/MCP
│  │  ├─ models/            SQLAlchemy 领域模型
│  │  ├─ paradigms/         五范式能力注册表、输入槽位和推荐参数
│  │  ├─ pipeline/          视频切割、追踪、GPU 操作、可视化
│  │  ├─ plotting/          BioPlot 适配器和指标目录
│  │  ├─ services/          领域服务
│  │  ├─ storage/           本地文件存储
│  │  └─ worker/            Celery 兼容层
│  ├─ migrations/           数据库迁移
│  └─ tests/                后端 API、服务、分析、追踪测试
├─ web/
│  ├─ src/
│  │  ├─ api/               TypeScript API 客户端
│  │  ├─ components/        标定、掩膜、时间轴、轨迹播放器
│  │  ├─ pages/             正式业务页面
│  │  └─ stores/            本地状态
│  ├─ e2e/                  Playwright 端到端测试
│  ├─ public/               MouseTrack logo
│  └─ dist/                 FastAPI 实际托管的构建产物
├─ desktop/                 PySide6 + Qt WebEngine 单机壳
├─ bioplot/                 绘图内核，正式 UI 不直接使用其 PySide 界面
├─ sdk/                     Python SDK
├─ scripts/                 CLI、迁移、真实分析、GPU 与诊断脚本
├─ data/
│  ├─ behaviorapp.db        当前 SQLite 数据库
│  ├─ files/                预处理、轨迹、图像、绘图等派生产物
│  ├─ backups/              数据库备份
│  └─ *.json/*.jpg/*.log    真实调参和诊断残留
├─ raw/
│  ├─ originals/            随项目迁移的 Raw 原片区
│  └─ trash/                可恢复删除区
├─ docs/                    产品基线、模块契约、设计和交接
├─ deploy/                  后续服务器版部署配置
├─ legacy/                  旧代码和原型，不参与正式构建
├─ run.bat                  Windows 桌面启动
├─ main.py                  桌面入口
└─ pyproject.toml           Python 包和依赖
```

### 4.1 后端关键文件

| 文件 | 作用 |
|---|---|
| `backend/app/main.py` | FastAPI、生命周期、数据库兼容升级、托管 `web/dist` |
| `backend/app/paradigms/registry.py` | 五范式输入槽位、标定、追踪默认值和指标的权威来源 |
| `backend/app/api/v1/workflows.py` | OF/NOR/EPM/3CT 统一分析工作流 |
| `backend/app/api/v1/barnes.py` | Barnes 专用工作流兼容入口 |
| `backend/app/api/v1/preprocessing.py` | Raw、预处理、分配、采集记录 |
| `backend/app/api/v1/analysis_batches.py` | 持久化批量计划与本地调度 |
| `backend/app/api/v1/plotting.py` | 数据集、绘图项目、渲染与导出 |
| `backend/app/api/v1/agent.py` | MCP JSON-RPC 和 Agent 工具 |
| `backend/app/pipeline/tracker.py` | CPU/CuPy 追踪主实现和连续身份约束 |
| `backend/app/pipeline/gpu_ops.py` | GPU 能力和 CuPy 图像操作 |
| `backend/app/analysis/*.py` | 五范式指标计算 |
| `backend/app/analysis/tracking_qc.py` | 通用跳点/断轨质控 |
| `backend/app/services/result_curation_service.py` | 小鼠重复实验的统计就绪规则 |
| `backend/app/services/plotting_service.py` | 动态数据集、绘图与产物 |

### 4.2 前端页面

| 页面 | 作用 |
|---|---|
| `DashboardPage.tsx` | 项目入口 |
| `ColonyPage.tsx` | 小鼠管理、实验数据库、重复实验整理 |
| `PreprocessingPage.tsx` | Raw、预处理、预览和分配 |
| `ExperimentWorkspacePage.tsx` | OF/NOR/EPM/3CT 统一五步工作区 |
| `BarnesWorkflowPage.tsx` | Barnes 训练/测试专用页面 |
| `BatchAnalysisPage.tsx` | 批量分析计划和任务状态 |
| `PlottingHubPage.tsx` | 实验类型→项目→筛选小鼠→创建数据集 |
| `PlottingStudioPage.tsx` | 发表级图形、自动更新与导出 |
| `CalibrationEditor.tsx` | 区域和标尺图形化标定 |
| `MaskEditor.tsx` | 预处理活动区域掩膜 |
| `PreprocessTimeline.tsx` | 长视频切点、时间段预览 |
| `TrajectoryReviewPlayer.tsx` | 轨迹播放、速度控制、异常点和人工修正 |

`web/src/App.tsx` 使用持久挂载的模块路由，切换小鼠管理、预处理、批量和绘图时
保留各模块页面状态。`AppLayout.tsx` 还会在 `sessionStorage` 保存各模块最后路径。

## 5. 核心数据模型与信息流

### 5.1 Raw 和预处理

```text
RawRecording
  └─ PreprocessRun + PreprocessRecipe
       └─ PreprocessOutput
            ├─ AssetAssignment
            └─ ObservationUnit
```

- `RawRecording` 保存 Raw 素材相对键、校验值、媒体信息和标签；
- `PreprocessOutput` 是可分配的技术子单元，可为虚拟片段；
- `RawAcquisition` 保存用户确认的采集说明和自动分配草稿规则；
- 原片位于 `raw/originals`，数据库使用 `storage_key`，不得长期依赖外部绝对路径。

### 5.2 小鼠、实验和分析

```text
Project
  └─ Mouse
       └─ ExperimentMouse（逐鼠实验记录）
            ├─ ObservationUnit（输入槽位）
            ├─ AnalysisResult revision 1..n
            └─ MouseParadigmResultProfile（统计就绪规则）
```

`Experiment` 仍是内部执行和兼容容器；用户归档主轴是 `ExperimentMouse`。

`AnalysisResult` 每次重跑创建新 `analysis_revision`，保存实际消费的
`observation_unit_ids`，不得覆盖旧修订。

### 5.3 批量处理

```text
AnalysisBatch
  └─ AnalysisJob × N
       └─ 逐鼠实验记录
```

当前 `analysis_batches.py` 的产品级队列已经持久化到 SQLite，但 `_run_batch` 内部仍按
任务顺序逐条执行。曾用 `scripts/run_parallel_batch_lane.py` 开额外并行 lane，
还没有真正的动态 CPU/GPU 资源调度器。

### 5.4 动态绘图

```text
MouseParadigmResultProfile
  → ResultDataset（动态物化）
  → PlotProject（可编辑配方）
  → FigureArtifact（一次确定的图、CSV、配方、统计报告）
```

读取动态数据集或渲染时会重新解析小鼠管理规则。若内容变化：

- 数据集 ID 不变；
- `rows`、`source_analysis_ids` 更新；
- `content_hash` 和 `sync_revision` 更新；
- 已有绘图工作区检测哈希差异后自动重绘；
- 每个图件 metadata 保存当时的数据集来源。

旧的自由记录数据集 API 仍保留固定数据集行为，仅用于兼容。

## 6. 五种范式契约和当前状态

| 范式 | 输入槽位 | 当前正式结果 | 当前主要问题 |
|---|---|---:|---|
| OF 旷场 | `test` | 17/17 | 基本贯通；仍需抽查轨迹质量和尺度 |
| NOR 新物体 | `test`，熟悉阶段可选 | 17/17 | 基本贯通；需继续确认物体接近定义与鼻点能力 |
| EPM 十字高架 | `test` | 17/17，多修订 | 中心交叉区已修复，但真实视频仍可能断轨/跳点 |
| 3CT 三箱 | `phase1/phase2/phase3` | 17/17，多修订 | 刺激鼠误追踪、笼上攀爬、难例轨迹和社交侧仍需抽查 |
| Barnes | `training` 多日多轮，`probe` 可选 | 0/17 | 批量分析统一类型错误，当前最高优先级缺陷 |

### 6.1 装置尺寸

用户提供的真实装置尺寸：

- OF 内径：`40 × 40 × 30 cm`
- 三箱内径：`40 × 60 × 22 cm`
- NOR/埋珠使用的单格箱内径：`20 × 20 × 30 cm`
- Barnes 直径：`100 cm`，高约 `89 cm`
- EPM 内臂：`67.2 cm`，外臂：`67.5 cm`，高约 `63 cm`
- 隔音箱单个内径：`43 × 75 × 65 cm`
- 隔音箱整体：`143 × 177 × 49 cm`

### 6.2 三箱社交侧规则

用户最终确认：

- 视频标为 `out`：子视频在整体视频左边→社交侧为左；右边→社交侧为右；
- 视频标为 `in`：与上述相反；
- 示例 `1H-2W-3H-out`：
  `1H 左上→右侧，2W 右上→左侧，3H 左下→左侧`。

社交侧只改变 phase2/phase3 指标重算，不要求重新追踪，因此应允许在结果页修改。

### 6.3 Barnes 科研规则

- 每只鼠一个完整文件夹；
- 从第一次训练轮次到测试结束共同组成一次完整实验记录，跨天不拆分；
- `pre` 阶段不参与分析；
- 物理孔 1 位于画面正上方，逆时针编号；
- 文件夹位置代码到物理孔号：
  `1→11、2→13、3→15、4→16、5→18、6→20`；
- 逃生孔可能因白纸而与其他孔颜色不同；
- 每只鼠逃生孔不同，属于受试者级标定；
- 最大 300 秒，整只鼠进入逃生箱或快速逃生时结束。

## 7. 当前真实数据快照

以下数据来自 `data/behaviorapp.db`，盘点时间 2026-07-29。

### 7.1 文件规模

- Raw 实际文件：467 个；
- Raw 总大小：约 26.07 GB；
- `data/files` 派生产物：4407 个；
- 派生产物总大小：约 2.65 GB；
- SQLite 数据库：约 7.1 MB。

Raw 主要目录：

- `raw/originals/legacy-import`
- `raw/originals/legacy-upload`

真实实验原始目录在 `legacy-import` 下包含：

- `OF`
- `new_object`
- `三箱`
- `十字高架`
- `巴恩斯`

### 7.2 数据库对象

| 对象 | 数量 |
|---|---:|
| 小鼠 | 71 |
| Experiment 内部实验容器 | 109 |
| 逐鼠实验记录 | 94 |
| ObservationUnit | 361 |
| AnalysisResult 修订 | 133 |
| RawRecording | 309 |
| PreprocessOutput | 374 |
| ResultDataset | 8 |
| PlotProject | 8 |
| FigureArtifact | 204 |

数据库混合了早期 E2E/探查项目、正式项目和调参项目，不能把全库数量等同于正式数据。

关键项目：

- 项目 21：`__behaviorapp_preprocessing_staging__`，内部暂存，不应显示给普通用户；
- 项目 22：`Nlrp5 正式分析 2026-07`，17 只鼠真实数据；
- 项目 23：`MouseTrack 轨迹参数调优测试`，只用于难例调参。

### 7.3 项目 22 的结果

| 范式 | 已分析逐鼠记录 | 结果修订数 |
|---|---:|---:|
| 3CT | 17 | 53 |
| EPM | 17 | 39 |
| NOR | 17 | 19 |
| OF | 17 | 19 |
| Barnes | 0 | 0 |

正式小鼠编号为：

`1-Het-M` 至 `17-Wt-M`，其中 14 号已确认是 `WT-M`。

### 7.4 批次状态

- 批次 1：85 条正式五范式任务，状态 `completed`；
- 17 条 Barnes 全部 `failed`；
- 其余正式任务已结束；
- 批次 2–16 主要是 3CT/EPM 调参、中心区修复和分段重跑；
- 当前没有 `running` 或 `queued` 任务；
- 数据库中仍有若干历史 `review_pending` 调参任务，不代表正式批次仍在运行。

### 7.5 绘图数据集

现有数据集 ID 10–17：

- 3CT：雄/雌两组数据集；
- OF：雄/雌两组数据集；
- EPM：雄/雌两组数据集；
- NOR：雄/雌两组数据集。

它们已保存 `selection_owner=mouse_experiment_database` 和 `mouse_ids`。服务重启后首次
读取会自动升级为动态数据集 schema，并写入 `content_hash`、`sync_revision` 和
`last_synced_at`。

## 8. 最近已经完成的功能

### 8.1 信息流与界面

- 主模块持久挂载，切换模块保留原页面；
- 分析步骤可以前后查看，不应因返回前一步而永久锁死后续结果；
- 轨迹预览支持自动播放、倍速、时间轴、断轨/跳点显示；
- 轨迹修正 API 和前端编辑器已接入，可保存新修订；
- 结果页显示运行时间/分析版本；
- MouseTrack logo 已放入前端导航。

### 8.2 标定和追踪

- 标定背景支持缩放和平移；
- 区域图形化绘制，不要求直接编辑 JSON；
- 增加标尺线和真实长度；
- 推荐追踪参数统一来自 `paradigms/registry.py`；
- 通用跳点质控接入所有范式；
- EPM 标定/追踪掩膜保留中心交叉区域；
- 三箱追踪增加身份连续性约束：
  不从刺激鼠笼核心重新获得被试身份；
- 三箱分析将笼核心占用与社交区停留区分记录。

### 8.3 批量与 GPU

- 批量分析一级页面；
- SQLite 持久化 `AnalysisBatch/AnalysisJob`；
- GPU 能力探测；
- CPU/GPU 后端选择；
- CuPy 图像处理路径；
- 任务保存请求后端、实际后端、GPU 信息和失败原因；
- 正式项目已实际使用 RTX 4060 Ti 跑过非 Barnes 任务。

### 8.4 绘图

- 实验类型→项目→小鼠选择；
- 默认全选并按性别/基因型/笼位筛选；
- 小鼠重复实验整理；
- 发表级英文标签和范式核心指标组图；
- 参数修改自动重绘；
- PNG/SVG/PDF/TIFF、CSV、配方、统计报告导出；
- Qt 桌面下载保存对话框；
- 数据集删除和返回列表；
- 动态数据集跟随小鼠结果修订；
- 来源哈希变化时工作区自动重绘。

## 9. 已知问题与建议优先级

### P0：必须先修

#### 9.1 Barnes 17/17 全部失败

错误：

```text
'dict' object has no attribute 'empty'
```

建议排查顺序：

1. 从 `backend/app/services/barnes_service.py`、
   `backend/app/analysis/barnes.py` 和批量 `_automatic_tracking_sources` 找到
   预期 DataFrame、实际传入 dict 的边界；
2. 使用项目 22 的一只鼠和一条训练视频复现；
3. 不要直接重跑 17 只；
4. 单鼠完整训练/测试链路通过后，再做小批量；
5. 最终补真实 Barnes 回归测试，不能只依赖合成数据。

#### 9.2 当前运行服务未加载动态绘图后端

当前 PID 38380 启动早于代码修改。安全重启前先确认无运行任务：

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/analysis-batches/1
```

批次无 `running/queued` 后再关闭当前 API，并从 `D:\app\BehaviorApp` 启动。

### P1：实验室可用性缺陷

#### 9.3 三箱真实轨迹仍有难例

已知现象：

- 刺激笼内小鼠被误追踪；
- 被试爬到笼顶时，简单屏蔽笼区会误删真实被试；
- 一些视频平均约 50 个断点；
- 11 号小鼠曾出现第三阶段完全无轨迹；
- 社交指数、新奇指数出现负数本身可能正常，但必须先排除社交侧标反和追踪错误。

当前策略是身份连续性约束 + 非阻塞人工修正，不是彻底解决。后续机器学习实例分割/
姿态估计是第二阶段升级方向。

#### 9.4 EPM 仍需真实抽查

中心交叉区缺失已经修复并重跑，但仍需逐鼠检查：

- 前几秒完全丢失；
- 跨臂跳点；
- 断轨；
- 臂进入事件与轨迹是否一致。

轨迹预览应明确标出开放臂/闭合臂进入事件，因为这是核心指标。

#### 9.5 批量调度并非真正动态

当前单个 `AnalysisBatch` 内部仍串行。额外 lane 是脚本级并行，不会根据 CPU、GPU、
显存、磁盘和任务阶段实时调整。

下一阶段可以实现：

- GPU 长任务令牌；
- CPU 指标计算池；
- 可用显存/CPU/磁盘压力采样；
- GPU 1→2 并发的基准驱动调整；
- 预处理和分析共享资源调度；
- 实时 ETA 和逐帧进度。

#### 9.6 进度条粒度较粗

批量任务目前主要是阶段级 `10% → 100%`，不是视频逐帧进度；长任务看起来可能长时间
不动。预处理也应统一报告已处理帧数、总帧数、速度和预计剩余时间。

#### 9.7 工作流信息流仍需全范式手工回归

用户此前报告过：

- 自动定位到步骤 4，回到步骤 3 后无法再进入步骤 4；
- 重跑后运行状态消失但不跳到轨迹页；
- 需要点两次确认才进入结果。

持久模块路由和步骤状态已有修复，但应使用真实项目 22 分别对 OF/NOR/EPM/3CT/Barnes
做一次手工回归，确认旧问题没有变体。

### P2：应规划但不阻塞当前单机版

#### 9.8 GPU 仍是第一版

- 尚无 NVDEC/NVENC；
- 当前 pip OpenCV 通常不含 CUDA；
- `cuda_opencv` 名称与实际 `cuda_cupy` 不一致；
- 未完成 CPU/GPU 黄金轨迹误差基准；
- 未固化可分发的 GPU 运行时；
- 无 NVIDIA GPU 的部署回退流程需要打包验收。

#### 9.9 热度图和静态结果整合不完整

静态轨迹已进入统一结果流程；热度图仍有旧流水线残留，需统一为版本化
AnalysisResult 派生产物。

#### 9.10 品牌命名不一致

- 前端：MouseTrack；
- API、Python 包、窗口标题、托盘、README：BehaviorApp；
- 后续应统一，但不要在核心流程稳定前做大规模机械改名。

#### 9.11 数据库包含测试和调参项目

项目 1–20 多为早期 E2E/探查，项目 23 为调参。正式使用前应提供安全归档或隐藏，
不要直接删除未确认数据。

#### 9.12 仓库 Git 状态非常脏

当前仓库来自一次大规模迁移：

- Git 仍把旧 `behavior_app/` 和 `doc/` 视为删除；
- 新 `backend/`、`web/`、`docs/` 等大多是未跟踪；
- 不能执行 `git reset --hard` 或 `git checkout --`；
- 在建立干净基线前，应先备份并人工确认迁移边界；
- `legacy/`、`data/`、`raw/` 的大文件不得误提交。

#### 9.13 历史设计文档部分落后于实现

例如 GPU 设计文档仍写持久化队列“下一阶段”，但代码已实现第一版。
产品基线与本文优先于讨论稿。

## 10. 测试证据

2026-07-29 在 `D:\app\BehaviorApp` 执行：

```powershell
python -m pytest -q
```

结果：

```text
176 passed, 2 warnings in 41.23s
```

警告为：

- Starlette TestClient/httpx 弃用警告；
- 一个无当前 event loop 的弃用警告。

前端构建：

```powershell
Set-Location D:\app\BehaviorApp\web
npm run build
```

结果：成功。只有 Vite 大 chunk 警告。

完整浏览器端到端：

```powershell
Set-Location D:\app\BehaviorApp\web
npx playwright test
```

结果：

```text
5 passed (1.3m)
```

覆盖：

- Barnes 合成工作流；
- 小鼠实验记录闭环；
- 绘图、自动更新和下载；
- 多鼠视频预处理与分配；
- OF/NOR/EPM/3CT 统一工作区。

重要限制：自动化 Barnes 测试通过不等于真实 Barnes 数据通过；项目 22 的真实 Barnes
仍全部失败。

## 11. 数据、备份和安全操作

### 11.1 当前数据库

```text
D:\app\BehaviorApp\data\behaviorapp.db
```

重要备份：

- `data/backups/before-real-analysis-20260726-111140.db`
- `data/backups/before-tuning-project-20260726.db`
- `data/backups/behaviorapp-pre-raw-library-20260726.db`

在修 Barnes、批量重跑、批量迁移或清理项目前，先复制当前数据库到
`data/backups/`，文件名包含日期时间。

### 11.2 Raw 规则

- 原片默认只读；
- 新上传应复制进 `raw/originals/年/月/导入批次/`；
- 有派生或实验引用时禁止物理删除；
- 未引用素材删除应先移到 `raw/trash`；
- 不允许将 E 盘旧路径重新写成权威路径；
- 实际开发和运行必须使用 `D:\app\BehaviorApp`。

### 11.3 不要做的事

- 不要对整个工作区执行递归删除；
- 不要重置脏 Git 工作树；
- 不要覆盖 AnalysisResult 修订；
- 不要自动接受人工轨迹；
- 不要在修复单鼠前批量重跑 17 条 Barnes；
- 不要把项目 23 的调参结果混入项目 22 正式统计。

## 12. API、SDK 和 Agent

统一 API 前缀：

```text
/api/v1
```

主要路由：

- `/projects`
- `/mice`
- `/experiments`
- `/preprocessing`
- `/workflows`
- `/barnes`
- `/analysis-batches`
- `/plotting`
- `/agent`

OpenAPI：

```text
http://127.0.0.1:8000/docs
```

MCP JSON-RPC：

```text
POST /api/v1/agent/mcp
```

原则：

- UI、REST、Python SDK 和 Agent 必须调用同一领域服务；
- Agent 不依赖浏览器会话；
- 写操作保存时间、参数和来源；
- 新范式必须同时提供输入槽位契约、API/SDK/MCP 和端到端测试。

## 13. 动态绘图改动的具体实现

这部分是交接前最后一次实现，接手者应特别注意。

修改文件：

- `backend/app/services/result_curation_service.py`
- `backend/app/services/plotting_service.py`
- `backend/app/models/plotting.py`
- `backend/app/api/v1/plotting.py`
- `backend/app/api/v1/agent.py`
- `web/src/pages/PlottingStudioPage.tsx`
- `backend/tests/test_api/test_plotting_workflow.py`
- `docs/PRODUCT_REQUIREMENTS_BASELINE_V2_3.md`
- `docs/MODULE_DEVELOPMENT_CONTRACT.md`

行为：

1. `ResultDataset` 若 provenance 中
   `selection_owner == mouse_experiment_database` 且有 `mouse_ids`，
   则读取/列出/渲染时自动同步；
2. 同一已纳入实验记录产生新分析修订时，即使小鼠管理显示 source stale，
   绘图仍沿用已确认的纳入规则并换用最新分析版本；
3. 多次实验尚未整理时仍拒绝创建统计数据集；
4. 内容哈希不变时不增加同步版本；
5. 图件 metadata 保存 `dataset_provenance` 和 `dataset_source_analysis_ids`；
6. 前端进入工作区、窗口重新获得焦点或手工渲染时检查哈希；
7. 哈希变化则自动重新渲染，并显示“随小鼠管理结果动态更新”与同步时间。

新增回归测试：

`test_curated_dataset_follows_mouse_selection_and_latest_result_revision`

它验证同一实验记录重跑后：

- 数据集 ID 不变；
- `source_analysis_ids` 改变；
- `content_hash` 改变；
- `sync_revision` 从 1 变为 2。

## 14. 推荐接手顺序

### 第一个工作时段：加载和验证当前代码

1. 明确工作目录为 `D:\app\BehaviorApp`；
2. 阅读本文、AGENTS、两个冻结需求文档；
3. 确认批次无运行任务；
4. 重启 8000 服务；
5. 访问 `/health`；
6. 打开已有数据集 10–17，确认动态 schema 被写入；
7. 在小鼠管理修改一个测试/调参项目的结果修订，确认图自动更新；
8. 不要用项目 22 做破坏性试验。

### 第二个工作时段：Barnes 单鼠修复

1. 备份数据库；
2. 选择项目 23 或复制项目 22 的一条 Barnes 记录；
3. 复现 `dict.empty`；
4. 修正 DataFrame/dict 边界；
5. 完成一个训练日/轮次到 probe 的完整数据结构；
6. 轨迹、孔访问、逃生事件和指标都进入结果；
7. 增加真实回归测试；
8. 用户在前端确认后，再逐步扩大到 17 只。

### 第三个工作时段：真实轨迹质量

1. EPM 先抽查 1-Het、11-Het 和有多修订的小鼠；
2. 3CT 抽查 11-Het 三阶段、12-Wt 社交侧、笼顶攀爬难例；
3. 记录每个难例的有效帧率、跳点、最长断轨和指标敏感性；
4. 优化算法时保持旧修订不变；
5. 不以“指标看起来合理”替代轨迹正确性。

### 第四个工作时段：可部署版本

1. 统一应用名和图标；
2. 建立干净 Git 基线；
3. 归档/隐藏测试项目；
4. 做 CPU-only 和 RTX 4060 Ti 两种安装验收；
5. 重新验证 `run.bat`；
6. 完成实验室真实用户 E2E 检查表；
7. 再考虑动态资源调度和深度学习算法插件。

## 15. 当前“可用版本”完成标准

不应仅以测试绿色或页面可打开为完成。建议最低交付标准：

- `run.bat` 可在目标电脑稳定启动；
- 不登录即可使用；
- Raw 复制、浏览、修改说明和安全删除可用；
- 多鼠分割、时间切片、掩膜、预览和分配可用；
- 五范式每类至少一个真实实验端到端通过；
- OF/NOR/EPM/3CT 的 17 只正式结果可追溯；
- Barnes 至少一个真实完整协议通过，再扩展全量；
- 标定、标尺、追踪、轨迹预览和修正可用；
- 重跑生成新分析修订，结果时间和版本清楚；
- 小鼠管理能整理多次实验；
- 动态数据集随选择和结果更新；
- 图件、CSV、统计和配方可以实际下载；
- REST、SDK、MCP 与 UI 共享同一服务；
- `python -m pytest -q` 和 `npx playwright test` 均通过；
- 人工抽查真实轨迹和论文图，而不是只看合成 E2E。

## 16. 交接者最后提醒

这个项目当前最大的风险不是“缺少更多功能”，而是：

1. 真实追踪质量与合成测试之间存在差距；
2. Barnes 真实链路尚未打通；
3. 数据库、Raw 和调参产物已经有真实研究价值，任何清理都必须谨慎；
4. Git 尚未形成干净可回退的基线；
5. 设计文档很多，必须优先相信冻结基线、本文和当前代码，而不是早期讨论稿。

接手时应继续以“小鼠实验记录”和“输入槽位契约”为中心，不要重新引入固定实验
批次、文件名自动猜测或绘图静态快照等已经被用户否决的旧架构。
