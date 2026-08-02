# BehaviorApp 基于影响范围的回归测试策略

状态：执行规则
适用范围：日常开发、缺陷修复、重构阶段验收、发布与回退

## 1. 核心原则

测试范围由“本次修改可能影响什么”决定，不由“是否打开了一个新 AI 对话”决定。
新对话、文档修改或局部实现修改本身不触发全仓后端与全量 Playwright。

开发循环优先运行修改模块的单元、契约、集成和独立 E2E；只有进入阶段验收、稳定分支、
发布，或修改跨模块公共边界时才升级到全量。未运行的门禁必须如实列出，不能把定向测试
描述成全量通过。

## 2. 四级回归

| 级别 | 触发条件 | 最小验证 |
|---|---|---|
| L0 文档/开发工具 | 只改文档或只读辅助脚本 | 链接/引用检查、格式/语法检查、相关脚本自测 |
| L1 局部实现 | 单个模块内部实现，公共契约和数据语义不变 | 最近单元测试 + 该模块定向集成/E2E |
| L2 跨层契约 | 同一能力跨 service、REST、SDK、MCP 或 Web 变化 | 受影响消费者的契约/集成测试 + 对应模块 E2E；前端变化加 build |
| L3 全量门禁 | 阶段验收、合并稳定分支、发布/标签，或下列高风险变化 | 后端全量 + Web build + Playwright 全量；按领域增加数据/迁移门禁 |

L3 高风险变化包括：

- 数据库 schema、迁移历史、正式数据兼容或恢复逻辑；
- 应用启动、全局路由、依赖版本、测试配置和共享基础设施；
- InputSlotContract、ObservationUnit、readiness、分析结果或统计语义等公共业务契约；
- 同一修改横跨多个范式或三个以上主要领域；
- 无法可靠判断影响范围，或定向测试暴露非局部回归；
- 用户明确要求全量验证。

高风险并不意味着每次编辑后都跑全量。开发过程中先用 L1/L2 快速反馈，准备候选提交或
用户验收时再执行 L3；迁移和正式数据操作仍需要单独授权。

## 3. 常用定向门禁

| 修改范围 | 优先命令 |
|---|---|
| 实验记录/槽位/readiness | `python -m pytest backend/tests/test_api/test_mouse_experiment_loop.py -q` |
| 视频预处理与分配 | `python -m pytest backend/tests/test_api/test_preprocessing_workflow.py -q` |
| Artifact 影子登记 | `python -m pytest backend/tests/test_preprocess_artifact_shadow.py -q` |
| 分析与绘图 | `python -m pytest backend/tests/test_api/test_plotting_workflow.py -q` |
| 数据库迁移/Artifact | `python -m pytest backend/tests/test_database_migrations.py backend/tests/test_artifact_registry.py backend/tests/test_artifact_storage.py -q` |
| 预处理 Web 流程 | `cd web; npx playwright test e2e/preprocessing-workflow.spec.ts` |
| 绘图 Web 流程 | `cd web; npx playwright test e2e/plotting-workflow.spec.ts` |
| TypeScript/API 调用变化 | `cd web; npm run build`，再跑受影响页面 E2E |
| 文档与开发脚本 | 检查文档链接和引用；相关 Python 脚本运行 `py_compile` 与自身测试 |

若修改文件已有相邻测试，优先补充并运行相邻测试。表中命令是入口，不是固定的唯一列表。

## 4. 何时升级

按以下顺序执行并在必要时升级：

```text
查看 git diff 与修改路径
  → 运行最近的单元/契约测试
  → 运行受影响模块独立 E2E
  → 若跨接口，运行所有受影响消费者测试
  → 若失败指向共享边界，扩大到相关领域
  → 仅在 L3 触发条件成立时运行全量门禁
```

新范式仍必须具备从预处理、分配、就绪检查、分析、结果到绘图的自身端到端验收；这不
等于每次修改都要运行所有既有范式和所有浏览器场景。

## 5. Token 与测试输出

- 使用 `pytest -q` 和指定测试文件，避免让 AI 阅读完整测试收集与成功日志；
- 成功时只记录命令、通过数、耗时和警告摘要；
- 失败时只保留首个有效堆栈、失败测试名和日志文件路径，修复后再运行失败集合；
- 不把长日志粘贴进 handoff；保存为本地文件并在需要时定向读取；
- 连续失败或影响范围扩大时升级测试范围，不盲目重复全量。

全量测试本身主要消耗机器时间；控制输出和避免重复分析才是降低 Token 消耗的关键。

## 6. 交付记录

每次交付必须说明：

- 根据哪些修改路径选择了当前回归级别；
- 实际运行的命令和结果；
- 未运行哪些更高级门禁及原因；
- 是否存在需要在阶段验收或发布前补跑的 L3 门禁。
