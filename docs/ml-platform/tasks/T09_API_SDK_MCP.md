# T09：REST、Python SDK与MCP接口

> 优先级：P1  
> 依赖：T01、T02、T06  
> 约束：三种接口语义一致

## 1. 目标

让正式前端、自动化脚本和Agent能够使用同一训练、发布和推理能力，并共享权限、
默认值、状态机和错误代码。

## 2. REST资源

```text
GET  /api/v1/ml/capabilities
GET  /api/v1/ml/workers
POST /api/v1/ml/datasets
POST /api/v1/ml/datasets/{id}/versions
POST /api/v1/ml/dataset-versions/{id}/freeze
POST /api/v1/ml/jobs
GET  /api/v1/ml/jobs/{id}
POST /api/v1/ml/jobs/{id}/cancel
POST /api/v1/ml/jobs/{id}/retry
GET  /api/v1/ml/models
GET  /api/v1/ml/model-versions/{id}
POST /api/v1/ml/model-versions/{id}/publish
POST /api/v1/ml/pipeline-releases
POST /api/v1/ml/pipeline-releases/{id}/activate
POST /api/v1/ml/inference-runs
```

内部Worker路由单独命名和认证。

## 3. SDK能力

```python
client.ml.capabilities()
client.ml.create_dataset(...)
client.ml.freeze_dataset_version(...)
client.ml.start_training(...)
client.ml.wait_job(...)
client.ml.evaluate_model(...)
client.ml.publish_model(...)
client.ml.create_pipeline_release(...)
client.ml.activate_pipeline_release(...)
client.ml.run_inference(...)
```

SDK不得要求用户轮询内部数据库字段，应提供稳定状态和等待助手。

## 4. MCP能力

- 列出ML能力和Worker；
- 创建数据集和抽帧任务；
- 启动训练/评估；
- 查询任务和错误；
- 列出模型与发布；
- 发起正式推理；
- 读取评估摘要和结果Artifact。

高风险动作：

- 发布模型；
- 激活或回滚流水线；
- 删除数据集或Artifact；
- 取消他人任务。

这些动作必须遵守现有权限和确认策略。

## 5. 统一错误模型

```text
code
message
stage
retryable
suggested_action
details
trace_id
```

典型错误：

- worker_unavailable；
- runtime_incompatible；
- artifact_checksum_mismatch；
- dataset_not_frozen；
- insufficient_gpu_memory；
- license_not_approved；
- evaluation_gate_failed；
- pipeline_dependency_incompatible。

## 6. 实施任务

1.冻结OpenAPI schema；
2.定义统一错误和状态枚举；
3.实现SDK；
4.实现MCP工具；
5.实现能力注册表；
6.实现幂等键；
7.生成接口示例；
8.添加权限矩阵；
9.添加兼容性测试；
10.更新README和Agent说明。

## 7. 独立端到端测试

分别通过REST、SDK和MCP创建同类虚拟训练任务，确认任务参数、默认值、状态、错误和
最终Artifact一致；通过任一接口发布的模型能被另外两个接口读取。

## 8. 完成门槛

- 接口能力矩阵完整；
- OpenAPI、SDK和MCP契约测试通过；
- 无仅前端可用的核心能力；
- 错误代码稳定；
- 高风险操作受权限控制；
- API版本兼容策略明确。
