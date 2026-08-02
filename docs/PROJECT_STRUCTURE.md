# BehaviorApp 项目结构

BehaviorApp 采用“应用 + 内部包 + 运行数据 + 历史归档”的单仓库结构。

```text
BehaviorApp/
├─ backend/                 FastAPI、领域服务、分析算法和数据库模型
├─ web/                     React 正式前端及 Playwright 浏览器测试
├─ desktop/                 单机桌面壳和本机能力
├─ bioplot/                 科研绘图内核
├─ sdk/                     Python SDK 与 Agent 调用入口
├─ tests/
│  ├─ unit/                 跨模块单元测试
│  ├─ integration/          SDK 与真实服务集成测试
│  └─ fixtures/videos/      大体积行为学测试视频（不进入 Git）
├─ docs/
│  ├─ PRODUCT_REQUIREMENTS_BASELINE_V2_3.md  当前产品补充基线
│  ├─ MODULE_DEVELOPMENT_CONTRACT.md         行为学模块强制契约
│  ├─ REFACTORING_PLAN.md                    当前唯一重构计划
│  └─ ml-platform/                           机器学习平台正式设计
├─ scripts/
│  ├─ diagnostics/          开发诊断脚本
│  └─ migrations/           数据迁移脚本
├─ deploy/server/           未来服务器/协作版部署配置
├─ data/                    本机数据库、实验文件和导入暂存（不进入 Git）
└─ legacy/
   ├─ prototypes/           不参与正式构建的界面原型
   └─ ...                   历史版本源码
```

## 边界规则

1. 正式业务代码只能位于 `backend`、`web`、`desktop`、`bioplot` 或 `sdk`。
2. `legacy` 不参与构建、测试发现或运行时导入。
3. 所有用户视频、数据库、分析产物和日志都进入 `data`，不放在源码目录。
4. 自动化测试产生临时数据库时优先使用系统临时目录；必须保留的本机测试运行产物进入 `data/test`。
5. 根目录只保留跨模块配置、正式启动入口和项目说明。
6. 移动模块边界后必须运行 `python -m pytest -q` 与 `npm run test:e2e`。
7. 新增行为学范式前必须填写 `docs/MODULE_DEVELOPMENT_CONTRACT.md` 中的
   “新模块启动说明”，并声明输入槽位、就绪条件和端到端验收场景。

## 正式入口

- 单机版：`python main.py` 或 Windows 下运行 `run.bat`
- API 开发：`python -m uvicorn backend.app.main:app --reload`
- Web 开发：在 `web` 中运行 `npm run dev`
- CLI：`python scripts/behaviorapp_cli.py`
- 服务器部署：`docker compose -f deploy/server/docker-compose.yml up -d`
