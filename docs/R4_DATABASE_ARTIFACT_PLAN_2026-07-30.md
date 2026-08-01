# 重构阶段 R4 数据库迁移与 Artifact Store 计划

> 日期：2026-07-30
> 状态：R4.1 已于 2026-08-01 通过用户验收，准备进入 R4.2
> 起点：`refactor-r3-accepted-2026-07-30`（提交 `b51a898`）
> 工作分支：`codex/refactor-r4`

## 1. 目标

R4 为现有实验记录、ObservationUnit、预处理、追踪、分析和绘图产物建立可迁移、
可校验、可搬迁的统一 Artifact 边界，并让 Alembic 成为 SQLite 与 PostgreSQL 的正式
schema 迁移机制。

本阶段不改变五个范式的实验语义、指标公式、页面操作顺序或现有主键。旧 manifest、
`ExperimentFile`、`AssetAssignment` 和绝对路径字段保留兼容读取，直到独立对账和用户
验收完成。

### 1.1 完成 R4 后用户会获得的收益

- 软件升级更安全：数据库结构变化有明确版本，升级失败时不会在不知情的情况下继续
  修改数据；
- 历史结果更可靠：视频、轨迹、分析结果和绘图都能追溯到来源、校验值和分析版本；
- 软件更容易搬迁：以后移动应用目录或数据目录时，不需要逐条修改数据库里的绝对路径；
- 文件问题更容易发现：文件丢失、损坏、路径越界或格式版本不兼容都会给出明确错误，
  不再静默读取错误文件；
- 后续维护成本更低：未来增加后台任务、GPU 分析或 ML 模型时，可以复用统一的产物
  管理方式，不必再为每个模块单独设计文件记录。

## 2. 只读现状审计

### 2.1 正式 SQLite 基线

2026-07-30 对 `D:\app\BehaviorApp\data\behaviorapp.db` 只读检查：

- 文件大小：8,187,904 bytes；
- `PRAGMA integrity_check`：`ok`；
- `PRAGMA user_version`：`0`；
- 不存在 Alembic revision；
- 项目 23、小鼠 74、实验 111、逐鼠实验记录 96；
- ObservationUnit 363、AssetAssignment 343；
- ExperimentFile 619、AnalysisResult 229；
- RawRecording 309、PreprocessOutput 378、FigureArtifact 212；
- 619 条 ExperimentFile 与 378 条 PreprocessOutput 全部仍保存绝对路径；
- 309 条 RawRecording 均已具有 `storage_key`；
- 20 条 ObservationUnit 没有 AssetAssignment 反向记录，343 条 Assignment 的
  ObservationUnit 回指均有效。

正式库只作为规模与风险基线。本计划没有写入、备份、迁移或清理该数据库。

### 2.2 迁移现状

- `alembic.ini`、迁移环境和依赖已经存在，但 `backend/migrations/versions` 为空；
- 应用启动仍执行 `Base.metadata.create_all()`；
- `schema_compat.py` 在启动时执行无 revision 的前向 `ALTER TABLE` 和数据回填；
- 现有库因此不能证明当前 schema 来自哪个代码版本，也没有可审计升级路径；
- R4 不能把现有库直接当作空库执行第一版建表迁移。

### 2.3 Artifact 与路径现状

- 619 条 ExperimentFile 全部保存绝对路径；
- 378 条 PreprocessOutput 全部保存绝对路径；
- 309 条 RawRecording 保留绝对 `original_path`，但 `storage_key` 均已填充；
- `data/files` 当前有 6,885 个文件、2,905,154,341 bytes，未发现 reparse point；
- `data` 下兼容清单包括 690 个 `workflow_manifest.json` 和 22 个
  `barnes_manifest.json`；
- FigureArtifact、PreprocessOutput、ExperimentFile 和 manifest 各自保存路径、
  校验值或来源信息，没有统一 ID、schema 与 lineage；
- LocalFileStore 直接拼接 root 与 key，尚未统一拒绝绝对 key 和 `..` 越界。

### 2.4 双重事实源

- 343 条 AssetAssignment 均有有效 ObservationUnit 回指；
- 363 条 ObservationUnit 来自预处理产物；
- 其中 20 条 ObservationUnit 没有 AssetAssignment 反向记录；
- 因此不能把 AssetAssignment 数量当作正式观测单元数量，也不能立即删除任一表；
- R4 以 ObservationUnit 为正式实验输入语义，AssetAssignment 暂作为兼容分配投影，
  但切换前必须在数据库副本输出逐条对账报告。

## 3. R4 目标架构

### 3.1 Alembic 迁移控制

建立两类明确路径：

1. 新数据库从空 revision 执行到 head；
2. 历史数据库先通过结构与数据基线检查，再显式 stamp 到兼容基线，随后升级。

不得在启动时静默 stamp、吞掉迁移失败或继续修改未知 schema。迁移状态异常时应用应
给出数据库路径、当前 revision、目标 revision 和恢复说明。

R4 验收后再决定何时停用 `schema_compat.py`。在此之前它只能作为已记录的旧版本兼容
入口，不能继续承载新的 schema 变化。

### 3.2 Artifact 元数据

统一 Artifact 记录至少包含：

- Artifact ID、类型、状态；
- schema 名称与 schema 版本；
- storage backend 与受控相对 storage key；
- SHA-256、字节数和 MIME 类型；
- 项目、实验、逐鼠实验记录、ObservationUnit、分析修订或预处理产物关系；
- 创建代码版本、算法/模型版本、参数快照和来源 provenance；
- 创建者、创建时间和失效/缺失状态。

另设 Artifact lineage 边，表达 `input`、`derived_from`、`preview_of`、`mask_of` 等
产物间关系。实验阶段、训练日、轮次和角色继续来自 ObservationUnit，不从 Artifact
文件名推断。

### 3.3 Artifact Store

首期继续使用当前本地文件根，不引入 S3 或远程 Worker。统一服务负责：

- 校验 storage key 必须为相对路径且不能越过根目录；
- 临时文件写入、校验值计算和原子发布；
- 按 Artifact ID 解析本地路径；
- 读取时可选校验 SHA-256，并区分缺失、越界、校验失败和不支持的 schema；
- 外部只读素材使用明确的 external reference，不伪装成受管 storage key；
- 应用目录整体搬迁后只需更换 Artifact 根目录，不重写数据库记录。

## 4. 实施切片

### R4.1：迁移基线与安全运行器

按以下顺序实施，任一步失败都不进入下一步：

1. 冻结当前 SQLAlchemy schema 快照，并建立 metadata 与数据库结构对账工具；
2. 创建首个 Alembic baseline revision，验证空 SQLite 和空 PostgreSQL 可升级到 head；
3. 建立历史库只读审计与明确 stamp 命令，只接受已识别的兼容 schema；
4. 将迁移运行与 FastAPI 启动解耦，启动只检查 revision，不再静默新增列或回填数据；
5. 在数据库副本验证 `schema_compat` 已产生的列、索引和默认值；
6. 提供 SQLite 一致性备份、校验、恢复和迁移报告命令；
7. 对重复 upgrade、未知 revision、结构漂移和中途失败建立稳定错误与测试。

R4.1 不新增 Artifact 表，不迁移正式库，是首个可独立验收切片。

**完成后的收益：** 用户以后升级软件时，可以在修改数据库前知道数据库是否兼容，
并且可以先备份、演练和恢复；应用不会再在启动时悄悄修改数据库结构。

### R4.2：Artifact Registry 与受控本地存储

- 增加 Artifact 和 lineage schema；
- 实现 ArtifactStore、路径 containment、原子写入和校验错误；
- 新产生的预处理、追踪、标定、分析和绘图文件进行影子登记；
- 现有 API、SDK、MCP 和 manifest 响应保持不变；
- 旧字段继续双写，任何影子登记失败不得留下“数据库成功、文件未发布”的半成品。

**完成后的收益：** 新生成的视频、轨迹、分析和绘图文件都有统一编号、来源与校验值；
即使暂时仍使用旧界面和旧接口，也能更早发现文件损坏或保存失败。

R4.2 的 schema、发布补偿协议、影子登记范围和分切片门禁已于 2026-08-01 冻结，见
`docs/R4_2_ARTIFACT_REGISTRY_PLAN_2026-08-01.md`。

### R4.3：历史副本回填与兼容读取

- 只对正式数据库和 Artifact 根目录的副本执行；
- 扫描 ExperimentFile、PreprocessOutput、FigureArtifact 和两类 manifest；
- 对存在文件计算校验值并生成 Artifact，缺失文件只登记缺失报告；
- 输出 ObservationUnit/AssetAssignment 对账、路径越界、重复内容和孤立文件报告；
- Resolver 优先读 Artifact ID，缺失时回退旧字段或 manifest；
- 验证应用目录搬迁后 storage key 仍可解析。

**完成后的收益：** 用户可以得到一份历史数据健康报告，明确哪些文件正常、缺失、
重复或无法追溯；软件目录搬迁后，历史项目仍能正确找到文件。

### R4.4：写入切换与旧载体冻结

- 新写入以 Artifact 为权威来源；
- 旧路径和 manifest 只保留兼容投影，不再成为新功能依赖；
- ObservationUnit 成为正式输入关系，AssetAssignment 保留可审计兼容读取；
- 不在 R4 删除旧表、旧列、旧 manifest 或用户文件；
- 清理和物理删除另立后续迁移，并需要新的用户授权。

**完成后的收益：** 新数据只由一套权威记录管理，减少“数据库显示成功但文件不一致”
或不同页面读到不同结果的风险，同时保留旧数据兼容读取和回退能力。

## 5. 自动化门禁

### 5.1 数据库迁移

- 空 SQLite 从 base 升级到 head；
- 当前 schema 的历史 SQLite 副本审计、stamp、upgrade；
- 重复 upgrade 幂等；
- 中途失败不留下伪造 revision；
- 迁移前后项目、小鼠、实验、逐鼠记录、ObservationUnit、分配和结果数量一致；
- SQLite `foreign_key_check` 与 `integrity_check` 通过；
- 临时 PostgreSQL 从 base 升级到 head，并与 SQLAlchemy metadata 对账；
- 不支持的旧 schema 明确拒绝，不能静默修补。

### 5.2 Artifact

- 写入后 ID、storage key、大小、SHA-256 和 schema 可查；
- 目录整体搬迁后仍可读取；
- 绝对 key、`..` 和符号链接越界被拒绝；
- 文件缺失、校验失败和 schema 不兼容返回稳定错误码；
- 同一 ObservationUnit 的不同分析修订不互相覆盖；
- 旧 manifest、旧 ExperimentFile 和旧 PreprocessOutput 仍可读取；
- 影子登记失败可回滚，不破坏旧流程。

### 5.3 产品回归

- R4 定向后端端到端测试；
- 仓库根目录后端全量测试；
- 前端生产构建；
- Barnes、预处理、逐鼠实验、绘图模块浏览器测试；
- Playwright 全量回归；
- SDK/MCP 使用 Artifact 后仍回指正确 ObservationUnit 和分析修订。

## 6. 正式数据安全流程

在用户再次明确授权迁移正式数据前，只允许使用隔离新库和数据库副本。

正式迁移候选必须：

1. 停止应用写入并记录 Git SHA、数据库路径、大小、时间和 Artifact 根；
2. 使用 SQLite backup API 创建一致性备份，不直接复制打开中的数据库；
3. 对备份执行 `integrity_check` 并记录 SHA-256；
4. 对数据库副本和 Artifact 索引副本执行 migration dry-run；
5. 输出迁移前后数量、外键、缺失文件和校验报告；
6. 验证恢复流程后才申请正式迁移授权；
7. 正式迁移失败时恢复备份，不依赖临时 SQL 猜测性修复。

## 7. 明确排除

- 不在 R4 接入 Celery、持久化 Worker、SLEAP、SAM 或模型训练；
- 不修改范式输入槽位、阶段、训练日、轮次、角色或指标公式；
- 不更换数据库主键；
- 不删除 AssetAssignment、ExperimentFile、旧 manifest 或绝对路径字段；
- 不批量移动、删除或重算用户 Artifact；
- 不把服务器安全、桌面进程管理或部署发布并入本阶段；
- 不在用户确认迁移报告和恢复演练前修改正式数据库。

## 8. 用户验收范围

R4 每个切片先提供自动化报告，并单独请求用户验收，不把四个切片一次性合并交付。
最终人工验收只需在数据库与文件副本上：

1. 打开一个历史项目，检查视频、标定、轨迹、热图和指标；
2. 新建一条分析，确认新 Artifact 可追溯到鼠、槽位和分析修订；
3. 移动副本应用目录或 Artifact 根，确认新 storage key 仍可解析；
4. 人为损坏副本文件，确认界面明确报告校验失败而不是静默使用；
5. 执行一次失败迁移恢复演练，确认原库和历史结果可重新打开。

## 9. R4 编码准入

开始 R4.1 编码前必须：

- [x] R3 分支与 `refactor-r3-accepted-2026-07-30` 标签成功推送远端；
- [x] 用户确认本计划的切片和“不迁移正式数据”边界；
- [x] 记录正式库只读基线；
- [x] 记录 Artifact 根的只读文件数、总大小、manifest 数量与 reparse point 基线；
- [x] 先编写迁移副本和失败恢复测试；
- 不把 R4.2–R4.4 提前混入 R4.1。

R4.1 候选实现、自动化结果、正式库副本演练与待完成门禁见
`docs/R4_1_DATABASE_MIGRATION_USER_ACCEPTANCE_2026-07-30.md`。

## 10. 阶段完成定义

- R4.1：迁移工具链、两类新库升级、历史副本审计/stamp、启动 revision 门禁与恢复
  演练全部通过；正式库保持字节级未修改。
- R4.2：Artifact/lineage schema 与安全本地存储完成，新产物仅影子登记，旧 API、
  SDK、MCP 和 manifest 契约不变。
- R4.3：历史副本回填与逐条对账报告通过，搬迁、缺失、重复、越界和孤立文件场景
  均有明确结果；正式文件不移动。
- R4.4：新写入以 Artifact 为权威，旧载体冻结为兼容投影；全量后端、前端构建、
  Playwright、SDK/MCP 回归和用户验收通过。

每个切片分别提交候选、自动化报告和用户验收记录。只有 R4.4 验收后才能创建完整
R4 accepted 标签；R4 期间不得移动、删除或回填正式用户数据。
