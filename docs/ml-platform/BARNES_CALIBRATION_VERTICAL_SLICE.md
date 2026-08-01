# Barnes 辅助标定纵向切片

状态：阶段五实现基线（2026-08-01）

## 输入槽位契约

该切片不新增实验范式，也不创建第二套实验记录。它使用现有 `ExperimentMouse` 和
`ObservationUnit`，要求用户显式选择同一条逐鼠 Barnes 实验记录中的一个或多个
`ObservationUnit`，创建版本化 `MlDataset`：

- 槽位：`calibration_observation`，标签“Barnes 标定观测单元”；
- 必填，至少一个、上限由用户选择的训练集版本承担；角色只接受 `focal`；
- 允许的维度为 `session_number`、`trial_number`，输入类型为已分配视频子单元；
- 数据集保存 ObservationUnit ID、帧 0 的技术样本引用和来源元数据，不从文件名写入
  小鼠、阶段、训练日、轮次或逃生洞语义；
- 数据集必须先冻结，训练必须至少有一条 `confirmed` 人工标注。

模型建议只创建 `suggested` 标注。`target_hole` 永远由用户在确认请求中提供；只有
确认接口同时写入正式 Barnes 标定、确认 Artifact 和审计来源后，经典 Barnes 分析才
能消费这份标定。推理输出同样保持待确认状态，并写入新的推理复核数据集版本，不
修改已经冻结的训练数据集。

## 闭环对象

`MlDataset → MlAnnotation → AnalysisJob/Attempt → MlModelVersion → Artifact → MlInferenceRun`

训练、评估和推理由独立的 Barnes ML Worker dispatch；单机使用 builtin CPU Worker，
服务器使用 Celery Worker。主 API 不导入 SLEAP、CUDA 或训练框架，经典分析与 ML 任务
使用独立 `job_type` 和 Artifact 记录隔离。

## 接口与验收场景

- REST：`/api/v1/ml/capabilities`、`/api/v1/ml/workers`，以及
  `/api/v1/barnes/experiments/{id}/ml/...` 的数据集、建议、确认、训练、评估、发布、
  推理和任务接口；
- Python SDK：`client.ml` 与 `client.barnes.ml`；
- MCP：`get_barnes_ml_contract`、`create_barnes_ml_dataset`、建议/确认、训练、评估、
  发布和推理工具；
- 独立 E2E：显式选择 ObservationUnit → 生成无 target hole 的建议 → 人工设置并确认
  target hole → 冻结数据集 → Worker 训练/评估 → 发布 → Worker 推理 → 读取预测
  Artifact，并验证经典 Barnes 分析链路不被改变。
