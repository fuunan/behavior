# MouseTrack Windows EXE 部署计划书

## 1. 交付目标

当前唯一交付目标是一个可安装、可直接启动的 Windows 桌面软件：

```text
用户双击 MouseTrack-Setup-x.y.z.exe
        |
        +-- 安装 MouseTrack.exe 和内置运行资源
        +-- 创建桌面/开始菜单快捷方式
        +-- 用户双击快捷方式
                |
                +-- 启动本地 API
                +-- 启动 Qt 桌面窗口
                +-- 加载内置 React 页面
```

用户机器不需要预装 Python、Node.js、npm、Docker、PostgreSQL、Redis 或 Nginx。应用默认离线运行，数据保存在本机用户数据目录。

## 2. 推荐交付形态

推荐交付一个安装程序，而不是要求用户解压源码目录：

- 安装包：`MouseTrack-Setup-x.y.z.exe`；
- 主程序：`MouseTrack.exe`；
- 安装位置：默认 `%ProgramFiles%\MouseTrack`；
- 用户数据：默认 `%LOCALAPPDATA%\MouseTrack\data`；
- 日志：默认 `%LOCALAPPDATA%\MouseTrack\logs`；
- 桌面快捷方式：启动 `MouseTrack.exe`；
- 卸载程序：由 Windows“应用和功能”管理。

安装目录只保存程序文件，不能作为正式实验数据目录。这样可以避免安装在 `Program Files` 后因权限不足导致数据库、视频或分析结果无法写入。

## 3. 首发运行时适配状态

当前桌面入口已经具备以下能力：

- `desktop/app.py` 创建 PySide6 窗口和系统托盘；
- 自动启动本地 FastAPI；
- API 未就绪时显示启动状态；
- API 异常时显示错误并记录日志；
- 使用 Qt WebEngine 加载 React 界面；
- 自动选择被占用端口之外的本地回环端口。

首个正式发布版本已经完成以下适配：

1. frozen 与源码模式分别解析只读资源目录和可写用户数据目录；
2. frozen 模式通过同一可执行文件的 `--api-child` 子进程启动 Uvicorn；
3. `web/dist` 作为只读资源打包，FastAPI SPA fallback 使用资源根目录；
4. 迁移脚本、`alembic.ini`、Qt WebEngine 和科学计算依赖进入 PyInstaller 清单；
5. 数据库、Raw 素材、Artifact、日志和备份位于 `%LOCALAPPDATA%\MouseTrack`；
6. 首次启动只在空数据库上执行显式 Alembic 初始化，已有数据库仍须通过 revision 检查；
7. 桌面壳负责终止本机 API 子进程，安装器升级前仅终止 MouseTrack 相关进程。

具体测试结果、已知限制和首发产物见 `CURRENT_STATUS.md`。

## 4. 打包技术方案

### 4.1 打包工具

首选 PyInstaller Windows 构建链，原因是项目使用 PySide6、Qt WebEngine、FastAPI、OpenCV、SciPy 和 Matplotlib，需要可控地收集动态库和 Qt 资源。

建议先采用 `onedir` 作为内部验证产物，再根据启动速度、杀毒软件误报和安装包体积决定是否提供 `onefile`：

- `onedir`：启动快、问题容易诊断，适合作为首个正式安装包的内部文件布局；
- `onefile`：用户看到单个 EXE，但启动时需要解压，且更容易触发安全软件扫描；
- 对用户最终仍交付单个 `MouseTrack-Setup.exe`，安装程序内部可以包含多个运行文件。

### 4.2 构建环境

构建机固定为 Windows 10/11 64 位，并固定：

- Python 版本；
- PySide6、Qt WebEngine、OpenCV、NumPy、SciPy、Matplotlib 版本；
- Node.js/npm 版本；
- PyInstaller 版本；
- 安装程序制作工具版本；
- Git commit 和前端 `package-lock.json`。

不在用户电脑上现场构建。每个发布包都应能从固定源码 commit 重新构建。

## 5. 构建流程

### 5.1 清理构建目录

构建必须使用全新的虚拟环境和临时目录，不使用用户的 `data/`、`raw/`、正式数据库或正式视频。

### 5.2 构建前端

```powershell
cd web
npm ci
npm run build
cd ..
```

构建结果 `web/dist` 作为桌面资源打包，不要求用户安装 Node.js。

### 5.3 安装 Python 依赖

```powershell
python -m venv .venv-build
.\.venv-build\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[gui]"
python -m pip install pyinstaller
```

### 5.4 生成桌面程序

建立专用 PyInstaller spec，至少收集：

- `main.py` 和 `desktop/`；
- `backend/`、`bioplot/`、`sdk/` 和必要的 `scripts/`；
- `web/dist`；
- `backend/migrations` 和 `alembic.ini`；
- PySide6 Qt WebEngine 运行库、插件和资源；
- OpenCV、NumPy、SciPy、Matplotlib 的二进制依赖；
- 应用图标、版本信息和崩溃日志配置。

构建产物至少包括：

```text
dist/MouseTrack/MouseTrack.exe
dist/MouseTrack/...
```

### 5.5 生成安装程序

安装程序应完成：

- 安装程序文件到 `%ProgramFiles%\MouseTrack`；
- 首次启动时由 MouseTrack 创建 `%LOCALAPPDATA%\MouseTrack\data`、`logs` 和 `backups`；
- 创建桌面和开始菜单快捷方式；
- 注册卸载入口；
- 支持覆盖升级但不覆盖用户数据；
- 支持安装失败回滚；
- 在安装完成页提供“立即启动 MouseTrack”。

## 6. 运行时目录契约

| 路径 | 内容 | 是否随安装包发布 |
|---|---|---|
| `%ProgramFiles%\MouseTrack` | EXE、DLL、Qt runtime、只读代码资源 | 是 |
| `%LOCALAPPDATA%\MouseTrack\data\behaviorapp.db` | SQLite 数据库 | 首次启动创建 |
| `%LOCALAPPDATA%\MouseTrack\data\files` | Artifact、轨迹、图像、导出结果 | 首次启动创建 |
| `%LOCALAPPDATA%\MouseTrack\raw\originals` | 原始视频素材 | 首次启动创建 |
| `%LOCALAPPDATA%\MouseTrack\data\imports` | 旧项目导入暂存 | 首次启动创建 |
| `%LOCALAPPDATA%\MouseTrack\logs` | 桌面/API 日志 | 首次启动创建 |
| `%LOCALAPPDATA%\MouseTrack\backups` | 用户备份 | 首次启动创建 |

应用必须提供“打开数据目录”和“打开日志目录”入口，方便研究人员备份和提交诊断信息。

## 7. 启动与退出行为

启动流程：

1. 检查安装资源和版本；
2. 创建用户数据目录；
3. 检查本地 API 端口；
4. 启动内嵌 API 服务；
5. 等待 `/health` 返回兼容能力；
6. 启动 Qt WebEngine 窗口并加载本地页面；
7. 将启动失败原因和日志路径显示给用户。

退出流程：

1. 关闭或取消正在进行的任务；
2. 保存当前 UI 状态；
3. 关闭 WebEngine 窗口；
4. 优雅终止 API 服务；
5. 超时后强制终止残留子进程；
6. 写入本次运行结果和退出原因。

## 8. 升级、卸载和数据安全

升级必须与用户数据解耦：

1. 安装新版本前提示关闭 MouseTrack；
2. 自动备份 SQLite、Artifact 和 Raw 素材清单；
3. 安装新程序文件，不删除 `%LOCALAPPDATA%\MouseTrack\data`；
4. 首次启动执行只读兼容检查；
5. 需要 schema 变化时显示迁移提示，并执行显式迁移；
6. 迁移失败时阻止进入主界面并保留原备份；
7. 升级后进行一次核心工作流冒烟测试。

卸载默认只删除程序文件和快捷方式，保留用户数据，并在卸载页面明确提示数据位置。删除用户数据必须是单独、明确、可确认的操作。

## 9. 单机备份与恢复

备份至少包括：

```text
%LOCALAPPDATA%\MouseTrack\data\behaviorapp.db
%LOCALAPPDATA%\MouseTrack\data\files\
%LOCALAPPDATA%\MouseTrack\raw\originals\
```

备份前关闭应用，或确保没有写入任务。备份记录应包含版本号、Git commit、数据库 revision、文件数量、总大小和 SHA-256。

恢复时先将现有数据目录改名为隔离副本，再恢复备份；不直接覆盖唯一现有数据。恢复后检查项目、实验记录、原始视频、轨迹、分析结果和图表。

## 10. GPU 选择

GPU 不是安装前置条件。基础安装包默认包含 CPU 路径，用户没有 NVIDIA GPU 时也能完成完整经典流程。

GPU 版本应作为独立可选安装包或可选运行组件，只有在驱动、CUDA 运行时和算法基准验证通过后启用。`auto` 允许 CPU fallback，`cuda_opencv` 在能力不满足时必须显示明确错误。

## 11. EXE 发布验收

- [ ] 干净 Windows 机器无需 Python、Node.js 或 Docker 即可安装；
- [ ] 双击桌面快捷方式后自动启动，不需要命令行；
- [ ] 首次启动自动创建用户数据目录；
- [ ] 本地 API 启动、健康检查和 Qt WebEngine 加载成功；
- [ ] 安装目录和用户数据目录权限分离；
- [ ] 完成一个范式的导入、预处理、分配、追踪、分析、复核、绘图和导出；
- [ ] 应用重启后历史实验、Artifact 和结果可读；
- [ ] 关闭窗口后没有残留 API 进程和端口占用；
- [ ] 断电/异常退出后数据库和 Artifact 不出现半成品污染；
- [ ] 升级不覆盖用户数据，卸载默认保留用户数据；
- [ ] 备份恢复演练通过；
- [ ] CPU 路径通过；GPU 仅在能力探测成功后启用；
- [ ] `python -m pytest -q` 和 `cd web; npm run test:e2e` 在发布前通过；
- [ ] 安装包版本、SHA-256、构建 commit 和依赖清单已归档。

## 12. 实施顺序

### 阶段一：运行时路径适配

改造 frozen 模式路径、用户数据目录、日志目录、内嵌 API 启动和退出清理；保持现有业务流程不变。

### 阶段二：PyInstaller 打包验证

生成 spec，收集 Qt WebEngine、科学计算库、迁移脚本和 `web/dist`，在干净 Windows 虚拟机验证启动、导入、分析和导出。

### 阶段三：安装包与升级机制

制作 `MouseTrack-Setup.exe`，实现快捷方式、卸载、覆盖升级、数据保留和安装失败回滚。

### 阶段四：发布验收

在至少一台无开发环境的 Windows 电脑上完成全流程和备份恢复演练，记录版本、构建 commit、安装包 SHA-256 和人工验收结果后再发布。

## 13. 当前明确不做

- 不部署服务器版、PostgreSQL、Redis、Docker、Nginx 或远程 Worker；
- 不要求用户安装 Python、Node.js、npm 或命令行工具；
- 不把用户数据放入安装目录；
- 不将 GPU/ML 依赖设为基础安装包的强制依赖；
- 不在没有备份和授权的情况下迁移、删除或覆盖正式数据。

## 14. 桌面图标设计

桌面图标是 EXE 交付的一部分，不能继续使用临时网页 Logo 或系统默认图标。建议采用“鼠标/轨迹主体 + 简洁行为轨迹或坐标元素”的识别方向，保持科研工具的专业感，并确保在 16px 小尺寸下仍可辨认。

图标资源要求：

- 主资源为 Windows `.ico`；
- 至少包含 16、20、24、32、48、64、128、256 px 多尺寸；
- 使用透明背景，浅色和深色背景下均可识别；
- 固定主色、强调色和灰度版本，避免依赖渐变才能辨认；
- 不放小字号文字、版本号或实验范式缩写；
- 同一套图标用于 `MouseTrack.exe`、桌面快捷方式、开始菜单、安装程序和卸载入口；
- 系统托盘使用 16/20 px 简化版，缩小后轮廓仍清晰；
- 保留 SVG/PNG 源文件和生成 `.ico` 的构建脚本，不只提交最终二进制图标。

发布前检查：

1. Windows 桌面、任务栏、开始菜单、Alt-Tab 和资源管理器中显示一致；
2. 100%、150% 和 200% 系统缩放下不模糊；
3. 深色模式、浅色模式和高对比度模式下可辨认；
4. 图标与软件名称 `MouseTrack` 一致；
5. 安装包、主程序、快捷方式和托盘图标均无默认 Python/Qt 图标残留。

PyInstaller spec 和安装程序配置必须显式引用正式 `.ico` 文件，不能依赖构建机缓存或默认图标。当前已有的 `web/public/mousetrack-logo.png` 只能作为设计参考，不能直接视为最终 Windows 安装图标。
