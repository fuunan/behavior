# 机器学习平台模块任务书索引

> 版本：0.1  
> 日期：2026-07-29

## 执行原则

1. 按依赖顺序实施，但允许在稳定契约下并行开发前端和Worker。
2. 每个模块使用自己的Feature Flag，未完成时不得影响现有经典流程。
3. 每个模块必须完成独立端到端测试后才能交给下游。
4. 模型训练成功不等于模块完成；必须覆盖评估、Artifact、失败诊断和版本追溯。
5. 每个范式仍需完成从ObservationUnit到绘图导出的整体端到端验收。

## 建议顺序

| 顺序 | 任务书 | 主要产物 |
| --- | --- | --- |
| 1 | [T01 控制平面](T01_ML_CONTROL_PLANE.md) | MLJob、Worker协议、虚拟Worker |
| 2 | [T02 Artifact与模型注册](T02_ARTIFACT_MODEL_REGISTRY.md) | Artifact Store、ModelVersion |
| 3 | [T07 训练中心前端](T07_TRAINING_CENTER_FRONTEND.md) | 页面骨架和任务可视化 |
| 4 | [T03 标定Worker](T03_CALIBRATION_WORKER.md) | Barnes辅助标定闭环 |
| 5 | [T04 姿态Worker](T04_POSE_WORKER.md) | SLEAP单鼠PoseArtifact |
| 6 | [T06 协议与指标](T06_PROTOCOL_METRIC_ENGINE.md) | Protocol、MetricRecipe |
| 7 | [T05 状态Worker](T05_STATE_WORKER.md) | 行为状态训练与推理 |
| 8 | [T08 桌面部署](T08_DESKTOP_DEPLOYMENT.md) | ML Runtime Manager |
| 9 | [T09 接口](T09_API_SDK_MCP.md) | REST、SDK、MCP一致能力 |
| 10 | [T10 测试发布](T10_TEST_RELEASE.md) | 发布门禁和逐范式E2E |

## 共用完成定义

- 代码、数据库迁移和schema完成；
- 用户可理解的错误信息完成；
- 日志不包含密钥和不受控绝对路径；
- 单元、集成、契约和独立E2E通过；
- REST、SDK、MCP能力一致或明确记录阶段性豁免；
- 文档和能力注册表更新；
- 不破坏经典追踪与已有范式E2E；
- 无未审查许可证或不可追溯模型进入正式发布。

