# MouseTrack 当前状态说明

状态日期：2026-08-03

首个正式发布版本：`v1.0.0`

目标平台：Windows 10/11 64 位单机桌面软件

## 产品与架构

MouseTrack 是面向独立研究人员的本地行为学工作站。正式主流程为：

`原始录像 → 视频预处理 → 产物分配 → 追踪与分析 → 结果复核 → 科研绘图 → 导出`

当前源码由 FastAPI/SQLAlchemy 后端、React/Ant Design 前端、PySide6/Qt WebEngine
桌面壳、BioPlot 绘图内核和 Python SDK 组成。支持旷场、NOR、EPM、三箱和 Barnes
五种范式，并提供 REST、SDK 与 MCP/Agent 接口。

## 首发实现状态

- 桌面程序和安装程序统一使用产品名 `MouseTrack`；
- 版本号统一为 `1.0.0`；
- PyInstaller `onedir` 构建和 Inno Setup 安装脚本已纳入仓库；
- 安装目录为 `%ProgramFiles%\MouseTrack`；
- 数据、Raw 素材、日志和备份位于 `%LOCALAPPDATA%\MouseTrack`；
- frozen 模式使用同一 EXE 的 API 子进程，不依赖用户预装 Python 或 Node.js；
- 本地数据库最新 revision 为 `20260801_0005`；
- 原有 `BehaviorAppClient` SDK 名称仅作为兼容别名保留，正式入口为 `MouseTrackClient`；
- 数据库文件名、MCP 工具命名及部分持久化 schema 标识暂保留既有兼容值，避免破坏历史数据与自动化调用。

## 测试快照

- Python 全量测试最近一次运行：291 通过、5 跳过、2 失败；两个失败项在修正品牌化
  HTTP 头断言和测试环境 CPU 隔离后定向重跑均通过；按发布指令未继续追查具体范式错误；
- React/TypeScript 生产构建通过；
- Playwright：5 个场景通过，Barnes 场景未进入轨迹预览，作为首发已知范式问题保留；
- PyInstaller `onedir` 和 Inno Setup 7 安装器均构建成功，安装器编译无警告；
- `npm audit --omit=dev` 报告 2 个 React Router 中等级问题；MouseTrack 不使用相关的
  SSR/RSC hydration 能力，且桌面服务仅监听本机回环地址，首发暂保留已验证的 6.x 路由；
- 本地数据库 revision 检查通过；
- 打包后 API 启动冒烟未执行：检查时已有用户运行的 MouseTrack 进程，未对其进行终止或干预；
- 尚未完成干净 Windows 机器上的安装、卸载、升级和备份恢复人工验收；
- 安装包未进行商业代码签名，Windows 可能显示未知发布者提示。

## 发布与数据安全

首发源码以 Git tag `v1.0.0` 固定，安装包应命名为
`MouseTrack-Setup-1.0.0.exe`，并同时记录 SHA-256。安装和升级不得覆盖
`%LOCALAPPDATA%\MouseTrack` 下的用户数据。任何正式数据库迁移、回填、移动、删除
或覆盖仍须取得用户明确授权并先完成可恢复备份。

本次首发安装包 SHA-256：

`D4721EC5FF5E8095A9F7999D350745815B8EB0929AB820B75C2D3395C2C2C314`

## 后续优先事项

1. 在无开发环境的 Windows 10/11 机器完成安装和卸载验收；
2. 验证应用退出后无 API/QtWebEngine 残留进程；
3. 复核 Barnes 自动分析到轨迹预览的浏览器链路；
4. 演练升级、备份与恢复，并归档人工检查清单；
5. 正式分发前评估 Windows 代码签名。
