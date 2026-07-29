# BehaviorApp 机器学习训练平台文档索引

> 文档基线：v0.1  
> 日期：2026-07-29  
> 上游讨论计划：`../ML_TRAINING_AND_INFERENCE_PLATFORM_PLAN.md`

本目录把机器学习训练与推理平台的讨论结果固化为可开发、可验收的正式设计输入。
如本文档与 BehaviorApp 产品基线或模块开发契约冲突，以以下文件为最高约束：

1. `../PRODUCT_REQUIREMENTS_BASELINE_V2_3.md`
2. `../MODULE_DEVELOPMENT_CONTRACT.md`

## 核心文档

- [产品需求文档](PRODUCT_REQUIREMENTS_V0_1.md)
- [总体架构设计书](ARCHITECTURE_DESIGN_V0_1.md)
- [模块任务书索引](tasks/README.md)

## 模块任务书

1. [ML控制平面与任务调度](tasks/T01_ML_CONTROL_PLANE.md)
2. [Artifact与模型注册中心](tasks/T02_ARTIFACT_MODEL_REGISTRY.md)
3. [装置标定Worker](tasks/T03_CALIBRATION_WORKER.md)
4. [SLEAP姿态Worker](tasks/T04_POSE_WORKER.md)
5. [行为状态Worker](tasks/T05_STATE_WORKER.md)
6. [范式协议与指标引擎](tasks/T06_PROTOCOL_METRIC_ENGINE.md)
7. [训练中心前端](tasks/T07_TRAINING_CENTER_FRONTEND.md)
8. [桌面运行时与部署](tasks/T08_DESKTOP_DEPLOYMENT.md)
9. [REST、SDK与MCP接口](tasks/T09_API_SDK_MCP.md)
10. [测试、发布与逐范式验收](tasks/T10_TEST_RELEASE.md)

## 已固定的架构决策

- 普通用户首期不能从零创建任意范式；系统按 Barnes、OF、NOR、EPM、3CT
  分别交付完整流水线。
- 用户可以在固定范式契约下加入自己的数据并重新训练区域、姿态和状态模型。
- 训练中心属于 BehaviorApp 一级功能，不开发第二套用户产品。
- SAM、SLEAP及状态训练框架运行在独立 Sidecar/Worker 环境，主API不导入训练框架。
- 正式指标由版本化规则计算；学习模型主要输出标定、姿态和行为状态中间产物。
- 每个修改模块必须完成独立端到端测试；每个范式还必须完成全流程端到端测试。

