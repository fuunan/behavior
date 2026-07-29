# BehaviorApp 项目记忆

## 项目概况
- BehaviorApp v2.0.0: 实验鼠行为学数据管理分析平台（多用户协作版）
- v1.x = 单机 PySide6 桌面应用，v2.0.0 = 前后端分离 Web 平台
- 技术栈: FastAPI + SQLAlchemy 2.0 async + PostgreSQL + Celery + Redis | React 18 + TS + Ant Design 5 + Vite
- 4 种行为学范式: OF(旷场), NOR(新物体识别), EPM(十字高架), 3CT(三箱社交)

## 核心架构
- 5层架构: 客户端层 → API网关层(Nginx→FastAPI) → 业务服务层 → 计算引擎层 → 数据/异步层
- 12张数据库表，7组API路由，6个前端页面
- AnalyzerProtocol 协议驱动扩展，ANALYZER_REGISTRY 注册分发
- PipelineRunner + Tool Registry 步骤调度，支持 waiting_input 暂停
- AbstractFileStore 存储抽象，当前 LocalFileStore
- Celery Worker 异步: split → track → analyze

## 关键文件位置
- 后端入口: backend/app/main.py → create_app()
- ORM模型: backend/app/models/ (Organization, User, Project, Mouse, Experiment等)
- 分析引擎: backend/app/analysis/ (base.py + of/nor/epm/three_chamber.py)
- Pipeline模块: backend/app/pipeline/ (splitter, tracker, file_utils, visualizer)
- Celery任务: backend/app/worker/tasks.py
- 前端API层: web/src/api/client.ts + auth/projects/mice/experiments/pipelines
- 部署: docker-compose.yml (PG+Redis+API+Worker+Nginx)
