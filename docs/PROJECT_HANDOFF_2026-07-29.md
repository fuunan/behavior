# MouseTrack / BehaviorApp 项目总交接文档

更新时间：2026-07-29  
实际开发目录：`D:\app\BehaviorApp`  
GitHub：`https://github.com/fuunan/behavior`  
当前分支：`codex/refactor-r3-2`
已推送基线提交：`0044761410ea3e10361d81670c887f33e33edc68`  
适用对象：接手项目的新对话、开发者或其他 AI Agent

> 本文是当前最高优先级交接材料。早期交接、历史讨论和归档文档可能已经过时。
> 接手者应优先相信 `AGENTS.md`、冻结需求、本文、ML 平台 0.7 计划和当前代码。

## 1. 一页结论

BehaviorApp 已经不是原型脚本，而是一个中等规模、业务复杂度偏高的单机动物行为学
工作站。当前主链路为：

```text
Raw 素材库
  → 独立视频预处理
  → 用户确认小鼠/实验记录/输入槽位
  → 装置区域标定
  → 自动追踪与分析
  → 轨迹质量复核
  → 分析修订
  → 统计绘图与导出
```

当前支持五种固定范式：

- 旷场（OF）；
- 新物体识别（NOR）；
- 十字高架（EPM）；
- 三箱社交（3CT）；
- Barnes 迷宫（BARNES）。

当前正式产品代码约 3.65 万行，测试代码约 8200 行，包含约 116 个 API 路由、
26 个数据库模型和 11 个 React 页面。

最近完成的关键工作：

1. BehaviorApp v2 当前版本已经整理并推送 GitHub；
2. 新的 ML 训练与推理平台需求文档、架构设计书和 10 份模块任务书已经完成；
3. Barnes 浏览器流程已修复并通过独立端到端测试；
4. 后端全量自动化测试为 `184 passed`；
5. 前端生产构建成功；
6. 全量 Playwright 浏览器端到端测试为 `5 passed`；
7. 已确认后续采用“有边界的风险收敛 → Barnes 区域标定纵向切片 →
   SLEAP 单鼠 → SLEAP 多鼠”的推进顺序。

当前最重要的判断：

- 不要先做全仓库大重构；
- 不要不处理结构风险就直接叠加完整 ML 平台；
- 先用一个开发迭代拆出 ML 接入必经的稳定边界；
- 随后立即用 Barnes 区域标定跑通训练平台的第一条纵向切片。

## 2. 新对话开始前必须阅读

修改任何范式、预处理、分析、绘图或 ML 接入代码前，必须依次阅读：

1. `AGENTS.md`
2. `docs/PRODUCT_REQUIREMENTS_BASELINE_V2_3.md`
3. `docs/MODULE_DEVELOPMENT_CONTRACT.md`
4. 本文
5. `docs/ML_TRAINING_AND_INFERENCE_PLATFORM_PLAN.md`
6. `docs/ml-platform/PRODUCT_REQUIREMENTS_V0_1.md`
7. `docs/ml-platform/ARCHITECTURE_DESIGN_V0_1.md`
8. `docs/ml-platform/tasks/README.md`

ML 平台持续讨论计划当前为 `0.7`。该计划仍是开发基线草案；在用户确认最终版本前，
不得一次性启动全部 ML 模块开发。

## 3. 不可违反的产品决策

### 3.1 单机优先

- 当前主要面向独立研究人员；
- 默认本机运行，不要求登录；
- 用户视频和研究数据不上传；
- 局域网 GPU Worker 和服务器部署属于兼容扩展，不得破坏单机模式。

### 3.2 小鼠实验记录是正式归档主轴

正式数据关系为：

```text
项目
  → 小鼠
  → 逐鼠实验记录
  → ObservationUnit 输入槽位
  → Artifact
  → 分析修订
  → 统计就绪结果
```

不得恢复为“文件夹名/文件名自动决定正式实验语义”的旧逻辑。

### 3.3 预处理与实验语义分离

- 预处理只产生来源清楚、用户可辨认的视频子单元；
- 小鼠、阶段、训练日、轮次和角色由用户在分配步骤确认；
- 文件名识别只能生成草稿，不能直接写入正式实验记录；
- 默认分析输入来自已经分配的标准视频，不要求用户重复上传 CSV；
- CSV 追踪数据只能作为高级导入、兼容或诊断入口，不能成为默认主流程。

### 3.4 每轮保持独立

- 每个 ObservationUnit 独立追踪、独立分析、独立产生结果；
- 不把同一小鼠多个训练轮次拼接为一条正式轨迹；
- 每个结果必须回指阶段、训练日、轮次、槽位和视频来源；
- 同一小鼠多次实验和实验内多轮数据由明确规则进入绘图。

### 3.5 结果必须可计算、可追溯

- 不允许只保存截图或不可复算的汇总值；
- Artifact 必须记录算法、模型、参数和输入版本；
- 重跑产生新分析修订，不覆盖历史结果；
- 轨迹质量提示不阻塞结果保存，但必须明确显示；
- 用户人工修正必须留下新版本和审计记录。

### 3.6 修改模块必须独立端到端测试

用户已经明确要求：

> 之后测试都要对修改的模块进行单独的端到端测试。

因此每次修改某个范式或处理模块，必须先运行该模块自己的 E2E，再运行全量回归。
不能只用全量测试中的偶然覆盖代替独立验收。

## 4. 当前代码和目录边界

```text
BehaviorApp/
├─ backend/       FastAPI、数据库、领域服务、分析和追踪
├─ web/           React 前端与 Playwright E2E
├─ desktop/       Windows 单机桌面壳
├─ bioplot/       科研绘图内核
├─ sdk/           Python SDK
├─ scripts/       CLI、诊断、迁移和批处理工具
├─ tests/         跨模块单元与集成测试
├─ docs/          当前需求、架构、任务和历史归档
├─ deploy/        未来服务器部署配置
├─ data/          本地数据库、运行产物和日志，不进入 Git
├─ raw/           原始视频素材，不进入 Git
└─ legacy/        历史版本和独立原型，不参与正式构建
```

正式代码规模：

| 区域 | 约代码行数 |
|---|---:|
| `backend/` 正式服务 | 16,200 |
| `web/src/` | 9,700 |
| `bioplot/` 正式内核 | 7,200 |
| `scripts/` | 2,100 |
| `sdk/` | 830 |
| `desktop/` | 460 |

历史归档约 2.6 万行，不应计入当前产品实现，也不应被测试发现或运行时导入。

## 5. 当前架构风险

项目当前风险不是缺少目录，而是部分核心职责仍然集中：

- `backend/app/api/v1/workflows.py` 超过 2000 行；
- `backend/app/services/preprocessing_service.py` 超过 1700 行；
- `backend/app/api/v1/agent.py` 超过 1200 行。

典型问题：

1. API 层同时承担来源解析、任务编排和部分 Artifact 逻辑；
2. 视频来源可能来自预处理分配、统一清单、Barnes 专用导入或 ObservationUnit metadata；
3. 同一种 Artifact 的寻找逻辑容易被不同页面分别实现；
4. 在这些文件中直接叠加 MLJob、ModelVersion、Worker 租约和推理发布会提高回归风险。

推荐策略是“按 ML 接入路径拆边界”，不是按文件大小机械切分。

## 6. Barnes 当前状态

### 6.1 已完成的流程修复

Barnes 当前浏览器主流程已经能够完成：

```text
创建项目和小鼠
  → 新建 Barnes 实验记录
  → 读取视频文件夹
  → 确认分配
  → 逐鼠标定
  → 保存逃生洞和标尺
  → 自动追踪与分析
  → 轨迹质量预览
  → 查看最终指标、静态轨迹图和热度图
```

本轮修复的真实缺陷：

1. Barnes 专用导入将视频物化到 `barnes_manifest.json`，统一自动追踪却只读取
   `workflow_manifest.json`；
2. 导入视频没有完整写入 ObservationUnit metadata，导致已分配视频无法被默认
   自动追踪发现；
3. 标定背景帧和结果预览同样只查统一清单，导致最终轨迹图和热度图返回 404；
4. Barnes 初始追踪锚点使用标定画布坐标，但没有缩放到原视频坐标；
5. 预处理和 Barnes E2E 仍使用旧界面选择器或旧 CSV 默认流程。

当前实现已统一使用 ObservationUnit metadata 作为正式回退来源，并保存：

- `stored_path`
- `source_path`
- `fps`
- `frame_count`
- `width`
- `height`
- `duration_sec`

追踪算法版本已经更新为：

```text
bgdiff-continuity-keypoints-v17-barnes-dark-subject-scaled-anchor
```

### 6.2 尚未宣称解决的内容

- 用户指出的逃生洞标记误差暂时不是当前最高优先级；
- 真实视频背景、洞口、反光和装置边缘仍可能影响经典背景差分；
- 合成 E2E 通过不等于所有真实 Barnes 视频达到科研质量；
- 项目 22 的全部真实 Barnes 数据没有在本次交接中重新批量分析；
- 不要把“流程已跑通”描述为“真实数据算法问题全部解决”。

经典背景差分必须继续作为可用回退，但未来高质量追踪主要依赖 SLEAP 等姿态模型。

## 7. 机器学习平台已形成的结论

### 7.1 产品形态

- 训练中心集成到现有 BehaviorApp，作为一级功能；
- 不开发第二套面向用户的独立产品；
- SLEAP、SAM/分割模型和状态训练运行在独立 Worker/Sidecar 环境；
- BehaviorApp 主环境不直接安装全部训练框架；
- 默认支持桌面 CPU、单机 GPU、局域网 GPU Worker 和服务器四种部署档位。

### 7.2 学习组件与确定性组件

学习组件：

1. 区域/装置标定模型；
2. SLEAP 姿态追踪模型；
3. 必须依赖学习的行为状态模型。

确定性组件：

1. 实验协议和角色语义；
2. 指标计算、质控和绘图配方。

不训练一个从视频直接输出全部科研指标的黑盒模型。

### 7.3 第一条纵向切片

第一条 ML 平台纵向切片建议选择 Barnes 区域标定：

```text
加入图片
  → 按 Barnes 模板标注
  → 建立数据集版本
  → 启动训练或基础模型基准
  → 注册模型版本
  → 生成自动标定建议
  → 用户确认或修正
  → 保存正式 CalibrationArtifact
  → 将修正重新沉淀为训练样本
```

选择理由：

- 任务比时序姿态和多鼠身份保持更简单；
- 可以先验证数据集、任务、Worker、模型注册、发布和 Artifact 全链路；
- 直接复用现有 Barnes 标定编辑器；
- 即使模型效果尚不理想，也能安全回退人工标定；
- 平台契约稳定后再接 SLEAP，风险更低。

## 8. 推荐的下一阶段实施顺序

### 阶段 -1：有边界的风险收敛

建议用一个开发迭代完成，不进行全仓库重写。

目标：

1. 从 `workflows.py` 拆出视频来源解析；
2. 拆出标定背景帧和分析 Artifact 寻址；
3. 将任务编排与 HTTP 路由分开；
4. 分离预处理媒体操作、产物登记和实验分配职责；
5. 保持 `agent.py` 只做 REST/SDK/MCP 适配；
6. 冻结 ML 接入需要的最小领域契约。

建议优先形成的服务边界：

- `AssignedMediaResolver`
- `CalibrationFrameResolver`
- `AnalysisArtifactResolver`
- `WorkflowRunCoordinator`

这些是职责名称，不是强制文件名。接手者应先根据现有依赖写契约测试，再决定最终
模块位置。

退出门槛：

- `python -m pytest -q` 继续全部通过；
- Barnes 独立 E2E 继续通过；
- 全量 5 个 Playwright E2E 继续通过；
- API 路由不再分别实现视频来源回退；
- Worker 模拟器可以完成提交、运行、成功和失败状态；
- 不改变用户当前工作流和数据库正式语义。

### 阶段 0：平台骨架和 Barnes 标定 MVP

只实现最小对象：

- Dataset
- AnnotationSet
- MLJob
- MLWorker
- ModelVersion
- Artifact
- ParadigmPipelinePackage

首期可以使用模拟训练器或轻量分割器验证平台闭环，不必一开始就安装全部大型基础
模型。

### 阶段 1：Barnes 标定生产化

- 基础模型冷启动与自动预标注；
- 台面分割；
- 椭圆拟合；
- 洞位检测和排序；
- 置信度与人工修正；
- 固定测试集评估；
- 独立端到端验收；
- 模型发布、回滚和审计。

### 阶段 2：SLEAP 单鼠

- 确认首版骨架；
- 抽帧和姿态标注；
- 训练、评估和注册；
- Barnes 单轮推理；
- Barnes 全部轮次独立结果；
- 与经典追踪对照；
- 独立端到端验收。

### 阶段 3：SLEAP 多鼠

- 确认第一个真实多鼠场景；
- 比较 top-down 与 bottom-up；
- 增加身份确认与角色映射；
- 评估遮挡恢复和身份切换；
- 接入多鼠状态和指标。

## 9. 新对话的第一个开发任务建议

不要直接开始写 SAM 或 SLEAP Worker。建议先提交“ML 接入边界稳定化”模块说明：

1. 列出当前四类视频来源；
2. 定义统一 `ResolvedMediaSource`；
3. 定义 Artifact 定位失败、源文件丢失和元数据不完整的错误类型；
4. 为 Barnes 专用导入和预处理分配各写一个契约测试；
5. 将来源解析迁移到领域服务；
6. 保持现有 API 响应结构不变；
7. 单独运行 Barnes E2E；
8. 再运行后端与浏览器全量测试。

第一阶段应避免同时修改：

- 数据库主键策略；
- 全部范式工作区 UI；
- SLEAP 环境；
- 绘图数据模型；
- 用户真实项目数据。

## 10. 当前验证基线

### 10.1 后端

```powershell
Set-Location D:\app\BehaviorApp
python -m pytest -q
```

最近结果：

```text
184 passed, 1 warning
```

警告来自 FastAPI/Starlette TestClient 的弃用提示，不影响当前结果。

### 10.2 前端构建

```powershell
Set-Location D:\app\BehaviorApp\web
npm run build
```

最近结果：成功。

当前有约 1.54 MB 的主 JavaScript chunk，Vite 会给出大 chunk 警告。该问题属于前端
性能优化，不阻塞当前单机功能。

### 10.3 Barnes 独立端到端

```powershell
Set-Location D:\app\BehaviorApp\web
npx playwright test e2e/barnes-workflow.spec.ts
```

最近结果：通过。

### 10.4 全量浏览器端到端

```powershell
Set-Location D:\app\BehaviorApp\web
npm run test:e2e
```

最近结果：

```text
5 passed
```

覆盖：

- Barnes 完整浏览器工作流；
- 小鼠实验记录闭环；
- 绘图工作流；
- 多鼠视频预处理与分配；
- OF/NOR/EPM/3CT 统一工作区。

## 11. Git 和发布状态

已推送提交：

```text
0044761410ea3e10361d81670c887f33e33edc68
feat: publish BehaviorApp v2 and ML platform design
```

远端：

```text
origin  https://github.com/fuunan/behavior.git
```

该提交包含：

- BehaviorApp v2 正式源码；
- 当前前端、后端、桌面、SDK 和绘图内核；
- Barnes 流程修复；
- 需求、架构和模块任务书；
- 测试与部署配置；
- 历史版本归档。

未进入 Git：

- `data/` 下的数据库、日志和运行产物；
- `raw/` 下的用户视频；
- Playwright 结果；
- Web 构建目录和依赖；
- `.env`；
- 独立的 `legacy/prototypes/ux-preview` Git 仓库。

开始新工作前必须运行：

```powershell
git status --short
git fetch origin
git rev-list --left-right --count HEAD...origin/master
```

不得使用 `git reset --hard` 或递归清理工作区。

## 12. 数据安全

用户真实数据不在 Git 中，主要位于：

```text
D:\app\BehaviorApp\data
D:\app\BehaviorApp\raw
```

规则：

- 原片默认只读；
- 有实验或派生产物引用的 Raw 不允许物理删除；
- 数据库迁移、批量重跑和清理前必须备份；
- 不得将项目 23 等调参项目混入正式统计；
- 不得为了测试修改项目 22 的正式数据，除非用户明确授权；
- 浏览器 E2E 应继续使用系统临时目录和合成夹具。

## 13. 当前已知风险和未完成事项

### P0：进入 ML 开发前

1. 核心 API/服务文件职责集中；
2. 视频来源和 Artifact 寻址需要统一领域服务；
3. MLJob、Worker 和 ModelVersion 尚未实现；
4. Barnes 真实数据仍需要逐鼠科研质量验收。

### P1：ML 平台 MVP

1. 数据集、标注集和模型注册表；
2. Worker 租约、心跳、进度、失败和恢复；
3. Barnes 区域标定训练工作区；
4. 模型评估、发布和回滚；
5. 修正样本回流；
6. API、SDK、MCP 和独立 E2E。

### P2：后续扩展

1. SLEAP 单鼠；
2. SLEAP 多鼠及身份保持；
3. 学习型行为状态；
4. 局域网 GPU Worker；
5. 安装包和 ML Runtime Pack；
6. 前端代码分包；
7. 应用名称统一。

## 14. 明确禁止的做法

- 不要先进行几个月的全仓库重构；
- 不要直接把 SLEAP 安装进 BehaviorApp 主环境；
- 不要让模型直接覆盖人工正式标定；
- 不要让模型从图像猜逃生洞、新物体或陌生鼠等实验语义；
- 不要训练端到端黑盒直接生成全部科研指标；
- 不要把同一小鼠多轮视频拼成一条正式轨迹；
- 不要恢复默认上传 CSV 的旧主流程；
- 不要只跑单元测试而跳过被修改模块的独立 E2E；
- 不要把合成 E2E 通过当作真实科研数据验收；
- 不要覆盖历史分析版本；
- 不要提交数据库、视频、模型权重或运行日志到普通 Git。

## 15. 新对话建议使用的首条指令

可以把下面内容直接交给新对话：

```text
请先阅读 AGENTS.md、docs/PRODUCT_REQUIREMENTS_BASELINE_V2_3.md、
docs/MODULE_DEVELOPMENT_CONTRACT.md、docs/PROJECT_HANDOFF_2026-07-29.md、
docs/ML_TRAINING_AND_INFERENCE_PLATFORM_PLAN.md，以及 docs/ml-platform 下的
需求、架构和任务索引。不要重新开发已经完成的 Barnes 流程修复。

先检查 Git 状态和当前测试基线，再针对“阶段 -1：有边界的风险收敛”提交具体实施
方案。第一项只处理统一视频来源、标定背景帧和 Artifact 寻址边界，不进行全仓库
重构，不接入真实 SLEAP。方案经讨论确认后再开发；修改后必须先跑 Barnes 独立
端到端测试，再跑全量测试。
```

## 16. 最后提醒

当前项目的正确推进方式是：

```text
保持现有流程可运行
  → 收敛 ML 必经边界
  → Barnes 标定验证训练平台
  → SLEAP 单鼠
  → SLEAP 多鼠
  → 扩展其他范式
```

项目最大的资产不是某个追踪算法，而是已经建立的小鼠实验记录、输入槽位、Artifact、
分析修订、统计规则和端到端验收契约。后续 ML 能力必须接入这些契约，不能绕开它们
另建一套不可追溯的数据链。

## 17. R2-A 收尾与 R3 交接（2026-07-30）

R2-A 已通过用户复核，联合 R1/R2 验收提交为：

```text
5d863cf refactor: complete R1 media and R2 analysis coordination
```

本地验收标签为 `refactor-r2a-accepted-2026-07-30`。`codex/refactor-r2a` 已推送至 `origin`；标签推送在本机连接 GitHub 的 443 端口恢复后执行：

```powershell
git push origin refactor-r2a-accepted-2026-07-30
```

当前工作分支为 `codex/refactor-r3`。R3 规划提交为 `6878e7b docs: plan R3 preprocessing boundary`，仅包含文档、没有 R3 代码改动；该分支和 R2-A 验收标签均待本机到 GitHub 的 443 连接恢复后推送。R2 收尾门禁结果：

```text
pytest -q: 191 passed, 1 existing Starlette/httpx deprecation warning
npm run build: passed
npx playwright test: 5 passed
```

R3 只规划视频预处理内部服务拆分。开始下一个对话后，先阅读：

1. `AGENTS.md`
2. `docs/PRODUCT_REQUIREMENTS_BASELINE_V2_3.md`
3. `docs/MODULE_DEVELOPMENT_CONTRACT.md`
4. `docs/GIT_VERSIONING_AND_ROLLBACK_POLICY.md`
5. `docs/R3_PREPROCESSING_BOUNDARY_PLAN_2026-07-30.md`

然后确认 `git status --short` 为空、检查远端标签推送状态，并只讨论/实现 R3.1 的服务边界。不得把 R4 的 schema/Artifact 迁移、R5 Worker 或 R6 部署修复并入 R3。

## 18. R3.1 实现与验收交接（2026-07-30）

R3.1 已在 `codex/refactor-r3` 完成代码实现和自动化门禁，并于 2026-07-30 通过用户验收。
预处理职责已拆为 Raw 素材、媒体检查、预处理规划、预处理执行、产物目录、采集草稿和
正式分配七个明确服务边界；REST、Agent/MCP 和媒体解析调用方不再直接依赖实现内核。
既有算法和兼容数据库实现保留在内部 kernel，数据库 schema、范式语义、R4 Artifact
迁移、R5 Worker 和 R6 部署均未并入本阶段。

自动化门禁结果：

- 仓库根目录后端全量：`195 passed`；
- 前端生产构建：通过；
- 预处理独立 Playwright：`1 passed`；
- Playwright 全量：`5 passed`。

完整变更说明、已知边界和用户验收记录见
`docs/R3_PREPROCESSING_BOUNDARY_USER_ACCEPTANCE_2026-07-30.md`。收尾时创建验收提交与
annotated tag `refactor-r3-accepted-2026-07-30`，不自动推送或合并 `master`。R4 必须从
该标签创建新分支，不得把 R4 schema/Artifact 迁移继续写入 R3 分支。

## 19. R3.2/R3.3 实现交接（2026-07-30）

复核发现原 R3 accepted 提交实际只完成 R3.1 服务边界。现已从精确标签
`refactor-r3.1-accepted-2026-07-30` 创建 `codex/refactor-r3-2`，完成真实实现迁移和
兼容收敛：

- 七个职责服务直接拥有各自数据库与媒体用例；
- 删除 `preprocessing_kernel.py` 和未使用的旧兼容类；
- 保留纯媒体 support 和 62 行服务组装门面；
- 定向测试 `21 passed`；
- 根目录后端全量 `197 passed`；
- 前端构建通过；
- Playwright 全量 `5 passed`。

完整结果见 `docs/R3_COMPLETE_USER_ACCEPTANCE_2026-07-30.md`。用户于 2026-07-30
确认 R3 整体通过；收尾时创建包含该确认记录的验收提交，并让完整 R3 accepted 标签
指向该提交。R4 必须从这一完整验收标签恢复，不得从 R3.1 中间标签开始编码。

## 20. R4 规划交接（2026-07-30）

R4 分支 `codex/refactor-r4` 已从 `refactor-r3-accepted-2026-07-30` 创建，起点为
`b51a898`。原先基于 R3.1 的草案保留在 `codex/refactor-r4-draft-r3.1`，不得作为编码
基线。R4 当前仅完成只读审计和规划，没有修改 schema、正式数据库或用户文件。
详细计划见 `docs/R4_DATABASE_ARTIFACT_PLAN_2026-07-30.md`。

R3.1、完整 R3 分支及两个 accepted 标签均已推送并核对远端 SHA。开始 R4.1 前仍需
用户确认 R4 切片与“不迁移正式数据”边界；R4.1 只建立迁移基线、安全运行器、启动
revision 门禁和副本演练，不提前新增 Artifact schema。

用户没有软件开发经验。此后编写或更新任何计划时，除技术范围、风险和验收条件外，
必须为整体阶段及每个实施切片说明“完成后的用户收益”，并优先使用非技术语言。

## 21. R4.1 候选实现交接（2026-07-30）

R4.1 已建立 `20260730_0001` 历史兼容基线和 `20260730_0002` 约束补齐迁移。应用
启动只检查 revision，不再执行 `create_all()` 或 `schema_compat`。SQLite 迁移使用
临时副本成功后原子替换，失败时原库不变；备份与恢复使用 SQLite backup API。

正式数据库只读审计和副本演练通过，正式库内容校验和与修改时间未变化。后端全量
`208 passed, 1 skipped`，前端构建通过，Playwright `5 passed`。2026-08-01 又使用
PostgreSQL 17.10 的任务专用临时实例补齐真实数据库门禁：完整定向迁移测试
`12 passed`、无跳过，首次和重复升级、`alembic check`、revision/head 对账均通过；
实例和临时目录已在验证后清理。用户于 2026-08-01 明确同意验收，R4.1 可以创建
accepted 标签并进入 R4.2；该验收不授权迁移、stamp 或修改正式数据库。详细报告见
`docs/R4_1_DATABASE_MIGRATION_USER_ACCEPTANCE_2026-07-30.md`。

## 22. R4.2 架构准备交接（2026-08-01）

R4.1 验收提交为 `ad7df03`，本地 annotated tag 为
`refactor-r4.1-accepted-2026-08-01`。R4.2 已完成只读写入点调查并冻结实施边界：先建立
Artifact/typed binding/lineage schema 和受控本地存储，再依次接入预处理、追踪分析与
绘图影子写入；旧路径、manifest、REST、SDK 和 MCP 契约保持不变。

R4.2 只登记新生成的不可变实际文件，不把可变 `workflow_manifest.json` 或可编辑标定
模板当作 Artifact，虚拟预处理输出也不复制成伪受管文件。固定发布协议为同目录临时写入、
校验、原子发布、同一业务事务登记，失败时补偿删除本次发布文件。任何实现和测试仍只使用
隔离新库与临时目录，不得迁移、stamp 或修改正式数据库。完整计划见
`docs/R4_2_ARTIFACT_REGISTRY_PLAN_2026-08-01.md`。

R4.2-A 安全底座已完成候选实现，提交为 `7b1160e`。新增 revision
`20260801_0003`、Artifact/typed binding/lineage、受控本地存储和多文件批次补偿协议，
但尚未接入任何生产写入链。定向门禁 `40 passed, 3 skipped`，后端全量
`230 passed, 3 skipped`；PostgreSQL 17.10 隔离实例真实升级、重复 upgrade、
`alembic check` 和新表核验通过，实例及临时目录已清理。下一项任务是 R4.2-B：只接入
新物化预处理视频和实际生成的活动区域掩膜；虚拟视频本身不登记受管文件。

R4.2-B 已完成候选实现，提交为 `237db5c`。物化视频与实际生成的活动区域掩膜均进行
Artifact 影子登记；虚拟视频不复制、不登记，但虚拟输出的独立 mask 作为真实文件登记。
生产者直接写同一 Artifact UUID 叶目录中的 work 文件，registry 校验后同卷原子移动，
整次 execute 统一提交并在失败时补偿本次文件。预处理独立 Playwright `1 passed`，后端
全量 `237 passed, 4 skipped`，Web build 通过，Playwright 全量 `5 passed`。下一项为
R4.2-C，可按独占文件拆分追踪/分析与绘图两个影子写入任务。
