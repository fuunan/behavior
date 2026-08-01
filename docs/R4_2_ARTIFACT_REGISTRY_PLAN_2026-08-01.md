# 重构阶段 R4.2 Artifact Registry 与受控本地存储计划

> 日期：2026-08-01
> 状态：R4.2 已通过自动化门禁与用户验收
> 起点：`refactor-r4.1-accepted-2026-08-01`（提交 `ad7df03`）
> 工作分支：`codex/refactor-r4`

## 1. 目标与用户收益

R4.2 为新产生的预处理、追踪、分析和绘图文件增加统一编号、校验值、来源关系与受控
相对路径，同时继续保留现有绝对路径字段、manifest 和接口响应。

完成后，用户可以更早发现文件丢失、损坏和路径越界；新产物能够回指来源视频、逐鼠
实验记录、ObservationUnit 和分析版本。R4.2 仍是影子登记阶段，不改变用户现有操作
流程，也不迁移、移动或回填正式数据库和历史文件。

## 2. 强制边界

- 不迁移、stamp、修改或连接正式数据库；迁移和测试只使用隔离新库与临时目录。
- 不移动、删除、重算或回填历史用户文件。
- 不改变五个范式的输入槽位、阶段、训练日、轮次、角色或分析公式。
- 不从文件名或目录名推断小鼠或实验语义；关系只来自用户确认的正式记录。
- 旧 `PreprocessOutput.file_path`、`ExperimentFile.file_path`、`FigureArtifact.file_path`、
  manifest、REST、SDK 和 MCP 响应继续兼容。
- 新 Artifact 登记失败必须回滚本次业务写入并补偿删除本次新发布文件，不能留下
  “数据库成功但文件未发布”或“新文件发布但登记失败”的静默半成品。
- R4.2 不把 Artifact 切换为权威读取来源；读取切换属于 R4.3/R4.4。

## 3. 当前问题

现有生产链路普遍采用“最终文件先写，数据库随后 flush/commit”：

- 预处理视频和掩膜可能在 `PreprocessOutput` 回滚后成为孤儿文件；
- 追踪 CSV、标定掩膜、workflow manifest、`indicator.csv` 与 `AnalysisResult` 可能分叉；
- 绘图四类文件先落盘，再逐条写入 `FigureArtifact`，中途失败可能只登记一部分；
- `LocalFileStore` 直接执行 `root / store_key`，没有拒绝绝对路径、盘符、`..`、符号链接
  或 Windows reparse point 越界，也没有统一的临时写入、校验和原子发布协议。

## 4. Artifact 数据契约

### 4.1 Artifact

内部表使用现有整数主键约定，并增加稳定、不可复用的 UUID `artifact_uid` 作为公共标识。
至少包含：

- `artifact_uid`、`artifact_type`、`status`；
- `schema_name`、`schema_version`；
- `storage_backend`、受控相对 `storage_key`；
- `external_uri`，仅用于明确的外部只读引用，与受管 key 互斥；
- `sha256`、`byte_size`（`BigInteger`）、`mime_type`；
- `project_id`、`experiment_id`、`experiment_record_id` 等稳定归档范围；
- `code_version`、`algorithm_version`、`model_version`；
- `parameters_json`、`provenance_json`；
- `created_by`、创建/更新时间、可选失效时间和失效原因。

受管 Artifact 的 `(storage_backend, storage_key)` 必须唯一。`ready` 状态必须同时具有合法
相对 key、SHA-256 和非负文件大小。外部引用不得伪装成受管 key。

### 4.2 Typed binding

Artifact 与具体业务对象使用带真实外键的 binding 表，不使用无法建立数据库外键的
`subject_type + subject_id` 泛型引用。一个 binding 必须且只能指向一种对象：

- `PreprocessOutput`；
- `ObservationUnit`；
- `AnalysisResult`；
- `FigureArtifact`。

binding 同时记录 `relation_type`，例如 `output_of`、`input_of`、`snapshot_of`。这样一个
分析或图件可以关联多个 ObservationUnit/AnalysisResult，而不会把实验内多轮误当作独立
生物学重复。

### 4.3 Artifact lineage

lineage 边使用两个 Artifact 外键和稳定关系类型，至少支持：

- `derived_from`；
- `input`；
- `preview_of`；
- `mask_of`。

同一父、子和关系类型必须唯一，禁止自环。R4.2 只记录已知直接来源，不猜测缺失关系。

## 5. 受控本地存储契约

### 5.1 storage key

`storage_key` 统一使用 POSIX 风格相对路径，并拒绝：

- 空 key、绝对路径、Windows 盘符或 UNC 路径；
- `.`、`..`、反斜杠和空路径段；
- 解析后越过配置根目录的路径；
- 任一已有父路径为符号链接、junction 或其他 reparse point 的路径。

Artifact key 使用 UUID/内容身份，不仅依赖数据库整数 ID，避免数据库重建后目录复用。

### 5.2 发布协议

固定发布顺序：

1. 在最终 Artifact 的同一目录创建随机临时文件；
2. 生产者只写临时文件；
3. 关闭并 flush 文件，计算 SHA-256、大小和 MIME；
4. 通过同卷原子 `replace` 发布到最终 key；
5. 在当前业务事务写入 Artifact、binding 和 lineage；
6. 事务提交成功后完成；任何异常或 commit 失败都删除本次发布文件和临时文件。

补偿删除只允许操作本次发布 token 记录的、已重新执行 containment 校验的目标。不得使用
宽泛目录、glob 或未解析变量执行递归删除。若补偿删除失败，必须返回稳定错误并写入可审计
诊断，不得假装操作成功。

### 5.3 稳定内部错误

核心服务至少区分：

- `invalid_storage_key`；
- `storage_escape`；
- `artifact_not_found`；
- `checksum_mismatch`；
- `unsupported_schema`；
- `publish_failed`；
- `compensation_failed`。

R4.2 不改变现有公共 API 响应；这些错误先用于内部服务和定向测试。未来公开前另行冻结
REST/SDK/MCP 映射。

## 6. R4.2 影子登记范围

### 6.1 纳入

- 新物化的预处理视频与独立活动区域掩膜；
- 新生成的自动追踪 CSV 与本次分析使用的标定掩膜快照；
- 新生成的轨迹、静态预览、热图和 `indicator.csv`；
- 绘图的 figure、data CSV、recipe JSON 和 statistics JSON。

每个实际文件单独登记为 Artifact。旧载体继续双写，Artifact 失败时整个本次业务事务失败
并执行文件补偿，不允许旧 DB 记录成功而受管文件缺失。

### 6.2 暂不纳入

- `workflow_manifest.json`：它是可变兼容索引，不是不可变产物；继续原子写入但不登记；
- 可编辑项目/范式标定模板：它们是领域状态；分析实际消费的不可变快照才登记；
- 虚拟 `PreprocessOutput`：不复制或冒充新文件，只在 provenance 中记录原始来源，待原始
  Raw Artifact 建立后补 lineage；
- 历史文件、历史 manifest 和缺失文件：留给 R4.3 副本回填与健康报告。

## 7. 实施切片

### R4.2-A：Registry、schema 与安全存储底座

- 增加 Artifact、typed binding 和 lineage 模型与 Alembic revision；
- 增加 registry 服务、发布 token、补偿协议与稳定内部错误；
- 强化 `LocalFileStore` containment、同目录临时写入与原子发布；
- 建立 SQLite/PostgreSQL schema 对账、路径、symlink/reparse、校验和与故障注入测试；
- 不接入任何生产写入链，不改变现有 API。

**用户收益：** 先建立可独立验证的安全文件底座，后续接入某个模块失败时不会同时影响
其他行为学流程。

### R4.2-B：预处理首个影子写入

- 只接入新物化预处理视频和活动区域掩膜；
- 保留 `PreprocessOutput.file_path`、transformation、checksum 和响应结构；
- Artifact 回指 `PreprocessOutput`、`PreprocessRun` provenance 和 Raw 来源；
- 虚拟输出不复制文件；
- 增加发布成功、DB flush/commit 失败、掩膜失败和兼容响应测试；
- 运行预处理独立浏览器 E2E，再运行全量回归。

**用户收益：** 新生成的视频子单元开始具有统一编号和校验记录，同时分配界面和既有项目
完全不需要改变。

### R4.2-C：追踪、分析与绘图影子写入

- 追踪/分析和绘图分成两个互不重叠的文件所有权任务；
- 登记第 6.1 节其余实际文件，并关联实际 ObservationUnit、AnalysisResult 和绘图来源；
- manifest、ExperimentFile、FigureArtifact 与既有下载/列表响应继续双写兼容；
- 对部分文件写入、manifest/DB 同步失败和绘图多文件中途失败建立补偿测试；
- 分别运行 Barnes/统一工作流、绘图独立 E2E，再运行全量门禁。

**用户收益：** 新追踪、分析和图件可追溯到输入槽位与分析版本，单个文件损坏或保存失败
能够被准确识别，不再只依赖散落的绝对路径。

## 8. 接口与兼容契约

- REST：R4.2 不删除、不改名、不改变现有字段含义；Artifact 查询 API 只在独立设计和
  SDK/MCP 同步完成后新增。
- Python SDK：现有方法和返回结构不变；本阶段不要求调用方传 Artifact ID。
- MCP/Agent：现有工具不变，分析仍必须回指实际 ObservationUnit；不得从 Artifact 文件名
  推断实验语义。
- Web：现有页面和操作顺序不变；R4.2 不新增必须交互步骤。

如果后续新增 Artifact API，必须同时提供 REST、SDK、MCP 契约测试，并验证权限、稳定
错误和来源回指；不得只增加后端路由。

## 9. 自动化验收

### 9.1 R4.2-A

- 空 SQLite 和隔离 PostgreSQL 从 base 升级到 head；重复升级和 `alembic check` 通过；
- metadata 与迁移结构完全对账；
- 绝对路径、盘符、UNC、`..`、反斜杠、symlink/junction/reparse 越界全部拒绝；
- 临时与最终文件同目录，成功发布为原子 replace；
- hash/大小/MIME 正确，校验失败返回稳定错误；
- DB flush/commit 故障注入触发补偿，不能留下 final 或 temp 文件；
- 补偿不得删除非本任务文件。

### 9.2 R4.2-B/C

- 每种纳入文件均有 Artifact、binding、必要 lineage 和旧载体；
- Artifact 的 ObservationUnit/analysis revision 关系来自正式记录，不来自文件名；
- 虚拟输出不产生伪受管文件；
- 任一写入/登记失败不留下部分 DB 记录或孤儿文件；
- 旧 REST/SDK/MCP/manifest/下载响应保持兼容；
- 定向后端测试、修改模块独立 Playwright、后端全量、Web build 和 Playwright 全量通过。

## 10. 完成定义

R4.2 只有在 A、B、C 三个切片分别通过定向门禁，并最终通过完整后端、前端构建、模块独立
E2E、全量 Playwright 与 SQLite/PostgreSQL 迁移对账后才可提交用户验收。正式数据库和历史
Artifact 始终保持未修改；历史副本回填、读取切换和旧载体冻结分别属于 R4.3/R4.4。

## 11. R4.2-A 候选结果（2026-08-01）

R4.2-A 实现提交为 `7b1160e`。已完成 Artifact、typed binding、lineage、迁移
`20260801_0003`、受控本地存储、批次发布/补偿服务和定向故障测试，尚未接入任何生产
写入链。

验证结果：

- Artifact、存储、迁移和旧存储安全回归：`40 passed, 3 skipped`；
- 仓库根目录后端全量：`230 passed, 3 skipped, 1 warning`；
- PostgreSQL 17.10 隔离实例：专属升级用例通过，重复 upgrade 与 `alembic check` 无漂移，
  revision 为 `20260801_0003`，三张 Artifact 表存在；
- PostgreSQL 实例已停止，任务临时目录已删除；正式数据库未连接或修改。

三个跳过项是默认测试环境未配置 PostgreSQL，以及当前 Windows 权限无法创建 symlink；
真实 PostgreSQL 已另行执行，Windows junction/reparse point 用例实际通过。

## 12. R4.2-B 候选结果（2026-08-01）

R4.2-B 实现提交为 `237db5c`。新物化预处理视频和实际生成的活动区域掩膜已接入影子
登记；虚拟视频本身不复制、不登记，但虚拟输出实际生成的独立 mask 仍登记为真实
Artifact。旧 `PreprocessOutput.file_path`、`transformation.mask_path` 和 API 响应保持不变。

生产者现在直接写 Artifact UUID 叶目录内的 work 文件，registry 流式校验后同卷原子移动
为 final，不再把大视频写入系统临时盘后跨盘复制。一次 execute 的 Run/Output、Artifact、
binding、lineage 和文件发布统一 commit；失败时只补偿本次文件并删除精确空叶目录。

验证结果：

- Artifact + 预处理联合定向：`39 passed, 3 skipped, 1 warning`；
- 预处理独立 Playwright：`1 passed`；
- 后端全量：`237 passed, 4 skipped, 1 warning`；
- Web 生产构建：通过；
- Playwright 全量：`5 passed`。

现有范式、分配、追踪、绘图、REST、SDK 和 MCP 契约未改变；正式数据库和历史文件未
连接、迁移或修改。

## 13. R4.2-C 候选结果（2026-08-01）

删除兼容修正提交为 `bfba0eb`：Artifact 的项目、实验、逐鼠实验记录和创建者作用域在
旧主体删除后使用 `SET NULL` 保留审计记录；四类 typed binding 在旧主体删除后使用
`CASCADE` 删除绑定，但不删除 Artifact。

绘图 shadow 写入提交为 `f6de878`。一次 render 的 figure、data CSV、recipe JSON 和
statistics JSON 作为同一 registry 批次发布，每个实际文件单独登记并绑定原
`FigureArtifact`；可可靠定位的来源 AnalysisResult Artifact 建立 `derived_from` lineage。
原下载、列表、绝对 `file_path` 和 `FigureArtifact` 响应不变。删除数据集仍删除原物理
文件，同时保留并明确失效 shadow Artifact、清理 typed binding。

追踪/分析 shadow 写入提交为 `9d75fb2`。新生成的自动追踪 CSV、分析 review CSV、
本次自动追踪实际使用的 calibration mask 快照和 `indicator.csv` 分别登记；绑定来自
正式 AnalysisResult 和 ObservationUnit，只有 ObservationUnit 明确持有
`preprocess_output_id` 且本次确为自动追踪时才建立输入 lineage。manifest、旧 review
路径和 indicator 载体继续兼容。registry stage/commit 失败会补偿受管副本、回滚正式
结果，并逐字恢复本次运行前的 manifest/indicator，删除本次新 review/自动追踪文件。

轨迹预览和热图当前由 REST 请求在内存中动态编码，不存在持久文件；R4.2 不为它们伪造
Artifact。未来若改为持久输出，应按第 6.1 节逐文件登记。注入其他 LocalFileStore 的
旧工作流文件也只作为外部兼容载体跳过，当前 registry 不读取或冒充受管文件。

验证结果：

- 分析 shadow 专属测试：`4 passed`；绘图 shadow 与旧绘图联合测试：`8 passed`；
- 仓库级 pytest：`246 passed, 4 skipped, 1 warning`；
- PostgreSQL 17.10 全新临时实例：空库升级至 `20260801_0003`、`alembic check` 和
  Artifact 三表检查通过；端口关闭且临时目录清零；
- Web 生产构建通过（仅保留既有 chunk 大小警告）；Playwright 全量：`5 passed`。

正式数据库、历史 Artifact 和正式文件均未连接、迁移、回填或修改。

## 14. R4.2 用户验收（2026-08-01）

用户于 2026-08-01 明确确认 R4.2 验收通过。验收范围为本文件第 11–13 节记录的
R4.2-A/B/C 候选实现、兼容边界与自动化门禁结果；R4.3 的历史副本回填、健康报告和
权威读取切换不属于本次验收范围。

本次验收收口只更新版本记录并创建 annotated accepted 标签，不连接、迁移、stamp、
回填或修改正式数据库，不移动或修改历史文件，也不自动推送分支或标签。
