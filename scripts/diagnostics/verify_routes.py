"""列出 BehaviorApp 当前注册的 API 路由。"""
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.api.v1.router import api_router

print(f"Routes: {len(api_router.routes)}")

for route in api_router.routes:
    t = type(route).__name__
    prefix = getattr(route, "prefix", "?")
    tags = getattr(route, "tags", None)
    print(f"  [{t}] prefix={prefix}, tags={tags}")
    if hasattr(route, "routes"):
        for r in route.routes:
            methods = ",".join(r.methods) if r.methods else "-"
            print(f"    {methods:7s} {r.path}")
