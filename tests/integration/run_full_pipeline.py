#!/usr/bin/env python3
"""BehaviorApp v2.1.0 — 全链路实测: 种子数据 + PipelineRun"""
import os, sys, uuid, time, httpx
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PROJECT_ROOT = Path(__file__).resolve().parents[2]
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{PROJECT_ROOT / 'data' / 'behaviorapp.db'}"

BASE = "http://localhost:8000"
TEST = str(PROJECT_ROOT / "tests" / "fixtures" / "videos")

PARADIGMS = [
    ("OF", "旷场", [os.path.join(TEST, "旷场", "5M_1-4_2026-06-06_09_17_26_0.avi")]),
    ("NOR", "新物体识别", [os.path.join(TEST, "新物体识别", "5M_1-4_new_2026-06-07_15_52_55_0.avi")]),
    ("EPM", "十字高架", [os.path.join(TEST, "十字高架", "1HET-M_2026-06-29_13_41_32_0.avi")]),
]


def main():
    print("=" * 50)
    print("BehaviorApp v2.1.0 — Pipeline 全链路测试")
    print("=" * 50)

    email = f"v21_{uuid.uuid4().hex[:8]}@test.com"
    r = httpx.post(f"{BASE}/api/v1/auth/register", json={
        "email": email, "password": "test123",
        "display_name": "v2.1测试", "organization_name": "ToolPool测试",
    })
    r.raise_for_status()
    token = r.json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    print(f"\n账户: {email}")

    for paradigm, cn, videos in PARADIGMS:
        valid = [v for v in videos if os.path.exists(v)]
        if not valid:
            print(f"  ⚠️ {cn} ({paradigm}): 无可用视频")
            continue

        print(f"\n{'='*50}")
        print(f"📋 {cn} ({paradigm})")
        print(f"{'='*50}")

        p = httpx.post(f"{BASE}/api/v1/projects", json={
            "name": f"{cn}-v2.1", "description": f"{paradigm} 全链路测试"
        }, headers=h).json()

        e = httpx.post(f"{BASE}/api/v1/experiments?project_id={p['id']}", json={
            "name": f"{paradigm}_test", "paradigm": paradigm
        }, headers=h).json()
        print(f"  项目[{p['id']}] 实验[{e['id']}]")

        # 一键运行
        t0 = time.time()
        r = httpx.post(f"{BASE}/api/v1/pipelines/run?experiment_id={e['id']}",
                        json=valid, headers=h, timeout=1800)
        r.raise_for_status()
        run_res = r.json()
        elapsed = time.time() - t0

        ok_steps = sum(1 for s in run_res["results"] if s["status"] == "done")
        total_steps = len(run_res["results"])
        print(f"  Pipeline: {ok_steps}/{total_steps} 步骤完成 ({elapsed:.0f}s)")
        for s in run_res["results"]:
            icon = "✅" if s["status"] == "done" else "❌"
            print(f"    {icon} {s['type']}.{s['tool']} ({s.get('duration_sec',0):.0f}s)")
            if s.get("error"):
                print(f"       错误: {s['error'][:100]}")

        # 验证 mice
        mice = httpx.get(f"{BASE}/api/v1/mice?project_id={p['id']}", headers=h).json()
        print(f"  DB mice: {len(mice)}")

    print(f"\n{'='*50}")
    print("v2.1.0 全链路测试完成")
    print(f"登录: {email} / test123")
    print(f"{'='*50}")


if __name__ == "__main__":
    main()
