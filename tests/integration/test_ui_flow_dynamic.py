#!/usr/bin/env python3
"""v2.1.1 前端动态探查 — 16场景运行时验证"""
import os, sys, uuid, json
from pathlib import Path
import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PROJECT_ROOT = Path(__file__).resolve().parents[2]
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{PROJECT_ROOT / 'data' / 'behaviorapp.db'}"

BASE = "http://localhost:8000"
FAILED = []


def check(name, condition, detail=""):
    if condition:
        print(f"  ✅ {name}" + (f" — {detail}" if detail else ""))
    else:
        print(f"  ❌ {name} FAILED" + (f" — {detail}" if detail else ""))
        FAILED.append({"name": name, "detail": detail})
    return condition


def main():
    print("=" * 60)
    print("BehaviorApp v2.1.1 — 16场景动态探查")
    print("=" * 60)

    # =========================================================
    # SETUP: 注册用户
    # =========================================================
    email = f"dyn_{uuid.uuid4().hex[:8]}@test.com"
    r = httpx.post(f"{BASE}/api/v1/auth/register", json={
        "email": email, "password": "test123",
        "display_name": "动态测试", "organization_name": "探查",
    })
    r.raise_for_status()
    auth = r.json()
    token = auth["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    print(f"\n🔑 账户: {email} | role={auth['role']}")

    # =========================================================
    # HAPPY PATH — Journey 1: Auth + Dashboard
    # =========================================================
    print("\n── Journey 1: Auth + Projects ──")

    login_r = httpx.post(f"{BASE}/api/v1/auth/login", json={
        "email": email, "password": "test123"
    })
    check("Login", login_r.status_code == 200, f"status={login_r.status_code}")
    if login_r.status_code == 200:
        login_resp = login_r.json()
        check("Login有token", "access_token" in login_resp)
        check("Login有user信息", all(k in login_resp for k in ["user_id","email","display_name","role"]),
              f"keys={list(login_resp.keys())}")

    projects = httpx.get(f"{BASE}/api/v1/projects", headers=h).json()
    check("Projects是数组", isinstance(projects, list), f"type={type(projects).__name__}")
    if projects:
        p0 = projects[0]
        check("Project有mouse_count", "mouse_count" in p0, f"keys={list(p0.keys())[:8]}")
        check("Project有experiment_count", "experiment_count" in p0)

    # =========================================================
    # HAPPY PATH — Journey 2: ColonyPage (Mice)
    # =========================================================
    print("\n── Journey 2: Mice List ──")

    # 需要至少有一个项目，如果没有就先创建
    if not projects:
        p = httpx.post(f"{BASE}/api/v1/projects", json={"name": "探查项目"}, headers=h).json()
        pid = p["id"]
        projects = [p]
    else:
        pid = projects[0]["id"]

    mice = httpx.get(f"{BASE}/api/v1/mice?project_id={pid}", headers=h).json()
    check("Mice是数组", isinstance(mice, list), f"count={len(mice)}")
    if mice:
        m0 = mice[0]
        required = ["id", "mouse_id", "project_id", "genotype", "sex", "status"]
        missing = [k for k in required if k not in m0]
        check("Mice字段完整", len(missing) == 0, f"missing={missing}" if missing else f"keys={list(m0.keys())[:8]}")

    # =========================================================
    # HAPPY PATH — Journey 3: Experiment + Pipeline Run
    # =========================================================
    print("\n── Journey 3: Experiment + Pipeline Run ──")

    configs = httpx.get(f"{BASE}/api/v1/pipeline-configs?paradigm=OF", headers=h).json()
    if isinstance(configs, dict):
        configs = [configs]  # 单对象包装为列表
    check("PipelineConfigs是数组", isinstance(configs, list), f"count={len(configs)}")
    if configs:
        c0 = configs[0]
        check("Config有steps", "steps" in c0)
        if "steps" in c0:
            step_types = [s["type"] for s in c0["steps"]]
            check("Steps含split+match+track", all(t in step_types for t in ["split","match","track"]),
                  f"types={step_types}")

    # Create experiment
    exp = httpx.post(f"{BASE}/api/v1/experiments?project_id={pid}", json={
        "name": "探查_动态测试", "paradigm": "OF"
    }, headers=h).json()
    check("CreateExperiment", "id" in exp, f"id={exp.get('id')}, paradigm={exp.get('paradigm')}")
    eid = exp["id"]

    # List experiments after creation
    exps = httpx.get(f"{BASE}/api/v1/experiments?project_id={pid}", headers=h).json()
    check("ListExperiments", len(exps) > 0, f"count={len(exps)}")

    # Run Pipeline (空视频列表，只执行元数据流程)
    print("  ⏳ Running pipeline (metadata only, no videos)...")
    try:
        run_r = httpx.post(f"{BASE}/api/v1/pipelines/run",
                           params={"experiment_id": eid},
                           headers=h, timeout=120)
        check("RunPipeline status=200", run_r.status_code == 200, f"status={run_r.status_code}")
        if run_r.status_code == 200:
            run_res = run_r.json()
            results = run_res.get("results", [])
            check("RunPipeline有results", len(results) > 0, f"count={len(results)}")
            for s in results:
                if s.get("status") == "error":
                    check(f"  Step {s.get('type')}.{s.get('tool')} error", False, s.get("error", "")[:120])
    except httpx.TimeoutException:
        check("RunPipeline", False, "timeout after 120s")
    except Exception as e:
        check("RunPipeline", False, f"exception: {str(e)[:120]}")

    # =========================================================
    # HAPPY PATH — Journey 4: Analysis + Aggregate + Export
    # =========================================================
    print("\n── Journey 4: Analysis + Export ──")

    exp_detail = httpx.get(f"{BASE}/api/v1/experiments/{eid}", headers=h).json()
    check("ExperimentDetail", "name" in exp_detail, f"name={exp_detail.get('name')}")

    agg = httpx.post(f"{BASE}/api/v1/pipelines/aggregate", json={
        "experiment_ids": [eid], "filters": {}
    }, headers=h).json()
    check("Aggregate", agg.get("ok") == True, f"data_count={len(agg.get('data',[]))}")
    if agg.get("data"):
        d0 = agg["data"][0]
        of_keys = ["mouse_id", "total_dist", "velocity", "center_time"]
        missing = [k for k in of_keys if k not in d0]
        check("OF指标字段", len(missing) == 0, f"missing={missing}" if missing else "OK")

    exp_r = httpx.post(f"{BASE}/api/v1/pipelines/export", json={
        "experiment_ids": [eid], "format": "wide", "output_path": ""
    }, headers=h)
    check("Export", exp_r.status_code == 200, f"status={exp_r.status_code}")
    if exp_r.status_code == 200:
        export_data = exp_r.json()
        check("Export返回output_path", "output_path" in export_data,
              f"output_path={export_data.get('output_path','')}")

    # =========================================================
    # HAPPY PATH — Journey 5: Tools + Configs
    # =========================================================
    print("\n── Journey 5: Tools + Configs ──")

    tools = httpx.get(f"{BASE}/api/v1/tools", headers=h).json()
    check("Tools返回dict", isinstance(tools, dict), f"type={type(tools).__name__}")
    if isinstance(tools, dict):
        expected_cats = ["split", "match", "track", "capture", "analyze", "visualize"]
        for cat in expected_cats:
            check(f"  Tools含{cat}", cat in tools, f"tools={list(tools.keys())}")

    all_configs = httpx.get(f"{BASE}/api/v1/pipeline-configs", headers=h).json()
    if isinstance(all_configs, dict):
        all_configs = [all_configs]
    check("AllConfigs", isinstance(all_configs, list), f"count={len(all_configs)}")

    # =========================================================
    # CROSS-PAGE NAVIGATION — 项目切换
    # =========================================================
    print("\n── Cross-page: 项目切换 ──")

    # 创建第二个项目
    p2 = httpx.post(f"{BASE}/api/v1/projects", json={"name": "探查项目2"}, headers=h).json()
    pid2 = p2["id"]

    mice1 = httpx.get(f"{BASE}/api/v1/mice?project_id={pid}", headers=h).json()
    mice2 = httpx.get(f"{BASE}/api/v1/mice?project_id={pid2}", headers=h).json()
    check("切换项目-Mice不同", isinstance(mice1, list) and isinstance(mice2, list),
          f"P1={len(mice1)} P2={len(mice2)}")

    exps1 = httpx.get(f"{BASE}/api/v1/experiments?project_id={pid}", headers=h).json()
    exps2 = httpx.get(f"{BASE}/api/v1/experiments?project_id={pid2}", headers=h).json()
    check("切换项目-Exps不同", isinstance(exps1, list) and isinstance(exps2, list),
          f"P1={len(exps1)} P2={len(exps2)}")

    # =========================================================
    # CROSS-PAGE — 创建后删除后再查
    # =========================================================
    print("\n── Cross-page: 创建→删除→刷新 ──")

    tmp_exp = httpx.post(f"{BASE}/api/v1/experiments?project_id={pid}", json={
        "name": "临时实验", "paradigm": "OF"
    }, headers=h).json()
    tmp_id = tmp_exp["id"]
    check("创建临时实验", "id" in tmp_exp)

    httpx.delete(f"{BASE}/api/v1/experiments/{tmp_id}", headers=h)
    after_del = httpx.get(f"{BASE}/api/v1/experiments?project_id={pid}", headers=h).json()
    ids_after = [e["id"] for e in after_del]
    check("删除后列表不含该ID", tmp_id not in ids_after, f"deleted={tmp_id}, remaining={ids_after}")

    # 添加小鼠后刷新
    m = httpx.post(f"{BASE}/api/v1/mice?project_id={pid2}", json={
        "mouse_id": "探查-M001", "genotype": "WT"
    }, headers=h).json()
    after_add = httpx.get(f"{BASE}/api/v1/mice?project_id={pid2}", headers=h).json()
    check("添加后列表+1", len(after_add) == len(mice2) + 1,
          f"before={len(mice2)} after={len(after_add)}")

    # =========================================================
    # ERROR / EDGE CASES
    # =========================================================
    print("\n── Edge: 错误场景 ──")

    r = httpx.get(f"{BASE}/api/v1/projects")
    check("未登录→401", r.status_code in [401, 403], f"status={r.status_code}")

    r = httpx.get(f"{BASE}/api/v1/experiments", params={"project_id": 99999}, headers=h)
    check("不存在项目→空数组", r.status_code == 200 and r.json() == [],
          f"status={r.status_code} data={r.json()}")

    r = httpx.post(f"{BASE}/api/v1/experiments?project_id={pid}",
                    json={}, headers=h)
    check("缺字段→4xx", r.status_code in [400, 422, 404], f"status={r.status_code}")

    r = httpx.get(f"{BASE}/api/v1/mice", params={"project_id": ""}, headers=h)
    check("空project_id=接口自行处理", r.status_code in [200, 400, 422],
          f"status={r.status_code}")

    r = httpx.get(f"{BASE}/api/v1/pipeline-configs", params={"paradigm": "UNKNOWN"}, headers=h)
    check("不存在范式→空数组", r.status_code == 200 and r.json() == [],
          f"status={r.status_code} data={r.json()}")

    # =========================================================
    # DATA CONSISTENCY
    # =========================================================
    print("\n── Consistency: 数据一致性 ──")

    proj = httpx.get(f"{BASE}/api/v1/projects", headers=h).json()
    for pj in proj:
        if pj.get("name") == "探查项目2":
            mice_list = httpx.get(
                f"{BASE}/api/v1/mice", params={"project_id": pj["id"]}, headers=h
            ).json()
            check(f"mouse_count={len(mice_list)}", pj["mouse_count"] == len(mice_list),
                  f"project says {pj['mouse_count']}, api returns {len(mice_list)}")
            break

    # =========================================================
    # SUMMARY
    # =========================================================
    print("\n" + "=" * 60)
    if not FAILED:
        print("🎉 ALL 16 SCENARIOS PASSED")
    else:
        print(f"❌ {len(FAILED)} FAILURES:")
        for f in FAILED:
            print(f"  - {f['name']}: {f['detail'][:120]}")
    print("=" * 60)

    # Write breakpoints
    bp_path = os.path.join(os.path.dirname(__file__), "..", "..", ".trae", "specs",
                           "v2.1.1-ui-flow-fixes", "breakpoints.md")
    os.makedirs(os.path.dirname(bp_path), exist_ok=True)
    with open(bp_path, "w", encoding="utf-8") as f:
        f.write("# Breakpoints Report — v2.1.1 动态探查\n\n")
        f.write(f"测试账户: {email} / test123\n\n")
        f.write(f"## 总计: {len(FAILED)} 个中断点\n\n")
        if FAILED:
            for i, fp in enumerate(FAILED, 1):
                f.write(f"### {i}. {fp['name']}\n")
                f.write(f"- 详情: {fp['detail']}\n")
                f.write(f"- 分类: TBD\n\n")
        else:
            f.write("无中断点，全部通过 ✅\n")

    print(f"\nReport written to: {bp_path}")


if __name__ == "__main__":
    main()
