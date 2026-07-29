# BehaviorApp 机器学习训练与推理平台总体架构设计书

> 文档版本：0.1  
> 状态：开发基线草案  
> 日期：2026-07-29

## 1. 架构目标

本设计在保持 BehaviorApp 单机可用和现有科研工作流的前提下，引入可独立升级的
机器学习训练与推理能力。架构必须同时适配：

- Windows单机SQLite部署；
- Windows本机NVIDIA GPU；
- 局域网共享GPU Worker；
- FastAPI/Postgres/Redis/Celery服务器部署。

## 2. 架构决策

### ADR-001：一个产品，多个运行时

训练中心集成现有 React/FastAPI 产品；重型计算采用独立 Sidecar/Worker。拒绝第二
套用户产品，也拒绝将所有训练框架装入主API环境。

### ADR-002：数据库是控制状态权威来源

任务、版本、租约和发布状态必须持久化。内存任务只用于唤醒和加速，不作为唯一事实。

### ADR-003：Artifact而不是路径连接模块

模块之间传递 Artifact ID、schema和checksum。单机路径和服务器对象存储由
Artifact Store适配器解析。

### ADR-004：正式结果由版本化流水线发布产生

训练成功不能直接进入生产。只有激活的 `ParadigmPipelineRelease` 可以用于正式分析。

### ADR-005：逐层可复核

Calibration、Pose、State、Metric均为独立Artifact。任何一层可以单独重新运行，
下游结果形成新修订。

## 3. 系统上下文

```mermaid
flowchart LR
    U["研究人员"] --> DESKTOP["PySide6桌面壳"]
    DESKTOP --> WEB["React应用"]
    WEB --> API["FastAPI控制平面"]
    API --> DB["SQLite / PostgreSQL"]
    API --> STORE["Local / S3 Artifact Store"]
    API --> SCHED["ML Scheduler"]
    SCHED --> CAL["Calibration Worker"]
    SCHED --> POSE["SLEAP Pose Worker"]
    SCHED --> STATE["State Worker"]
    API --> METRIC["Protocol + Metric Engine"]
    API --> SDK["Python SDK / MCP"]
```

## 4. 逻辑组件

### 4.1 ML控制平面

职责：

- 数据集、标注和划分管理；
- 任务创建、排队、租约、取消和重试；
- Worker能力注册与心跳；
- 模型评估、注册、审批、激活和回滚；
- 范式流水线发布；
- 权限、审计和API。

主模块建议：

```text
backend/app/ml/
├─ api/
├─ models/
├─ schemas/
├─ services/
├─ scheduler/
├─ artifacts/
├─ registry/
└─ security/
```

### 4.2 Artifact Store

接口：

```text
put(stream, metadata) -> ArtifactRef
open(artifact_id) -> stream
materialize(artifact_id, workspace) -> local_path
verify(artifact_id) -> checksum_result
delete_if_unreferenced(artifact_id)
```

存储层不得改变Artifact身份。数据库至少保存：

- id、project_id、artifact_type；
- storage_key、checksum、size、mime_type；
- schema_name、schema_version；
- source_artifact_ids；
- creator_job_id、model_version_id；
- metadata和创建时间。

### 4.3 Worker

Worker是无业务数据库权限的计算代理：

1. 注册 `runtime_id`、版本和能力；
2. 领取兼容任务并获得租约；
3. 下载输入Artifact；
4. 在隔离工作目录执行；
5. 定期续租和报告进度；
6. 上传输出、日志和评估报告；
7. 幂等提交完成。

Worker不得自行决定实验角色、正式指标或模型激活。

### 4.4 范式协议与指标引擎

`ParadigmProtocolVersion`包含：

- 输入槽位和就绪条件；
- 静态标定目标；
- 派生区域；
- 实验角色槽位；
- 必需关键点；
- 状态定义和阈值；
- 指标配方；
- 质量规则；
- 输出schema。

指标引擎读取已固定版本的Artifact和协议，输出MetricArtifact与QualityReport。

### 4.5 训练中心前端

页面：

- `/training`：总览和Worker能力；
- `/training/datasets`：数据集与版本；
- `/training/calibration`：区域标注与训练；
- `/training/pose`：骨架和关键点；
- `/training/states`：时间轴状态；
- `/training/runs`：任务和日志；
- `/training/models`：模型注册与评估；
- `/training/releases`：范式流水线绑定和验收。

## 5. 核心数据模型

```mermaid
erDiagram
    DATASET ||--o{ DATASET_VERSION : has
    DATASET_VERSION ||--o{ SAMPLE : contains
    SAMPLE ||--o{ ANNOTATION : labeled
    DATASET_VERSION ||--o{ TRAINING_RUN : trains
    TRAINING_RUN ||--o{ EVALUATION_RUN : evaluates
    TRAINING_RUN ||--o| MODEL_VERSION : produces
    MODEL_VERSION }o--o{ PIPELINE_RELEASE : bound_to
    PARADIGM_PROTOCOL_VERSION ||--o{ PIPELINE_RELEASE : configures
    PIPELINE_RELEASE ||--o{ INFERENCE_RUN : executes
    ML_WORKER ||--o{ ML_JOB : leases
    ML_JOB ||--o{ ARTIFACT : produces
```

### 5.1 建议实体

- `MLDataset`
- `MLDatasetVersion`
- `MLSample`
- `MLAnnotation`
- `MLJob`
- `MLJobAttempt`
- `MLWorker`
- `MLWorkerHeartbeat`
- `TrainingRun`
- `EvaluationRun`
- `Model`
- `ModelVersion`
- `ParadigmProtocol`
- `ParadigmProtocolVersion`
- `ParadigmPipelineRelease`
- `Artifact`
- `ArtifactLink`
- `InferenceRun`
- `QualityReport`

### 5.2 不可变性

- DatasetVersion冻结后不可变；
- ModelVersion发布后不可变；
- ProtocolVersion发布后不可变；
- PipelineRelease发布后不可变；
- Artifact内容改变即产生新Artifact；
- 激活状态可以切换，但必须保存审计记录。

## 6. Artifact契约

### 6.1 CalibrationArtifact

```text
observation_unit_id
reference_canvas
arena_geometry
physical_regions[]
objects[]
landmarks[]
derived_regions[]
scale
model_prediction
user_revision
model_version
schema_version
```

### 6.2 PoseArtifact

```text
observation_unit_id
frame
time_sec
track_id
subject_id
role
keypoint
x
y
confidence
visible
coordinate_space
model_version
skeleton_version
```

### 6.3 BehaviorStateArtifact

```text
observation_unit_id
track_id
state_key
frame_or_start_stop
probability
thresholded_value
detector_version
definition_version
postprocessing_version
```

### 6.4 MetricArtifact

```text
experiment_record_id
observation_unit_ids[]
metric_key
display_name
value
unit
aggregation_level
source_artifact_ids[]
pipeline_release_id
recipe_version
```

## 7. 任务协议

### 7.1 状态机

```text
created -> queued -> leased -> running -> validating -> completed
                       |          |             |
                       +----------+-------------+-> failed
                       +--------------------------> canceled
```

### 7.2 租约

- Worker领取任务时生成租约token和到期时间；
- Worker定期续租；
- 租约过期后任务可重新排队；
- 同一attempt完成接口必须幂等；
- 迟到Worker不得覆盖已成功的新attempt；
- 取消任务设置数据库标志，Worker轮询并安全停止。

### 7.3 能力匹配

任务声明：

- job_type；
- runtime_id范围；
- GPU/CPU；
- 最低显存、内存、临时磁盘；
- 输入和输出schema；
- 优先级和项目配额。

Worker声明：

- runtime_id/version；
- task_types；
- device和显存；
- 支持schema；
- 当前负载。

## 8. 模型注册与发布

### 8.1 模型状态

```text
draft -> training -> evaluated -> validated -> published -> retired
```

### 8.2 模型包

禁止只登记一个裸权重路径。模型包包含manifest、权重、schema、预处理、后处理、
运行时、数据集、评估、许可证和checksums。

### 8.3 流水线发布

```text
draft
  -> dependency_checked
  -> e2e_testing
  -> approved
  -> activated
  -> retired
```

同一范式同一部署通道只允许一个默认激活版本，但历史版本保持可读取和可重分析。

## 9. 部署架构

### 9.1 Windows默认版

```text
BehaviorApp.exe
├─ PySide6 WebView
├─ FastAPI local process
├─ SQLite
├─ Local Artifact Store
└─ optional ML Runtime Manager
```

无ML Runtime Pack时经典流程继续工作。

### 9.2 Windows GPU版

```text
BehaviorApp Core
ML Runtime Pack/
├─ calibration-runtime/
├─ sleap-runtime/
└─ state-runtime/
```

Runtime Manager通过QProcess启动、健康检查并关闭Worker。每个运行时具有独立锁文件。

### 9.3 局域网Worker

远程Worker通过HTTPS注册。主App上传必要Artifact，不暴露本地绝对路径或完整数据库。

### 9.4 服务器版

```text
nginx
api
postgres
redis
artifact-store
calibration-worker
pose-worker
state-worker
```

API镜像保持CPU可启动；GPU镜像固定CUDA和框架版本。

## 10. 安全设计

- Worker使用短期scope token；
- job token仅能读取指定输入并写入指定输出；
- 上传后服务端重新计算checksum；
- 模型导入限制格式、大小和来源；
- 不信任可执行序列化文件；
- 项目权限在控制平面校验；
- 日志清除token、本机绝对路径和敏感元数据；
- 原始视频默认不上传到第三方服务。

## 11. 可观测性与恢复

每个任务记录：

- requested/actual runtime；
- Worker和设备信息；
- 开始、心跳、结束时间；
- 阶段和进度；
- 输入输出Artifact；
- 日志Artifact；
- 错误代码和可操作建议；
- 重试次数；
- 模型、代码和环境版本。

API重启后从数据库恢复queued/running任务；失联租约超时后重新排队。不得仅依赖
Python内存中的任务字典。

## 12. API边界

建议REST资源：

```text
/api/v1/ml/capabilities
/api/v1/ml/workers
/api/v1/ml/jobs
/api/v1/ml/datasets
/api/v1/ml/annotations
/api/v1/ml/training-runs
/api/v1/ml/evaluations
/api/v1/ml/models
/api/v1/ml/pipeline-releases
/api/v1/ml/artifacts
/api/v1/ml/inference-runs
```

Worker内部接口使用单独认证和路由，不复用普通用户令牌。

## 13. 测试架构

### 13.1 分层测试

- 契约测试：schema、状态机、幂等、版本不可变；
- Worker测试：固定小样本输入到标准Artifact输出；
- API集成：权限、任务、租约、取消、恢复；
- 前端E2E：数据集、标注、训练、发布；
- 范式E2E：分配视频到结果、绘图和导出；
- 部署测试：无GPU、GPU、Worker失联、API重启和回滚。

### 13.2 模块独立端到端

任何模块修改都必须运行该模块独立E2E。不能只依赖整个流水线通过来证明模块正确。

## 14. 迁移策略

1. 新增通用Artifact和MLJob，不立即替换现有AnalysisBatch；
2. 通过虚拟Worker完成协议闭环；
3. Barnes Calibration Worker作为首个真实Worker；
4. 接入SLEAP并转换为PoseArtifact；
5. 新指标引擎同时读取新Artifact和必要旧追踪CSV；
6. 完成等价性测试后逐步废弃仅传递本机CSV路径的接口；
7. 服务器Celery通过调度适配器接入同一持久化任务协议。

## 15. 代码与发布边界

```text
backend/app/ml/
backend/ml_workers/
backend/app/paradigms/
web/src/pages/training/
web/src/components/training/
desktop/ml_runtime_manager.py
sdk/ml.py
deploy/ml-workers/
data/ml/
```

正式开发前更新 `docs/PROJECT_STRUCTURE.md`，并确保主API不导入Worker训练依赖。
