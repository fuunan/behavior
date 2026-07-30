# 重构阶段 R4.1 数据库迁移基线用户验收报告

> 日期：2026-07-30
> 状态：候选实现与 SQLite 自动化门禁通过；等待 PostgreSQL 实例验证和用户验收
> 分支：`codex/refactor-r4`

## 1. 本切片完成的内容

- 建立 Alembic 历史兼容基线 `20260730_0001`；
- 建立约束补齐迁移 `20260730_0002`；
- 增加数据库结构、revision、索引、唯一约束和外键的只读审计；
- 历史数据库只能显式 stamp 到识别出的兼容基线，不能静默假定为最新版；
- SQLite 迁移先在同目录临时副本执行，成功后才原子替换；失败时原库不变；
- 增加 SQLite backup API 备份、完整性检查和恢复命令；
- 应用启动只检查 revision，不再运行 `create_all()` 或 `schema_compat ALTER`；
- 后端单元、集成和浏览器测试均改为先显式迁移隔离数据库。

本切片没有新增 Artifact 表，没有改变范式语义，没有迁移正式数据库，也没有移动或
修改用户文件。

## 2. 完成后用户获得的收益

- 软件升级前会先识别数据库版本，不会在启动时悄悄修改正式数据；
- 如果升级中途失败，原数据库仍保持原样，可直接从备份恢复；
- 重复小鼠记录和悬空数据引用可由数据库约束更早阻止；
- 正式升级前可以在副本上完整演练并核对项目、小鼠、实验和结果数量；
- 将来发布新版本时，每次数据库变化都有明确、可追溯的迁移编号。

## 3. 正式数据库只读审计

正式数据库被识别为兼容历史基线：

- 表和列完整；
- 当前没有 Alembic revision；
- 缺少 6 个后期索引、2 个唯一约束和 5 个后期外键；
- 没有违反待补唯一约束的重复小鼠或实验记录；
- 没有违反待补外键的悬空引用。

正式数据库在本次实现和演练中保持不变：

- SQLite 内容 SHA3：
  `7c0a191bcd9fd0148ce86486107ac2d97fb99864d73b574f722d62ba`；
- 演练前后内容校验和一致；
- 演练前后修改时间一致。

## 4. 正式库副本演练

使用 SQLite backup API 创建一致性副本，并只在副本执行：

`审计 → stamp 20260730_0001 → upgrade 20260730_0002 → 重复 upgrade → 恢复`

结果：

- `integrity_check = ok`；
- `foreign_key_check` 无异常；
- 当前 revision 为 `20260730_0002`；
- 重复 upgrade 前后内容校验和一致；
- 恢复副本 `integrity_check = ok`；
- 迁移前后数量一致：
  - 项目 23；
  - 小鼠 74；
  - 实验 111；
  - 逐鼠实验记录 96；
  - ObservationUnit 363；
  - AssetAssignment 343；
  - AnalysisResult 229。

自动化还验证了存在重复数据导致唯一约束创建失败时，原数据库 SHA-256 和 revision
均保持不变。

## 5. 自动化门禁

- R4.1 定向迁移测试：`11 passed, 1 skipped`；
- PostgreSQL 离线迁移 SQL 编译：通过；
- Alembic head 与 SQLAlchemy metadata 漂移检查：通过；
- 仓库根目录后端全量：`208 passed, 1 skipped`；
- 前端生产构建：通过；
- Playwright 完整用户流程：`5 passed`。

唯一跳过项是临时 PostgreSQL 实例升级。本机没有 Docker、PostgreSQL 服务或 `psql`，
因此尚不能宣称真实 PostgreSQL 门禁通过。该项必须在可用实例上执行后，R4.1 才能
标记为完整验收。

## 6. 用户验收建议

R4.1 没有新增界面，也没有迁移正式数据库。用户只需确认：

1. 接受“应用启动不再自动修改数据库”的新安全规则；
2. 接受正式迁移必须先停止应用、备份、演练和恢复验证；
3. 在 PostgreSQL 实例验证通过后，同意 R4.1 完成并进入 R4.2。

## 7. 当前明确边界

- 不迁移、stamp 或修改 `data/behaviorapp.db`；
- 不删除 `schema_compat.py`，但应用启动不再调用它；
- 不新增 Artifact 或 lineage 表；
- 不修改绝对路径、manifest、AssetAssignment 或 ObservationUnit 数据；
- 不在真实 PostgreSQL 门禁通过前创建 R4.1 accepted 标签。
