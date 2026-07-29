# T08：桌面运行时管理与部署

> 优先级：P0  
> 依赖：T01 Worker协议  
> 目标平台：Windows单机、NVIDIA GPU、服务器容器

## 1. 目标

让用户仍然只启动一个BehaviorApp，同时可靠发现、启动、监控和关闭独立ML Worker。
没有ML Runtime Pack时现有功能必须继续可用。

## 2. 发行组件

### BehaviorApp Core

- PySide6桌面壳；
- React静态前端；
- FastAPI；
- SQLite和本机Artifact Store；
- 经典追踪、协议和指标引擎；
- Worker管理界面。

### ML Runtime Pack

- calibration runtime；
- SLEAP runtime；
- state runtime；
- 各自独立Python/Conda环境或冻结运行时；
- 版本和checksum manifest；
- GPU能力检查工具。

## 3. Runtime Manager职责

- 读取已安装runtime manifest；
- 启动前验证文件和版本；
- 选择空闲回环端口；
- 使用QProcess隐藏启动Worker；
- 注入短期注册token；
- 健康检查和能力汇总；
- 记录标准输出到受控日志；
- 优雅关闭，超时后终止明确子进程；
- 崩溃后限次重启；
- 不得结束无法确认归属的未知进程。

## 4. 部署配置

### 默认CPU桌面

- 不要求CUDA；
- 训练按钮按能力显示；
- 经典流程完整可用；
- 轻量CPU推理可按模型包声明支持。

### 本机GPU

- 验证NVIDIA驱动、CUDA runtime和Worker兼容；
- 显示显卡、显存和实际运行时；
- 不静默从明确要求GPU的任务回退CPU；
- 多个任务按资源调度。

### 局域网GPU

- 配置Worker服务地址和证书；
- 通过Artifact接口传输输入输出；
- 支持断线、续传和租约恢复；
- 远端不获得完整业务数据库。

### 服务器

- 独立GPU Worker镜像；
- NVIDIA Container Toolkit；
- API镜像无CUDA依赖；
- Postgres/Redis和共享或对象存储。

## 5. 实施任务

1.定义runtime manifest；
2.实现`desktop/ml_runtime_manager.py`；
3.实现Worker发现和能力API；
4.实现日志、崩溃和关闭策略；
5.实现GPU诊断；
6.实现Core无Runtime路径；
7.制作首个Calibration Runtime Pack；
8.制作SLEAP Runtime Pack；
9.增加服务器GPU镜像；
10.编写安装、升级、卸载和回滚说明。

## 6. 独立端到端测试

- 无Runtime启动BehaviorApp并完成经典Barnes页面访问；
- 安装虚拟Runtime，桌面壳自动启动Worker并完成任务；
- 强制结束Worker，App保持运行并显示故障；
- 重启Worker后任务恢复或明确失败；
- 退出App后只关闭本App启动的Worker；
- 远端Worker完成同一虚拟任务。

## 7. 完成门槛

- 主App不导入训练依赖；
- 无GPU和无Runtime可正常启动；
- Worker故障隔离；
- 日志和错误可诊断；
- 安装包不包含原始研究数据或密钥；
- 桌面、局域网和服务器使用同一任务/Artifact契约。
