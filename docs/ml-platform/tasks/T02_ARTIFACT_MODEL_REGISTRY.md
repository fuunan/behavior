# T02：Artifact Store与模型注册中心

> 优先级：P0  
> 依赖：T01  
> 下游：T03、T04、T05、T06、T10

## 1. 目标

建立模块间唯一合法的数据交换方式，并实现不可变模型版本、评估和范式流水线绑定。

## 2. 范围

- Artifact元数据、引用关系、校验值和存储适配器；
- 本机`data/ml/`存储；
- 服务器共享卷适配器接口；
- Dataset、DatasetVersion、Model、ModelVersion；
- EvaluationRun；
- ParadigmPipelineRelease；
- 模型包导入、校验、发布、激活和回滚。

## 3. Artifact类型

首期至少支持：

- source_image；
- extracted_frame；
- segmentation_annotation；
- keypoint_annotation；
- temporal_annotation；
- dataset_manifest；
- training_log；
- model_package；
- evaluation_report；
- calibration；
- pose；
- behavior_state；
- metric；
- quality_report。

## 4. 关键规则

- 数据库保存storage key，不保存客户端绝对路径；
- 上传结束后服务端计算SHA-256；
- 相同内容可去重，但权限和来源引用分别保留；
- 冻结DatasetVersion后样本集合不可修改；
- published ModelVersion不可修改；
- Artifact仍被正式结果引用时不可物理删除；
- 模型包必须声明runtime、schema、许可证和来源；
- 禁止未经审查的任意可执行反序列化。

## 5. 实施任务

1. 实现Artifact、ArtifactLink和StorageBackend；
2. 实现流式上传、下载、校验和范围读取；
3. 实现项目权限与内部Worker临时token；
4. 实现Dataset和冻结版本；
5. 实现ModelVersion manifest校验；
6. 实现EvaluationRun和人工审批；
7. 实现PipelineRelease依赖解析；
8. 实现激活和回滚审计；
9. 实现未引用临时Artifact清理；
10. 提供SDK和测试fixture构建器。

## 6. 独立端到端测试

创建项目数据集，上传两张图片和标注，冻结DatasetVersion；虚拟训练任务上传模型包
和评估报告；审核后发布ModelVersion，绑定测试PipelineRelease并激活；下载所有产物
验证checksum；回滚到上一发布版本。

异常场景：

- checksum不一致；
- manifest缺失schema或许可证；
- 冻结后修改数据集；
- 删除仍被正式结果引用的Artifact；
- 跨项目越权下载；
- 恶意或不支持模型格式。

## 7. 完成门槛

- 本机存储E2E通过；
- 数据库只出现storage key；
- 模型包可完全重建运行输入；
- 发布和回滚具备审计记录；
- 删除策略不会破坏历史分析；
- SQLite/PostgreSQL兼容。
