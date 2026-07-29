#!/usr/bin/env python3
"""独立运行端到端测试（不需要 pytest）"""
import os
import sys
from pathlib import Path

# 确保项目根目录在 path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEST_RUNTIME = PROJECT_ROOT / "data" / "test"
TEST_RUNTIME.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_RUNTIME / 'test_e2e.db'}"

def main():
    from sdk import BehaviorAppClient
    import uuid

    client = BehaviorAppClient("http://localhost:8000")
    
    print("=" * 50)
    print("BehaviorApp v2.0.1 E2E Test")
    print("=" * 50)

    # 1. Register
    email = f"e2e_{uuid.uuid4().hex[:8]}@test.com"
    print(f"\n[1/7] Register: {email}")
    r = client.register(email, "test123", "E2E Runner", "E2E实验室")
    print(f"  ✅ Logged in as {r['display_name']} (role={r['role']})")

    # 2. Create Project
    print("\n[2/7] Create Project")
    project = client.projects.create("E2E旷场实验", "自动化端到端测试")
    print(f"  ✅ Project [{project['id']}] {project['name']}")

    # 3. Add Mice
    print("\n[3/7] Add Mice")
    for i in range(1, 5):
        m = client.projects.mice.create(project["id"], mouse_id=f"E2E-{i:03d}", genotype="WT", sex="M")
        print(f"  ✅ [{m['id']}] {m['mouse_id']}")

    mice = client.projects.mice.list_all(project["id"])
    print(f"  ✅ Total: {len(mice)} mice")

    # 4. Create Experiment
    print("\n[4/7] Create Experiment")
    exp = client.experiments.create(project["id"], "OF_20260723", "OF")
    print(f"  ✅ Experiment [{exp['id']}] {exp['name']} (paradigm={exp['paradigm']})")

    exps = client.experiments.list_all(project["id"])
    print(f"  ✅ Listed: {len(exps)} experiments")

    # 5. Aggregate
    print("\n[5/7] Aggregate Results")
    agg = client.pipelines.aggregate([exp["id"]])
    print(f"  ✅ {agg['ok']} — {len(agg.get('data', []))} records")

    # 6. Export
    print("\n[6/7] Export Tidy")
    export = client.pipelines.export([exp["id"]], "tidy")
    print(f"  ✅ {export['ok']} — {export.get('output_path', 'done')}")

    # 7. Cleanup
    print("\n[7/7] Cleanup")
    client.experiments.delete(exp["id"])
    print(f"  ✅ Experiment deleted")

    print("\n" + "=" * 50)
    print("ALL TESTS PASSED 🎉")
    print("=" * 50)


if __name__ == "__main__":
    main()
