# MouseTrack 文档导航

文档只保留当前有效的需求、开发规则、执行计划和仍有后续用途的专题设计。源码与测试是
实现事实源；阶段历史通过 Git 提交和 accepted 标签追溯，不再维护累积式交接文档。

## 默认入口

- `DEPLOYMENT_PLAN.md`：当前 Windows EXE 安装包、升级、备份恢复和上线验收计划；
- `CURRENT_STATUS.md`：首个正式发布版本的实现、测试、构建与已知问题快照；
- `PRODUCT_REQUIREMENTS_BASELINE_V2_3.md`：当前产品补充基线；
- `MODULE_DEVELOPMENT_CONTRACT.md`：范式、预处理、分析和绘图的强制业务契约；
- `PROJECT_STRUCTURE.md`：源码、运行数据和部署目录边界；
- `governance/TESTING_POLICY.md`：按修改影响选择测试范围；
- `GIT_VERSIONING_AND_ROLLBACK_POLICY.md`：分支、标签、发布和回退规则。

`PRODUCT_REQUIREMENTS_BASELINE_V2_3.md` 继承
`PRODUCT_REQUIREMENTS_BASELINE_V2_2.md`；需要 Barnes 首轮冻结细节时再读取
`REQUIREMENTS_BASELINE_V2_2.md`。

## 专题设计

- `ml-platform/README.md`：机器学习训练与推理平台正式设计入口；
- `GPU_ACCELERATION_AND_BATCH_ANALYSIS_DESIGN_V0_1.md`：GPU 与批量分析专题；
- `GPU_DEPLOYMENT_GUIDE_V0_1.md`：GPU 部署；
- `VIDEO_PREVIEW_AND_DYNAMIC_REVIEW_DESIGN_V0_1.md`：视频预览与动态轨迹复核。

专题文档不是当前重构阶段的默认上下文。只有任务明确涉及对应能力时才读取。

## 历史追溯

已完成重构阶段不再保留独立计划、handoff 和验收文档。需要追溯时使用 Git 提交和 accepted 标签：

- `refactor-r2a-accepted-2026-07-30`
- `refactor-r3-accepted-2026-07-30`
- `refactor-r4.1-accepted-2026-08-01`
- `refactor-r4.2-accepted-2026-08-01`

旧文档仍可从对应 Git 提交读取，但不作为当前开发事实源。
