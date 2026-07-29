# T06：范式协议与指标引擎

> 优先级：P0  
> 依赖：现有InputSlotContract与分析器  
> 下游：全部正式范式发布

## 1. 目标

把实验设计语义、角色、派生区域、状态定义和指标公式固化为版本化协议，使最终科研
指标可解释、可复算，并与学习模型解耦。

## 2. 核心对象

### ParadigmProtocolVersion

- paradigm和schema version；
- InputSlotContract引用；
- 阶段、训练日、轮次结构；
- 装置目标和数量/拓扑约束；
- 派生区域规则；
- 角色槽位和赋值来源；
- 必需关键点；
- 状态谓词；
- 指标配方；
- 质量策略；
- 显示名称和单位。

### ProtocolRun

- 实验记录；
- 实际ObservationUnit；
- 角色赋值；
- 协议参数快照；
- 使用的Artifact；
- 运行时间和版本。

### MetricRecipeVersion

- 输入字段；
- 公式或受限算子DAG；
- 缺失值策略；
- 聚合层级；
- 单位；
- 输出metric key；
- 质量依赖。

## 3. 设计规则

- 协议是数据和规则，不是神经网络；
- 角色不得从文件名、目录名或图像推断；
- 中央区、嗅探区、社交区等优先由硬规则派生；
- 公式只能使用白名单算子，不直接执行用户任意代码；
- 协议变化生成新版本；
- 历史结果绑定原协议版本；
- 普通用户首期不能创建任意新范式；
- 开发者新增范式必须满足模块开发契约。

## 4. 首期算子

- inside、outside、distance、angle、orientation；
- enter、exit、first_occurrence；
- duration、count、sum、mean、median、min、max；
- path_length、speed；
- ratio、difference、preference_index；
- temporal_window、minimum_bout、merge_gap；
- 按阶段、轮次和ObservationUnit聚合。

## 5. 实施任务

1.定义协议和配方schema；
2.实现版本、发布和迁移；
3.实现受限DAG验证器；
4.实现派生区域引擎；
5.实现空间和时序状态算子；
6.实现MetricArtifact与QualityReport；
7.把五个现有范式映射到协议；
8.实现协议差异查看；
9.实现旧分析器等价性对照；
10.提供开发者校验命令。

## 6. 独立端到端测试

以固定CalibrationArtifact和PoseArtifact运行旷场协议，生成中央/外围占用、进入次数、
距离和速度；修改中央区规则并发布新协议版本，重新运行生成新结果，旧结果仍读取旧
协议并保持数值不变。

Barnes附加测试必须验证逃生洞由ProtocolRun角色赋值，而非模型预测。

## 7. 完成门槛

- 协议schema版本化；
- 公式可复算且禁止任意代码；
- 五个范式均能表达输入、角色和指标；
- 旧结果不受新协议影响；
- API、SDK、MCP可读取协议能力；
- 独立E2E与逐范式E2E通过。
