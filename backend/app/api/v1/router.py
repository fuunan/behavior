"""v1 API 路由注册"""
from fastapi import APIRouter
from backend.app.api.v1 import auth, projects, mice, pipelines, experiments, pipeline_configs, tools, barnes, agent, workflows, plotting, preprocessing, analysis_batches, ml

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["认证"])
api_router.include_router(projects.router, prefix="/projects", tags=["项目"])
api_router.include_router(mice.router, prefix="/mice", tags=["小鼠"])
api_router.include_router(pipelines.router, prefix="/pipelines", tags=["流水线"])
api_router.include_router(experiments.router, prefix="/experiments", tags=["实验"])
api_router.include_router(pipeline_configs.router, prefix="/pipeline-configs", tags=["Pipeline配置"])
api_router.include_router(tools.router, prefix="/tools", tags=["工具"])
api_router.include_router(barnes.router, prefix="/barnes", tags=["Barnes迷宫"])
api_router.include_router(workflows.router, prefix="/workflows", tags=["统一实验工作流"])
api_router.include_router(preprocessing.router, prefix="/preprocessing", tags=["视频预处理"])
api_router.include_router(plotting.router, prefix="/plotting", tags=["科研绘图"])
api_router.include_router(analysis_batches.router, prefix="/analysis-batches", tags=["批量分析"])
api_router.include_router(ml.router, prefix="/ml", tags=["机器学习控制平面"])
api_router.include_router(agent.router, prefix="/agent", tags=["Agent接口"])
