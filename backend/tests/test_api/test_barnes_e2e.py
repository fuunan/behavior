"""Barnes 从无登录建项目到人工复核的端到端验收。"""
from __future__ import annotations

import math

import cv2
import numpy as np

from backend.app.services.barnes_service import BarnesService
from backend.app.services.workflow_service import WorkflowService
from backend.app.storage.local import LocalFileStore
from sdk import BehaviorAppClient


def _holes():
    return [
        {
            "number": index + 1,
            "cx": 100 + math.cos(index / 20 * math.tau - math.pi / 2) * 70,
            "cy": 100 + math.sin(index / 20 * math.tau - math.pi / 2) * 70,
            "radius": 9,
        }
        for index in range(20)
    ]


def _tracking(holes):
    target = holes[6]
    wrong = holes[10]
    rows = []
    for frame in range(90):
        body_x, body_y = 100 + frame * 0.1, 100
        nose_x, nose_y = body_x, body_y
        tail_x, tail_y = body_x - 2, body_y
        if 20 <= frame <= 22:
            nose_x, nose_y = wrong["cx"], wrong["cy"]
        if 40 <= frame <= 42:
            nose_x, nose_y = target["cx"], target["cy"]
        if frame >= 60:
            nose_x = body_x = tail_x = target["cx"]
            nose_y = body_y = tail_y = target["cy"]
        confidence = 0.65 if frame >= 60 else 0.99
        rows.append({
            "Frame": frame,
            "Nose_X": nose_x,
            "Nose_Y": nose_y,
            "Body_X": body_x,
            "Body_Y": body_y,
            "TailBase_X": tail_x,
            "TailBase_Y": tail_y,
            "Nose_Confidence": confidence,
            "Body_Confidence": confidence,
            "TailBase_Confidence": confidence,
        })
    return rows


def _synthetic_video(path):
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"MJPG"),
        10.0,
        (64, 64),
    )
    assert writer.isOpened()
    for frame_index in range(6):
        frame = np.full((64, 64, 3), 220, dtype=np.uint8)
        cv2.circle(
            frame,
            (20 + frame_index * 3, 32),
            5,
            (20, 20, 20),
            -1,
        )
        writer.write(frame)
    writer.release()


def test_barnes_full_local_rest_sdk_and_mcp_flow(client, monkeypatch, tmp_path):
    store = LocalFileStore(str(tmp_path / "project-data"))
    monkeypatch.setattr(
        "backend.app.api.v1.barnes._service",
        lambda: BarnesService(store),
    )
    monkeypatch.setattr(
        "backend.app.api.v1.agent._service",
        lambda: BarnesService(store),
    )

    # 单机版无需注册或登录。
    project_response = client.post("/api/v1/projects", json={
        "name": "Barnes E2E",
        "description": "端到端验收",
    })
    assert project_response.status_code == 201
    project = project_response.json()
    mouse_response = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        json={"mouse_id": "1het-m-1", "genotype": "HET"},
    )
    assert mouse_response.status_code == 201
    mouse = mouse_response.json()
    experiment_response = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        json={
            "name": "Barnes 认知实验",
            "paradigm": "BARNES",
            "mouse_ids": [mouse["id"]],
        },
    )
    assert experiment_response.status_code == 201
    experiment = experiment_response.json()

    source = tmp_path / "1het-m-1"
    source.mkdir()
    names = [
        f"{'1het-m-1-' if trial <= 3 else ''}trie{trial}_2026-07-{2 + (trial - 1) // 3:02d}_12_00_00_0.avi"
        for trial in range(1, 13)
    ]
    names.append("test5d_2026-07-06_09_36_42_0.avi")
    for name in names:
        _synthetic_video(source / name)

    preview = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/import/preview",
        json={"paths": [str(source)], "inspect_video": False},
    )
    assert preview.status_code == 200
    preview_data = preview.json()
    assert preview_data["summary"] == {
        "video_count": 13,
        "mouse_count": 1,
        "training_count": 12,
        "probe_count": 1,
        "needs_confirmation": 9,
    }
    confirmed_rows = [
        {**row, "mouse_id": mouse["id"]}
        for row in preview_data["rows"]
    ]

    confirmed = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/import/confirm",
        json={
            "project_id": project["id"],
            "rows": confirmed_rows,
            "ingestion_strategy": "reference",
            "materialize": False,
        },
    )
    assert confirmed.status_code == 200
    assert len(confirmed.json()["videos"]) == 13
    calibration_frame = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/calibration-frame"
    )
    assert calibration_frame.status_code == 200, calibration_frame.text
    assert calibration_frame.headers["content-type"].startswith("image/jpeg")
    assert calibration_frame.content.startswith(b"\xff\xd8")

    holes = _holes()
    calibration = client.put(
        f"/api/v1/barnes/experiments/{experiment['id']}/calibrations/1het-m-1",
        json={
            "target_hole": 7,
            "holes": holes,
            "arena": {"cx": 100, "cy": 100, "radius": 80},
            "pixel2cm": 0.2,
            "max_duration_sec": 300,
            "canvas_size": {"width": 1280, "height": 960},
            "scale_line": {
                "x1": 100,
                "y1": 480,
                "x2": 1100,
                "y2": 480,
                "real_length_cm": 100,
                "unit": "cm",
            },
            "video_overrides": {preview_data["rows"][0]["id"]: {"target_hole": 8}},
        },
    )
    assert calibration.status_code == 200
    assert calibration.json()["target_hole"] == 7
    workflow_calibration = WorkflowService(store).load_manifest(
        experiment["id"], project["id"], "BARNES"
    )["calibrations"]["1het-m-1"]["config"]
    assert workflow_calibration["target_hole"] == 7
    assert len(workflow_calibration["holes"]) == 20

    analyzed = client.post(
        f"/api/v1/barnes/experiments/{experiment['id']}/analyze",
        json={
            "mouse_label": "1het-m-1",
            "video_id": preview_data["rows"][1]["id"],
            "tracking_data": _tracking(holes),
            "params": {"fps": 10},
        },
    )
    assert analyzed.status_code == 200
    indicators = analyzed.json()["indicators"]
    assert indicators["escaped"] is True
    assert indicators["target_hole"] == 7
    assert indicators["review_required"] is True

    results = client.get(f"/api/v1/barnes/experiments/{experiment['id']}/results").json()
    assert results["analyses"][0]["review_status"] == "available"
    assert not any(event["status"] == "pending" for event in results["review_events"])
    assert any(event["status"] == "flagged" for event in results["review_events"])

    # SDK 与 REST 使用同一状态。
    sdk = BehaviorAppClient("http://test", http_client=client)
    assert sdk.barnes.workflow(experiment["id"])["videos"][0]["mouse_label"] == "1het-m-1"
    assert "BARNES" in sdk.agent.capabilities()["paradigms"]

    # MCP 能发现工具并读取相同结果。
    listed = sdk.agent.mcp("tools/list")
    tool_names = [tool["name"] for tool in listed["result"]["tools"]]
    assert "behaviorapp.get_barnes_workflow" in tool_names
    called = sdk.agent.mcp("tools/call", {
        "name": "behaviorapp.get_barnes_workflow",
        "arguments": {"experiment_id": experiment["id"]},
    })
    assert called["result"]["structuredContent"]["analyses"][0]["review_status"] == "available"
