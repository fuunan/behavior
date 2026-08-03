"""MouseTrack v1.0.0 — FastAPI 应用入口"""
from contextlib import asynccontextmanager
import logging
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from backend.app.config import ensure_runtime_directories, get_settings, resource_root


logger = logging.getLogger(__name__)


class SPAStaticFiles(StaticFiles):
    """Serve the frontend entry point for React Router deep links."""

    async def get_response(self, path: str, scope):
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code != 404:
                raise
            return await super().get_response("index.html", scope)
        if response.status_code == 404:
            return await super().get_response("index.html", scope)
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期"""
    # 启动只检查版本，不再静默建表、加列或回填历史数据。
    settings = get_settings()
    ensure_runtime_directories(settings)
    from backend.app.database_migrations import assert_connection_ready
    from backend.app.models.base import engine
    try:
        async with engine.connect() as conn:
            await conn.run_sync(assert_connection_ready)
        from backend.app.api.v1.analysis_batches import recover_batches
        await recover_batches()
        logger.info("MouseTrack API ready: role=%s", get_settings().service_role)
        yield
    finally:
        await engine.dispose()
        logger.info("MouseTrack API shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="""
## MouseTrack v1.0.0 — 本机实验鼠行为学工作台

### 功能
- **鼠房管理**: 品系、笼位、生命周期管理
- **行为学实验**: OF(旷场)、NOR(新物体识别)、EPM(十字高架)、3CT(三箱社交)、Barnes迷宫
- **统一工作流**: 导入确认 → 装置标定 → 追踪分析 → 轨迹预览 → 结果导出
- **Agent接口**: REST、Python SDK、MCP JSON-RPC

### 单机模式
Windows 单机版无需登录；服务自动使用本机研究者身份。服务器模式仍可启用认证。
""",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    allowed_origins = (
        ["http://127.0.0.1:3000", "http://localhost:3000", "http://127.0.0.1:8000", "http://localhost:8000"]
        if settings.standalone_mode else ["*"]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 注册路由
    from backend.app.api.v1.router import api_router
    app.include_router(api_router, prefix="/api/v1")

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "version": "1.0.0",
            "service_role": settings.service_role,
            "ml_runtime": settings.ml_runtime,
            "capabilities": [
                "folder_upload_v1",
                "video_subunit_identity_v1",
                "graphical_calibration_frame_v1",
                "assigned_video_tracking_v1",
                "analysis_provenance_v1",
                "project_relative_raw_library_v1",
                "confirmed_acquisition_assignment_v1",
                "barnes_ml_calibration_vertical_slice_v1",
            ],
        }

    @app.get("/health/live")
    async def health_live():
        return {
            "status": "ok",
            "service_role": settings.service_role,
        }

    @app.get("/health/ready")
    async def health_ready():
        from sqlalchemy import text
        from backend.app.models.base import engine

        try:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception as error:
            logger.warning("readiness check failed: %s", error)
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "DEPENDENCY_UNAVAILABLE",
                    "message": "database is not ready",
                },
            ) from error
        return {
            "status": "ready",
            "service_role": settings.service_role,
            "database": "ok",
        }

    web_dist = resource_root() / "web" / "dist"
    if web_dist.is_dir():
        app.mount("/", SPAStaticFiles(directory=str(web_dist), html=True), name="web")

    return app


app = create_app()
