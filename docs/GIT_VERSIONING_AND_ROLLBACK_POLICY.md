# MouseTrack Git 版本与回退规则

状态：当前执行规则
适用范围：重构开发、阶段验收、发布与回退

## 1. 基本原则

- `master` 只接收已经完成用户验收的阶段或发布修复；
- 当前重构在 `codex/refactor-r4` 上继续，下一阶段从最近 accepted 标签或用户确认的
  阶段提交开始；
- 普通提交是开发恢复点，不等于候选版本、用户验收或正式发布；
- 不改写已经验收的提交和标签；
- Git 只能回退代码，不能替代数据库和文件备份。

## 2. 当前基线

当前代码基线为 `aa17f293ed8eadf17c29ba0fe56c8b5a0581170a`。可恢复的阶段标签：

- `refactor-r2a-accepted-2026-07-30`
- `refactor-r3-accepted-2026-07-30`
- `refactor-r4.1-accepted-2026-08-01`
- `refactor-r4.2-accepted-2026-08-01`

重构阶段已完成；当前部署、发布与回退以 `DEPLOYMENT_PLAN.md` 及本文件为准。

## 3. 分支和提交

### 3.1 分支

- 重构分支使用 `codex/refactor-<stage>`；
- 缺陷修复优先在当前尚未验收的阶段分支完成；
- 已验收版本的紧急修复从对应 accepted/release 标签创建独立分支；
- 不为了绕过验收提前创建下一阶段分支。

### 3.2 提交

提交应表达一个可理解、可回退的改动，例如服务实现及相邻测试。推荐前缀：

```text
feat:     新能力
fix:      缺陷修复
refactor: 行为不变的结构调整
test:     测试
docs:     文档
chore:    工具或构建
```

提交前查看 `git status` 和 `git diff`，不得覆盖或混入归属不明的用户修改。测试范围按
`governance/TESTING_POLICY.md` 选择。

## 4. 一个阶段的固定流程

```text
确认当前发布版本、部署计划和数据库 revision
  → 在阶段分支开发并运行定向测试
  → 完成目标后运行一次阶段候选全量门禁
  → 提交简短结果和人工测试清单
  → 用户验收
  → 创建 annotated accepted 标签
  → 用户需要时再推送分支和标签
```

每个阶段只有目标确认、候选验收、用户接受三个检查点。阶段内部不创建 A/B/C
验收标签，也不为单个任务维护 candidate/accepted 标签。

## 5. 标签

用户明确确认阶段通过后，才创建 annotated accepted 标签：

```powershell
git tag -a refactor-<stage>-accepted-YYYY-MM-DD -m "MouseTrack <stage> user accepted"
```

accepted 标签必须指向：

- 用户实际验收的代码；
- 已记录自动化结果和人工测试范围的提交；
- 没有被描述为已完成但实际未运行的门禁。

正式发布使用独立 `vX.Y.Z` annotated 标签，并记录构建版本、迁移 revision、部署配置和
数据备份信息。重构 accepted 标签不等于正式发布。

## 6. 推送

- 只有用户明确要求时才推送分支或标签；
- 分支推送与标签推送分别确认；
- 禁止对验收历史执行 `git push --force` 或 `--force-with-lease`；
- 推送前确认远端、分支名、目标提交和待推送标签。

## 7. 代码回退

### 7.1 未提交修改

先确认文件归属并保存必要 diff。不得使用 `git reset --hard`、`git clean -fd` 或覆盖式
checkout 清理未知修改。

### 7.2 未验收阶段

优先从最近 accepted 标签创建新分支，再选择性重做或 cherry-pick 已确认提交；保留原分支
用于审计，不重写其历史。

### 7.3 已推送或已发布版本

使用新提交执行 `git revert`，或部署指定 accepted/release 标签；不删除远端历史。

## 8. 数据库与 Artifact 回退

任何 schema 或正式数据操作都必须在代码变更之外单独记录：

- Git commit/tag；
- 数据库路径、大小、SHA-256 和 Alembic revision；
- 一致性数据库备份及恢复验证；
- Artifact root、文件清单或快照；
- 执行命令、开始/结束时间和操作者；
- 迁移前后关键表计数、foreign key 与 integrity 结果。

未经用户明确授权，只能使用临时实例或隔离副本。正式操作失败时优先恢复已验证备份，
不能依靠切换 Git 分支猜测性修复数据。

## 9. 禁止操作

- 在用户验收前创建 accepted 或 release 标签；
- 删除或移动用户数据库、Raw 原片、分析结果或 Artifact；
- 用 `create_all()`、隐式 stamp 或启动时修补代替正式迁移；
- 把 Git 标签描述为数据库备份；
- 删除归属不明的分支、标签或工作区修改；
- 强制推送改写验收历史。
