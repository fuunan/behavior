# T04：SLEAP姿态Worker

> 优先级：P0  
> 首个场景：Barnes单鼠  
> 依赖：T01、T02、活动区域掩膜

## 1. 目标

建立与BehaviorApp主环境隔离的SLEAP训练和推理闭环，并统一转换为PoseArtifact。
完成单鼠Barnes后扩展到多鼠身份和社会行为。

## 2. 首版骨架候选

```text
nose
left_ear
right_ear
neck
body_center
left_hip
right_hip
tailbase
tail_mid
tail_tip
```

骨架必须版本化。各范式声明最低关键点集合，不要求所有分析都使用全部关键点。

## 3. 范围

- 从ObservationUnit抽帧；
- 关键点和instance标注；
- SLEAP训练、验证和推理；
- 轨迹身份、置信度和校正；
- 活动区域掩膜自动使用；
- SLEAP原生产物归档；
- PoseArtifact转换；
- 单鼠与多鼠模型能力声明。

## 4. 输入输出

输入：

- 标准视频子单元；
- 时间裁剪和活动区域掩膜；
- SkeletonVersion；
- ModelVersion；
- 推理阈值。

输出：

- SLEAP原生产物；
- PoseArtifact；
- 缺失率、置信度、身份切换和跳点质量报告；
- 动态预览所需索引。

## 5. 关键规则

- 每个ObservationUnit独立推理；
- 不拼接不同轮次形成正式轨迹；
- track_id不自动等于实验小鼠身份；
- 低置信度点保留原始值和visible状态；
- 坐标记录原图/裁剪/标准化coordinate space；
- 外部追踪CSV仍作为高级替代来源；
- 所有来源进入统一轨迹QC。

## 6. 实施任务

1. 固化SLEAP独立环境和Worker镜像；
2.实现pose.train、pose.evaluate、pose.infer；
3.实现SkeletonVersion和标注转换；
4.实现视频、掩膜和时间范围输入；
5.实现SLEAP到PoseArtifact转换；
6.实现单鼠轨迹校正；
7.实现多instance数据模型；
8.接入现有TrajectoryReviewPlayer；
9.实现模型包和运行环境manifest；
10.完成Barnes单鼠全部轮次E2E。

## 7. 评估

- 像素和真实尺度关键点误差；
- PCK或等价归一化准确率；
- 低置信度和漏检比例；
- 时间跳点率；
- 多鼠身份切换率；
- 速度和轨迹长度与人工真值偏差；
- 不同遮挡、光照和装置分层结果。

## 8. 独立端到端测试

从一只已分配Barnes小鼠的一个ObservationUnit抽帧、标注小数据集、执行短训练或固定
测试模型推理，生成PoseArtifact和动态轨迹预览；人工修正一段关键点后保存新修订，
原始推理保持可读取。

## 9. 完成门槛

- 主API环境不导入SLEAP；
- PoseArtifact契约测试通过；
- 每轮独立；
- 掩膜、时间范围和原视频引用正确；
- Worker失败不影响主App；
- 单鼠独立E2E通过后才进入多鼠开发。
