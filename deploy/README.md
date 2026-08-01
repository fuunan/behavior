# 部署配置

- `server/`：PostgreSQL、Redis、API、Worker 与 Nginx 组成的未来协作版部署。
- 单机桌面版的打包配置将在 `desktop/packaging/` 中维护，不复用服务器容器配置。

## Server deployment contract

The API image contains the classic application dependencies only. Celery/Redis
client packages are installed only in the classic-worker image; ML runtimes
are not part of either image.

Schema changes are an explicit operator action:

docker compose -f deploy/server/docker-compose.yml up -d postgres redis
docker compose -f deploy/server/docker-compose.yml --profile ops run --rm migrate
docker compose -f deploy/server/docker-compose.yml up -d api worker nginx

The API exposes /health/live for process liveness and /health/ready for
database readiness. A failed readiness check prevents Nginx from routing
traffic to the API. The API startup path checks the Alembic revision but never
creates or alters the database schema.
