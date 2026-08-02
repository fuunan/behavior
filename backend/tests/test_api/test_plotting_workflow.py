"""分析结果到 BioPlot 无界面绘图和导出的端到端 API 验收。"""
from __future__ import annotations

import uuid

from sdk import BehaviorAppClient


def _create_completed_of_experiment(client, headers):
    suffix = uuid.uuid4().hex[:8]
    project_response = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": f"绘图闭环-{suffix}"},
    )
    assert project_response.status_code == 201
    project = project_response.json()

    mice = []
    for index, genotype in enumerate(("WT", "WT", "KO", "KO"), start=1):
        response = client.post(
            f"/api/v1/mice?project_id={project['id']}",
            headers=headers,
            json={
                "mouse_id": f"PLOT-{suffix}-{index}",
                "genotype": genotype,
                "sex": "M" if index % 2 else "F",
            },
        )
        assert response.status_code == 201
        mice.append(response.json())

    experiment_response = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=headers,
        json={
            "name": f"OF 绘图实验-{suffix}",
            "paradigm": "OF",
            "mouse_ids": [mouse["id"] for mouse in mice],
        },
    )
    assert experiment_response.status_code == 201
    experiment = experiment_response.json()

    paradigms = client.get(
        "/api/v1/workflows/paradigms", headers=headers
    ).json()
    calibration = next(
        item for item in paradigms if item["code"] == "OF"
    )["default_calibration"]
    calibrated = client.put(
        f"/api/v1/workflows/experiments/{experiment['id']}/calibrations/experiment",
        headers=headers,
        json={"config": calibration},
    )
    assert calibrated.status_code == 200

    for index, mouse in enumerate(mice):
        analyzed = client.post(
            f"/api/v1/workflows/experiments/{experiment['id']}/analyze",
            headers=headers,
            json={
                "subject_label": mouse["mouse_id"],
                "mouse_id": mouse["id"],
                "tracking_data": [
                    {
                        "X": 150 + ((frame * (4 + index)) % 680),
                        "Y": 150 + ((frame * (6 + index)) % 680),
                    }
                    for frame in range(180)
                ],
            },
        )
        assert analyzed.status_code == 200, analyzed.text
        analysis_id = analyzed.json()["id"]
        results = client.get(
            f"/api/v1/workflows/experiments/{experiment['id']}/results",
            headers=headers,
        ).json()
        for review in results["review_events"]:
            if (
                review.get("analysis_id") == analysis_id
                and review.get("status") == "pending"
            ):
                resolved = client.post(
                    (
                        f"/api/v1/workflows/experiments/{experiment['id']}"
                        f"/reviews/{review['id']}"
                    ),
                    headers=headers,
                    json={"action": "confirm", "note": "测试轨迹复核通过"},
                )
                assert resolved.status_code == 200, resolved.text
    return project, experiment


def test_result_dataset_recommended_plot_render_and_download(client, auth_headers):
    project, experiment = _create_completed_of_experiment(
        client, auth_headers
    )

    dataset_response = client.post(
        "/api/v1/plotting/datasets",
        headers=auth_headers,
        json={
            "experiment_ids": [experiment["id"]],
            "name": "OF 发表数据",
        },
    )
    assert dataset_response.status_code == 200, dataset_response.text
    dataset = dataset_response.json()
    assert dataset["project_id"] == project["id"]
    assert dataset["paradigm"] == "OF"
    assert dataset["row_count"] >= 24
    assert {
        "mouse_db_id", "mouse_id", "metric_key", "metric_label", "value",
        "unit", "genotype", "qc_status",
    }.issubset(dataset["rows"][0])

    detail = client.get(
        f"/api/v1/plotting/datasets/{dataset['id']}",
        headers=auth_headers,
    )
    assert detail.status_code == 200
    capabilities = detail.json()["capabilities"]
    assert "center_time" in {
        item["key"] for item in capabilities["metrics"]
    }
    assert "genotype" in capabilities["group_fields"]

    plot_response = client.post(
        "/api/v1/plotting/projects",
        headers=auth_headers,
        json={"dataset_id": dataset["id"], "name": "中心时间推荐图"},
    )
    assert plot_response.status_code == 200, plot_response.text
    plot_project = plot_response.json()
    assert plot_project["recipe"]["metric_key"] == "center_time"
    assert plot_project["recipe"]["group_by"] == "genotype"

    rendered = client.post(
        f"/api/v1/plotting/projects/{plot_project['id']}/render",
        headers=auth_headers,
        json={"format": "png", "dpi": 120},
    )
    assert rendered.status_code == 200, rendered.text
    payload = rendered.json()
    assert payload["project"]["status"] == "rendered"
    assert {item["artifact_type"] for item in payload["artifacts"]} == {
        "figure", "data", "recipe", "statistics",
    }
    figure = next(
        item for item in payload["artifacts"]
        if item["artifact_type"] == "figure"
    )
    assert len(figure["checksum"]) == 64
    content = client.get(figure["content_url"], headers=auth_headers)
    assert content.status_code == 200
    assert content.headers["content-type"].startswith("image/png")
    assert content.content.startswith(b"\x89PNG")

    box_recipe = dict(plot_project["recipe"])
    box_recipe["chart_type"] = "box"
    updated = client.patch(
        f"/api/v1/plotting/projects/{plot_project['id']}",
        headers=auth_headers,
        json={"recipe": box_recipe},
    )
    assert updated.status_code == 200, updated.text
    box_render = client.post(
        f"/api/v1/plotting/projects/{plot_project['id']}/render",
        headers=auth_headers,
        json={"format": "png", "dpi": 120},
    )
    assert box_render.status_code == 200, box_render.text
    assert box_render.json()["project"]["recipe"]["chart_type"] == "box"


def test_plotting_dataset_can_be_freely_composed_from_mouse_records(
    client, auth_headers
):
    project, _experiment = _create_completed_of_experiment(
        client, auth_headers
    )
    records = client.get(
        f"/api/v1/experiments/records?project_id={project['id']}",
        headers=auth_headers,
    )
    assert records.status_code == 200, records.text
    selected = records.json()[:2]
    dataset_response = client.post(
        "/api/v1/plotting/datasets",
        headers=auth_headers,
        json={
            "experiment_record_ids": [item["id"] for item in selected],
            "name": "自由上菜清单",
        },
    )
    assert dataset_response.status_code == 200, dataset_response.text
    dataset = dataset_response.json()
    assert dataset["provenance"]["experiment_record_ids"] == sorted(
        item["id"] for item in selected
    )
    assert {
        row["experiment_record_id"] for row in dataset["rows"]
    } == {item["id"] for item in selected}

    sdk = BehaviorAppClient(http_client=client, token=auth_headers["Authorization"].split(" ", 1)[1])
    assert {
        item["id"] for item in sdk.experiments.list_records(project["id"])
    } == {item["id"] for item in records.json()}
    sdk_dataset = sdk.plotting.create_dataset_from_records(
        [selected[0]["id"]], "SDK 单鼠上菜"
    )
    assert sdk_dataset["provenance"]["experiment_record_ids"] == [
        selected[0]["id"]
    ]

    tools = client.post(
        "/api/v1/agent/mcp",
        headers=auth_headers,
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    ).json()["result"]["tools"]
    assert "behaviorapp.list_project_experiment_records" in {
        item["name"] for item in tools
    }
    agent_dataset = client.post(
        "/api/v1/agent/mcp",
        headers=auth_headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "behaviorapp.create_result_dataset",
                "arguments": {
                    "experiment_record_ids": [selected[1]["id"]],
                    "name": "Agent 单鼠上菜",
                },
            },
        },
    ).json()["result"]["structuredContent"]
    assert agent_dataset["provenance"]["experiment_record_ids"] == [
        selected[1]["id"]
    ]


def test_plotting_sdk_and_agent_share_the_same_service(client, auth_headers):
    _, experiment = _create_completed_of_experiment(client, auth_headers)
    sdk = BehaviorAppClient(http_client=client, token=auth_headers["Authorization"].split(" ", 1)[1])
    dataset = sdk.plotting.create_dataset(
        [experiment["id"]], "SDK 绘图数据"
    )
    plot_project = sdk.plotting.create_project(dataset["id"])
    rendered = sdk.plotting.render(plot_project["id"], dpi=100)
    assert rendered["project"]["status"] == "rendered"

    tools = client.post(
        "/api/v1/agent/mcp",
        headers=auth_headers,
        json={
            "jsonrpc": "2.0", "id": 1,
            "method": "tools/list", "params": {},
        },
    ).json()["result"]["tools"]
    names = {item["name"] for item in tools}
    assert {
        "behaviorapp.create_result_dataset",
        "behaviorapp.create_plot_project",
        "behaviorapp.get_plot_project",
        "behaviorapp.render_plot_project",
    }.issubset(names)

    called = client.post(
        "/api/v1/agent/mcp",
        headers=auth_headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "behaviorapp.get_plot_project",
                "arguments": {"plot_project_id": plot_project["id"]},
            },
        },
    ).json()
    assert called["result"]["structuredContent"]["status"] == "rendered"


def test_curated_dataset_follows_mouse_selection_and_latest_result_revision(
    client, auth_headers
):
    project, experiment = _create_completed_of_experiment(client, auth_headers)
    records_response = client.get(
        f"/api/v1/experiments/records?project_id={project['id']}",
        headers=auth_headers,
    )
    assert records_response.status_code == 200, records_response.text
    records = records_response.json()
    mouse_ids = []
    for record in records:
        mouse_id = int(record["mouse_db_id"])
        mouse_ids.append(mouse_id)
        saved = client.put(
            f"/api/v1/mice/{mouse_id}/experiment-database/OF/selection",
            headers=auth_headers,
            json={
                "record_semantics": "replicate",
                "aggregation_method": "specific",
                "included_record_ids": [record["id"]],
                "excluded_record_ids": [],
                "notes": "dynamic plotting test",
            },
        )
        assert saved.status_code == 200, saved.text

    created = client.post(
        "/api/v1/plotting/curated-datasets",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "paradigm": "OF",
            "mouse_ids": mouse_ids,
            "name": "live OF cohort",
        },
    )
    assert created.status_code == 200, created.text
    original = created.json()
    assert original["provenance"]["dynamic"] is True
    original_hash = original["provenance"]["content_hash"]
    original_sources = set(original["source_analysis_ids"])

    mouse_id = mouse_ids[0]
    subject_label = records[0]["mouse_id"]
    rerun = client.post(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyze",
        headers=auth_headers,
        json={
            "mouse_id": mouse_id,
            "subject_label": subject_label,
            "tracking_data": [
                {"X": 100 + frame * 3, "Y": 120 + frame * 2}
                for frame in range(180)
            ],
        },
    )
    assert rerun.status_code == 200, rerun.text

    refreshed = client.get(
        f"/api/v1/plotting/datasets/{original['id']}",
        headers=auth_headers,
    )
    assert refreshed.status_code == 200, refreshed.text
    live = refreshed.json()
    assert live["id"] == original["id"]
    assert live["provenance"]["content_hash"] != original_hash
    assert live["provenance"]["sync_revision"] == 2
    assert set(live["source_analysis_ids"]) != original_sources
