# BehaviorApp GPU 加速与批量分析中心设计（讨论稿 v0.1）

状态：批量分析默认规则已确认；已接入批量分析中心第一版交互入口；GPU 技术实现待基准测试后冻结
范围：自动追踪、跨小鼠批量分析、人工复核、REST/SDK/MCP、端到端验收

视频时间轴预处理和动态轨迹复核的详细设计见：
`VIDEO_PREVIEW_AND_DYNAMIC_REVIEW_DESIGN_V0_1.md`。

## 1. 当前条件与约束

- 开发机：Intel i5-13600KF（14 核、20 线程）、RTX 4060 Ti 8GB。
- 已安装 CUDA 12.1/12.4；当前 Python OpenCV 4.13.0 未启用 CUDA，也没有 `cudacodec`。
- Raw 区当前扫描到 309 个视频：259 个 H.264、50 个 FMP4，均可读取。
- 当前正式统一工作流只支持单条实验记录同步运行；临时真实分析脚本中的线程池不是产品级任务队列。
- 所有范式都必须经过轨迹人工复核。批量运行只能自动推进到 `review_pending`，不能自动接受结果。
- 小鼠是归档主轴，但真正可运行、可版本化的执行单元是“某只小鼠的某次实验记录”。

## 2. 总体架构

```mermaid
flowchart LR
    UI["批量分析中心"] --> P["批量计划与预检"]
    AG["REST / SDK / MCP"] --> P
    P --> Q["SQLite 持久化任务队列"]
    Q --> S["本机资源调度器"]
    S --> GW["GPU 追踪 Worker"]
    S --> CW["CPU 分析 Worker 池"]
    GW --> RV["版本化轨迹与质控产物"]
    CW --> RV
    RV --> RQ["批量人工复核队列"]
    RQ --> AR["正式 AnalysisResult"]
    AR --> PL["统计分析与绘图"]
```

批量分析中心与视频预处理、小鼠管理、统计绘图并列为一级模块。它不建立新的实验批次，也不改变小鼠实验记录的归档结构，只负责临时组织本次要运行的实验记录。

## 3. GPU 加速方案

### 3.1 后端抽象

新增统一 `TrackingBackend`：

- `cpu_opencv`：保留当前已验证的 CPU 实现，始终可用。
- `cuda_opencv`：CUDA/NVDEC 实现。
- `auto`：优先 CUDA；能力探测失败或遇到不支持的编码时，记录原因并回退 CPU。

每次分析必须保存：

- 请求后端与实际后端；
- GPU 名称、驱动、CUDA/OpenCV 版本；
- 是否使用硬件解码；
- 回退原因；
- 各阶段耗时；
- 追踪算法版本、参数和输入观察单元。

“强制 GPU”模式失败时必须明确报错，不允许静默回退。

### 3.2 CUDA 数据通路

第一版 CUDA 路径：

1. NVDEC 将 H.264/FMP4 解码到 GPU；
2. 在 GPU 上执行裁剪、旋转、掩膜、灰度转换；
3. 在 GPU 上执行背景差分、阈值化、腐蚀和膨胀；
4. 只把单通道二值前景图下载到 CPU；
5. CPU 继续执行轮廓合并、连续性匹配、质心/头尾计算和 CSV 写入；
6. 使用现有统一跳点质控与范式分析器。

这样可以最大限度保持当前算法语义，避免第一版同时重写轮廓和关键点逻辑。

### 3.3 分阶段实现

#### G0：基准与可观测性

- 为追踪器增加解码、背景、逐帧处理、轮廓、写盘耗时。
- 从 OF、NOR、EPM、3CT、Barnes 各选代表视频建立性能与正确性基线。
- 保存 CPU 输出作为黄金结果。

#### G1：非 Barnes CUDA 原型

- 支持 `mean` 背景方式。
- 打通 NVDEC 和 GPU 前景分割。
- 先以单 GPU Worker、单视频运行，验证结果一致性。

#### G2：Barnes 与其他背景方式

- 支持 `median`、`bright_percentile`。
- 验证关键点轨迹、逃生孔和多轮次数据。

#### G3：并发与打包

- 根据实测显存和解码吞吐，将 GPU 追踪并发从 1 调整到 2；不直接让用户填写任意线程数。
- 将 CUDA 运行库和自编译 OpenCV 固定进部署环境。
- 无 NVIDIA GPU 的电脑继续使用 CPU。

### 3.4 正确性验收

同一视频的 CPU/GPU 对照至少满足：

- 读取帧数、阶段边界和掩膜完全一致；
- 99% 以上有效帧的质心差不超过 1 像素；
- 跳点数量和待复核事件一致；
- 时间类指标误差不超过 1 帧；
- 距离、速度和比例类指标相对误差不超过 0.5%；
- 轨迹人工复核结论一致；
- GPU 异常后 CPU 回退结果仍可追溯。

最终并以真实视频记录：

- 单视频加速比；
- 四类视频并发总吞吐；
- GPU 峰值显存；
- CPU、磁盘和 GPU 利用率；
- 连续处理 20 个视频时的稳定性。

### 3.5 视频预处理 GPU 加速

预处理与追踪共享同一个视频计算后端和本机资源调度器，但不同操作采用不同策略。

#### 无需 GPU

- Raw 文件复制、校验和计算、数据库登记；
- 生成虚拟时间段、虚拟裁剪和来源命名；
- 创建圆形/多边形二值掩膜 PNG；
- 单帧缩略图和偶发预览。

这些操作主要是磁盘、元数据或一次性轻量计算，送入 GPU 反而会增加传输和调度开销。

#### 适合 GPU

- 实体化时间切段；
- 实体化四格、网格和自定义 ROI 裁剪；
- 实体化活动区域掩膜；
- 旋转、缩放、颜色转换；
- 实体衍生视频重新编码；
- 同一源视频生成多个实体输出。

实体化 GPU 数据通路采用：

`NVDEC 单次解码 → GPU 裁剪/旋转/掩膜 → 多输出扇出 → NVENC 编码`

当前 CPU 实现会对每个实体输出分别重新打开和解码源视频。重构后，同一源视频无论生成多少象限、时间段或 ROI，都应按时间轴只解码一次，再把当前帧扇出给对应输出。该重构在接入 GPU 前也能显著提高四格和多 ROI 处理速度。

#### 默认产物策略

- 分析用途默认使用虚拟子单元：只保存原视频引用和确定性变换，不生成中间转码视频。
- 追踪器读取虚拟子单元时，直接在 CPU/GPU 内存中应用时间、裁剪、旋转和掩膜。
- 只有用户明确选择“生成实体视频”或需要交给外部软件时才执行重新编码。
- 实体视频始终保留原始素材、变换参数、编码器、编码参数和校验值，不替代 Raw 原片。

#### 共享调度

`preprocess.materialize` 与 `analysis.track` 使用同一 GPU 资源令牌：

- 交互式单帧预览优先级最高，但只执行短任务；
- 用户主动启动的批量分析和实体预处理使用普通优先级；
- 第一版 GPU 同时只运行一个长视频任务；
- 基准测试确认显存和吞吐安全后再允许两个任务并发；
- UI 分别显示预处理和分析进度，但设备占用由统一调度器控制。

## 4. 批量分析中心

当前第一版桌面入口已实现：用户从项目进入后可展开逐鼠实验记录，执行输入槽位、
标定和已有结果预检，并行提交可运行的自动追踪任务；任务成功后统一停在人工复核。
SQLite `AnalysisBatch/AnalysisJob` 持久化队列、应用重启恢复和 GPU Worker 属于下一阶段，
在本入口稳定后接入，不能用浏览器会话状态替代正式任务记录。

### 4.1 选择逻辑

页面入口以“小鼠选择”为第一步，但提交前必须展开成明确的逐鼠实验记录：

1. 选择项目；
2. 按笼位、性别、基因型、小鼠状态筛选并多选小鼠；
3. 系统列出这些小鼠的全部实验记录；
4. 默认勾选“输入完整、标定完整、尚无已接受结果”的记录；
5. 用户可按范式、重复序号和实验日期继续增删；
6. 预检通过后创建不可歧义的批量计划。

不能只保存 `mouse_ids` 后在运行时动态寻找实验，否则以后新增实验记录可能改变原计划。

### 4.2 预检状态

每条实验记录显示下列状态之一：

- `ready`：可以进入队列；
- `missing_inputs`：缺少具体输入槽位；
- `missing_calibration`：缺少区域或标尺；
- `already_accepted`：已有正式接受版本，默认跳过；
- `review_pending`：已有版本等待复核；
- `running`：已在其他任务中运行；
- `blocked`：输入冲突或文件不可读。

预检页面必须展示“将运行、将跳过、需要处理”三组数量，并允许用户直接跳转到缺失项所在实验记录。

### 4.3 运行策略

默认策略：

- 资源模式：`自动（推荐）`；
- 已接受结果：跳过；
- 单条失败：继续其他任务；
- 追踪参数：各范式注册表中的推荐参数；
- 完成位置：进入批量人工复核队列；
- GPU 追踪并发：初始 1，经基准测试后可提升到 2；
- CPU 指标计算并发：初始 3；
- 同一实验记录禁止重复进入运行态。

高级选项：

- `安全`、`自动`、`快速`三个资源档位；
- 对特定范式覆盖追踪参数；
- 明确选择“重新分析”，创建新版本而不覆盖旧结果；
- 失败重试次数；
- 是否在笔记本使用电池时暂停。

### 4.4 页面结构

主页面和侧边栏新增“批量分析”：

```text
批量分析中心
├─ 新建批量计划
│  ├─ 选择项目和小鼠
│  ├─ 选择逐鼠实验记录
│  ├─ 就绪预检
│  └─ 资源与运行设置
├─ 当前任务
│  ├─ 总进度、预计剩余时间
│  ├─ GPU/CPU 实际使用情况
│  └─ 每条记录的阶段、进度、错误与重试
└─ 待人工复核
   ├─ 复核视频帧/轨迹缩略预览矩阵
   ├─ 跳点/缺失警告优先排序
   ├─ 单条确认、否决、重新分析
   └─ 下一条快捷操作
```

批量复核可以提高操作效率，但每条轨迹仍要留下独立的用户确认记录。第一版不提供“全部自动通过”。

## 5. 持久化模型

### `AnalysisBatch`

- `id`, `project_id`, `name`
- `status`: draft / queued / running / review_pending / completed / paused / canceled / failed
- `resource_profile`
- `requested_backend`
- `settings_snapshot`
- `created_at`, `started_at`, `completed_at`

### `AnalysisJob`

- `id`, `batch_id`
- `experiment_record_id`, `experiment_id`, `mouse_id`, `paradigm`
- `status`: preflight_failed / queued / tracking / analyzing / review_pending / accepted / rejected / failed / canceled
- `progress`, `current_stage`
- `requested_backend`, `actual_backend`, `device_info`, `fallback_reason`
- `analysis_id`, `error_code`, `error_message`
- `attempt`, `heartbeat_at`
- `started_at`, `completed_at`

批量计划保存明确的 `experiment_record_id` 列表、输入观察单元快照和参数快照。应用重启后，`queued` 可恢复；失去心跳的 `tracking/analyzing` 标为 `interrupted` 并允许重试。

## 6. 本机队列实现

单机版不引入 Redis/Celery 作为强制依赖。采用：

- SQLite 持久化任务；
- 后端内置调度器；
- 一个常驻 GPU Worker 进程；
- 小型 CPU Worker 进程池；
- REST 轮询作为第一版进度通道，后续可增加 SSE。

现有内存型批量预处理进度不能直接复用为正式分析队列，因为应用重启后会丢失。

## 7. 接口

### REST

- `GET /analysis-batches/capabilities`
- `POST /analysis-batches/preflight`
- `POST /analysis-batches`
- `GET /analysis-batches`
- `GET /analysis-batches/{id}`
- `POST /analysis-batches/{id}/pause`
- `POST /analysis-batches/{id}/resume`
- `POST /analysis-batches/{id}/cancel`
- `POST /analysis-batches/{id}/retry-failed`
- `GET /analysis-batches/{id}/review-queue`

### SDK/MCP

- `behaviorapp.get_compute_capabilities`
- `behaviorapp.preflight_analysis_batch`
- `behaviorapp.create_analysis_batch`
- `behaviorapp.get_analysis_batch`
- `behaviorapp.list_analysis_batches`
- `behaviorapp.pause_analysis_batch`
- `behaviorapp.resume_analysis_batch`
- `behaviorapp.cancel_analysis_batch`
- `behaviorapp.retry_failed_analysis_jobs`

已有 `behaviorapp.resolve_review` 继续作为单条复核的权威接口。

## 8. 端到端验收

1. 选择多只小鼠并展开为不同范式、不同重复序号的实验记录。
2. 缺输入、缺标定、已有结果和可运行记录被正确分类。
3. 一键创建批量计划后，任务并发执行且页面关闭再打开仍可恢复。
4. 同一实验记录不会被重复运行。
5. GPU 可用时记录实际 GPU 后端；GPU 不可用时自动回退并记录原因。
6. 单条失败不阻塞其他任务，可重试失败项。
7. 所有成功任务停在人工复核，不自动写入正式统计结果。
8. 接受后结果关联正确的小鼠、实验记录、观察单元和分析版本。
9. 批量结果可进入统计绘图，且多次实验仍按重复测量策略处理。
10. UI、REST、SDK、MCP 对同一批量任务显示一致状态。

## 9. 已确认的产品决策

1. 选择小鼠后，自动勾选全部“就绪且未有正式结果”的实验记录，提交前允许用户增删。
2. 已存在正式结果时默认跳过；只有用户明确选择“重新分析”才创建新版本。
3. 批量复核采用视频帧/轨迹缩略预览矩阵和连续逐条动态确认，异常结果优先显示，但仍逐条留下确认记录；正式静态轨迹图和热度图只进入已接受结果页面。
4. 第一版只运行已经标定完成的记录；缺少标定时阻止运行并提供“去补充标定”入口。
