# BehaviorApp

BehaviorApp 是面向独立研究人员的单机行为学工作站，覆盖：

`合录视频 → 独立预处理 → 小鼠分配 → 标定与追踪 → 行为分析 → 结果复核 → 科研绘图 → 导出`

当前支持旷场、新物体识别、十字高架、三箱社交和 Barnes 迷宫，并提供 REST、Python SDK 与 Agent/MCP 接口。

## 快速启动

### 单机桌面版

```powershell
python -m pip install -e ".[gui]"
python main.py
```

Windows 也可以运行根目录的 `run.bat`。

默认运行数据位于 `data/`：

- 数据库：`data/behaviorapp.db`
- 视频和分析产物：`data/files/`
- 旧项目导入暂存：`data/imports/`
- 只读原始录像素材库：`raw/originals/`

通过视频预处理界面上传录像时，文件会复制进 `raw/originals/年/月/导入批次/`。
数据库保存项目相对存储键，因此移动整个 BehaviorApp 文件夹后仍能找到原片。

### API 与 Web 开发

```powershell
python -m pip install -e ".[dev]"
python -m uvicorn backend.app.main:app --reload --port 8000
```

另一个终端：

```powershell
cd web
npm install
npm run dev
```

### 测试

```powershell
python -m pytest -q

cd web
npm run test:e2e
```

大体积视频夹具放在 `tests/fixtures/videos/`，不会进入 Git。

### Python SDK 与 CLI

```python
from sdk import BehaviorAppClient

client = BehaviorAppClient("http://127.0.0.1:8000")
projects = client.projects.list_all()
```

```powershell
python scripts/behaviorapp_cli.py --help
python scripts/migrations/import_v1.py --help
```

### 未来服务器版

```powershell
cd web
npm run build
cd ..
docker compose -f deploy/server/docker-compose.yml up -d
```

服务器容器配置仅用于未来协作部署；当前优先交付单机版。

## 目录说明

| 目录 | 职责 |
|---|---|
| `backend/` | FastAPI、数据库、分析算法、工作流和 Agent 接口 |
| `web/` | React 正式界面与浏览器端到端测试 |
| `desktop/` | Windows 单机桌面壳 |
| `bioplot/` | 科研绘图内核 |
| `sdk/` | Python SDK |
| `tests/` | 单元、集成测试及本地视频夹具 |
| `docs/` | 当前需求、架构、参考和历史文档 |
| `scripts/` | CLI、诊断与迁移工具 |
| `deploy/` | 与正式源码隔离的部署配置 |
| `data/` | 本地运行数据，不进入 Git |
| `raw/` | 随项目迁移的原片素材库、采集记录来源与安全删除区 |
| `legacy/` | 历史版本和不参与构建的原型 |

完整边界规则见 [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md)。

接手当前真实数据、已知缺陷和下一步开发时，请先阅读
[docs/PROJECT_HANDOFF_2026-07-29.md](docs/PROJECT_HANDOFF_2026-07-29.md)。
