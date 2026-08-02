"""原始多鼠录像到标准产物再分配给实验小鼠的 API 闭环。"""
from pathlib import Path
import uuid

import cv2
import numpy as np
from backend.app.pipeline.file_utils import imread_cn
from sdk import BehaviorAppClient


def _synthetic_quadrant_video(path: Path) -> None:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"MJPG"),
        12.0,
        (96, 80),
    )
    assert writer.isOpened()
    colors = [
        (20, 20, 180), (20, 180, 20),
        (180, 20, 20), (120, 120, 20),
    ]
    for frame_index in range(18):
        frame = np.zeros((80, 96, 3), dtype=np.uint8)
        frame[:40, :48] = colors[0]
        frame[:40, 48:] = colors[1]
        frame[40:, :48] = colors[2]
        frame[40:, 48:] = colors[3]
        cv2.circle(
            frame,
            (8 + frame_index % 25, 8 + frame_index % 20),
            3,
            (255, 255, 255),
            -1,
        )
        writer.write(frame)
    writer.release()


def _project_experiment_and_mice(client, headers):
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": f"预处理闭环-{suffix}"},
    ).json()
    mice = []
    for index in range(1, 5):
        response = client.post(
            f"/api/v1/mice?project_id={project['id']}",
            headers=headers,
            json={"mouse_id": f"PRE-{suffix}-{index}", "genotype": "WT"},
        )
        assert response.status_code == 201
        mice.append(response.json())
    experiment_response = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=headers,
        json={
            "name": f"四鼠旷场-{suffix}",
            "paradigm": "OF",
            "mouse_ids": [item["id"] for item in mice],
        },
    )
    assert experiment_response.status_code == 201
    return project, experiment_response.json(), mice


def test_multimouse_recording_preprocess_then_assign(
    client, auth_headers, tmp_path
):
    project, experiment, mice = _project_experiment_and_mice(
        client, auth_headers
    )
    source = tmp_path / "four-mice.avi"
    _synthetic_quadrant_video(source)

    registered = client.post(
        "/api/v1/preprocessing/recordings/register",
        headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    )
    assert registered.status_code == 200, registered.text
    recording = registered.json()[0]
    assert recording["media_info"]["width"] == 96
    assert recording["media_info"]["height"] == 80
    assert len(recording["checksum"]) == 64
    preview_manifest = client.get(
        f"/api/v1/preprocessing/recordings/{recording['id']}/preview-manifest",
        headers=auth_headers,
        params={"sample_interval_sec": 0.25},
    )
    assert preview_manifest.status_code == 200, preview_manifest.text
    preview_payload = preview_manifest.json()
    assert preview_payload["schema_version"] == "behaviorapp.preprocessing-preview/1.0"
    assert preview_payload["samples"]
    preview_frame = client.get(
        f"/api/v1/preprocessing/recordings/{recording['id']}/frame",
        headers=auth_headers,
        params={"time_sec": 0.25},
    )
    assert preview_frame.status_code == 200, preview_frame.text
    assert preview_frame.headers["content-type"].startswith("image/jpeg")
    assert preview_frame.content.startswith(b"\xff\xd8")
    invalid_segments = client.post(
        "/api/v1/preprocessing/recipes/validate-segments",
        headers=auth_headers,
        json={
            "duration_sec": recording["media_info"]["duration_sec"],
            "segments": [
                {"label": "T01", "start_sec": 0, "end_sec": 1},
                {"label": "T02", "start_sec": 0.5, "end_sec": 1.2},
            ],
        },
    )
    assert invalid_segments.status_code == 200
    assert invalid_segments.json()["valid"] is False

    recipe_response = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "name": "四象限实体切割",
            "materialize": True,
            "operations": [{
                "type": "grid_split",
                "rows": 2,
                "cols": 2,
                "start_sec": 0,
                "rotate": 0,
            }],
        },
    )
    assert recipe_response.status_code == 200, recipe_response.text
    recipe = recipe_response.json()

    executed = client.post(
        "/api/v1/preprocessing/runs",
        headers=auth_headers,
        json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
    )
    assert executed.status_code == 200, executed.text
    payload = executed.json()
    assert payload["run"]["status"] == "completed"
    assert len(payload["outputs"]) == 4
    for output in payload["outputs"]:
        assert output["is_virtual"] is False
        assert output["qc_status"] == "passed"
        assert output["media_info"]["width"] == 48
        assert output["media_info"]["height"] == 40
        assert Path(output["file_path"]).is_file()

    for output, mouse in zip(payload["outputs"], mice):
        assigned = client.post(
            "/api/v1/preprocessing/assignments",
            headers=auth_headers,
            json={
                "output_id": output["id"],
                "experiment_id": experiment["id"],
                "mouse_id": mouse["id"],
                "role": "focal",
                "phase": "test",
            },
        )
        assert assigned.status_code == 200, assigned.text
        assert assigned.json()["status"] == "assigned"

    assignments = client.get(
        f"/api/v1/preprocessing/assignments?experiment_id={experiment['id']}",
        headers=auth_headers,
    )
    assert assignments.status_code == 200
    assert {item["mouse_id"] for item in assignments.json()} == {
        item["id"] for item in mice
    }
    experiment_detail = client.get(
        f"/api/v1/experiments/{experiment['id']}", headers=auth_headers
    ).json()
    assert experiment_detail["status"] == "imported"
    workflow = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}",
        headers=auth_headers,
    ).json()
    assert workflow["state"] == "imported"
    assert len(workflow["videos"]) == 4
    assert all(
        item["preprocess_output_id"] in {
            output["id"] for output in payload["outputs"]
        }
        for item in workflow["videos"]
    )
    assert {
        item["mouse_id"] for item in workflow["videos"]
    } == {item["id"] for item in mice}
    calibration_frame = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/calibration-frame",
        headers=auth_headers,
    )
    assert calibration_frame.status_code == 200, calibration_frame.text
    assert calibration_frame.headers["content-type"].startswith("image/jpeg")
    assert calibration_frame.content.startswith(b"\xff\xd8")

    project_mice = client.get(
        f"/api/v1/mice?project_id={project['id']}", headers=auth_headers
    ).json()
    assert len(project_mice) == 4

    sdk = BehaviorAppClient(http_client=client, token=auth_headers["Authorization"].split(" ", 1)[1])
    assert len(sdk.preprocessing.list_outputs(project["id"])) == 4
    tools = client.post(
        "/api/v1/agent/mcp",
        headers=auth_headers,
        json={
            "jsonrpc": "2.0", "id": 1,
            "method": "tools/list", "params": {},
        },
    ).json()["result"]["tools"]
    assert {
        "behaviorapp.register_raw_recordings",
        "behaviorapp.create_preprocess_recipe",
        "behaviorapp.execute_preprocessing",
        "behaviorapp.assign_preprocess_output",
    }.issubset({item["name"] for item in tools})

    paradigms = client.get(
        "/api/v1/workflows/paradigms", headers=auth_headers
    ).json()
    calibration = next(
        item for item in paradigms if item["code"] == "OF"
    )["default_calibration"]
    calibrated = client.put(
        f"/api/v1/workflows/experiments/{experiment['id']}/calibrations/experiment",
        headers=auth_headers,
        json={"config": calibration, "save_as_default": True},
    )
    assert calibrated.status_code == 200
    templated_workflow = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}",
        headers=auth_headers,
    ).json()
    assert templated_workflow["calibration_template_source"] == "project"
    assert templated_workflow["calibration_template"]["arena"] == calibration["arena"]
    first_analysis = None
    heatmap_analysis = None
    for index, mouse in enumerate(mice):
        tracking_payload = (
            {
                "tracking_mode": "assigned_video",
                "tracking_params": {
                    "background_samples": 10,
                    "difference_threshold": 20,
                    "min_area_px": 1,
                    "max_area_px": 1000,
                },
            }
            if index == 0
            else {
                "tracking_data": [
                    {
                        "X": 150 + frame * (4 + index) % 680,
                        "Y": 150 + frame * (6 + index) % 680,
                    }
                    for frame in range(180)
                ],
            }
        )
        analyzed = client.post(
            f"/api/v1/workflows/experiments/{experiment['id']}/analyze",
            headers=auth_headers,
            json={
                "subject_label": mouse["mouse_id"],
                "mouse_id": mouse["id"],
                "video_id": f"preprocessed-{payload['outputs'][index]['id']}",
                **tracking_payload,
            },
        )
        assert analyzed.status_code == 200, analyzed.text
        if index == 0:
            first_analysis = analyzed.json()
        if index == 1:
            heatmap_analysis = analyzed.json()

    assert first_analysis is not None
    assert heatmap_analysis is not None
    trajectory = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyses/"
        f"{first_analysis['id']}/trajectory-preview",
        headers=auth_headers,
    )
    assert trajectory.status_code == 200, trajectory.text
    assert trajectory.headers["content-type"].startswith("image/jpeg")
    assert trajectory.content.startswith(b"\xff\xd8")

    review_data = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyses/"
        f"{first_analysis['id']}/review-data",
        headers=auth_headers,
    )
    assert review_data.status_code == 200, review_data.text
    dynamic_review = review_data.json()
    assert dynamic_review["analysis_id"] == first_analysis["id"]
    assert dynamic_review["schema_version"] == "behaviorapp.dynamic-track-review/1.0"
    assert dynamic_review["phases"][0]["points"]
    assert dynamic_review["phases"][0]["video_available"] is True

    review_frame = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyses/"
        f"{first_analysis['id']}/review-frame",
        headers=auth_headers,
        params={"phase": dynamic_review["phases"][0]["key"], "at_sec": 0.25},
    )
    assert review_frame.status_code == 200, review_frame.text
    assert review_frame.headers["content-type"].startswith("image/jpeg")
    assert review_frame.headers["x-behaviorapp-analysis-id"] == first_analysis["id"]
    assert review_frame.content.startswith(b"\xff\xd8")

    # External tracking can outlast a short preview video. Dynamic review must
    # clamp to the final readable video frame instead of returning a broken
    # image while the already-persisted trajectory remains reviewable.
    late_review_frame = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyses/"
        f"{heatmap_analysis['id']}/review-frame",
        headers=auth_headers,
        params={"phase": "test", "at_sec": 5.9},
    )
    assert late_review_frame.status_code == 200, late_review_frame.text
    assert late_review_frame.content.startswith(b"\xff\xd8")

    heatmap = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyses/"
        f"{heatmap_analysis['id']}/heatmap",
        headers=auth_headers,
    )
    assert heatmap.status_code == 200, heatmap.text
    assert heatmap.headers["content-type"].startswith("image/png")
    assert heatmap.headers["x-behaviorapp-analysis-id"] == heatmap_analysis["id"]
    assert heatmap.content.startswith(b"\x89PNG")
    workflow_results = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}/results",
        headers=auth_headers,
    ).json()
    assert workflow_results["state"] == "completed"
    assert not any(event["status"] == "pending" for event in workflow_results["review_events"])

    dataset = client.post(
        "/api/v1/plotting/datasets",
        headers=auth_headers,
        json={"experiment_ids": [experiment["id"]]},
    )
    assert dataset.status_code == 200, dataset.text
    plot_project = client.post(
        "/api/v1/plotting/projects",
        headers=auth_headers,
        json={"dataset_id": dataset.json()["id"]},
    )
    assert plot_project.status_code == 200
    rendered = client.post(
        f"/api/v1/plotting/projects/{plot_project.json()['id']}/render",
        headers=auth_headers,
        json={"format": "svg", "dpi": 120},
    )
    assert rendered.status_code == 200, rendered.text
    assert {
        item["artifact_type"] for item in rendered.json()["artifacts"]
    } == {"figure", "data", "recipe", "statistics"}


def test_folder_upload_keeps_nested_relative_paths_and_names_subunits(
    client, auth_headers, tmp_path
):
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"嵌套视频上传-{suffix}"},
    ).json()
    first = tmp_path / "camera-a.avi"
    second = tmp_path / "camera-b.avi"
    _synthetic_quadrant_video(first)
    _synthetic_quadrant_video(second)

    uploaded = client.post(
        "/api/v1/preprocessing/recordings/upload-folder",
        headers=auth_headers,
        data={
            "relative_paths": [
                "selected-folder/phase-1/camera-a.avi",
                "selected-folder/nested/phase-2/camera-b.avi",
            ],
        },
        files=[
            ("files", ("camera-a.avi", first.read_bytes(), "video/x-msvideo")),
            ("files", ("camera-b.avi", second.read_bytes(), "video/x-msvideo")),
        ],
    )
    assert uploaded.status_code == 200, uploaded.text
    recordings = uploaded.json()
    assert [item["relative_path"] for item in recordings] == [
        "phase-1/camera-a.avi",
        "nested/phase-2/camera-b.avi",
    ]
    assert all(item["source_kind"] == "uploaded" for item in recordings)
    assert len({item["upload_batch_id"] for item in recordings}) == 1
    assert all(Path(item["original_path"]).is_file() for item in recordings)
    assert all(
        str(Path(item["original_path"]).resolve())
        != str(source.resolve())
        for item, source in zip(recordings, [first, second])
    )
    visible_projects = client.get(
        "/api/v1/projects",
        headers=auth_headers,
    ).json()
    assert {item["id"] for item in visible_projects} == {project["id"]}

    project_listed = client.get(
        f"/api/v1/preprocessing/recordings?project_id={project['id']}",
        headers=auth_headers,
    )
    assert project_listed.json() == []
    listed = client.get(
        "/api/v1/preprocessing/recordings",
        headers=auth_headers,
    )
    assert {
        item["relative_path"]
        for item in listed.json()
        if item["id"] in {recording["id"] for recording in recordings}
    } == {
        "phase-1/camera-a.avi",
        "nested/phase-2/camera-b.avi",
    }

    recipe = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "name": "命名规则验收",
            "materialize": False,
            "operations": [{
                "type": "grid_split",
                "rows": 2,
                "cols": 2,
                "time_segments": [{
                    "label": "阶段A",
                    "start_sec": 0,
                    "end_sec": 0.5,
                }],
            }],
        },
    ).json()
    result = client.post(
        "/api/v1/preprocessing/runs",
        headers=auth_headers,
        json={
            "recording_id": recordings[0]["id"],
            "recipe_id": recipe["id"],
        },
    )
    assert result.status_code == 200, result.text
    outputs = result.json()["outputs"]
    assert len(outputs) == 4
    first_output = outputs[0]
    identity = first_output["transformation"]["identity"]
    assert identity["schema"] == "behaviorapp.video-subunit/1.0"
    assert identity["source_relative_path"] == "phase-1/camera-a.avi"
    assert identity["time_code"] == "T01"
    assert identity["time_range"] == "00:00.000–00:00.500"
    assert identity["spatial_code"] == "Q01-R1C1"
    assert identity["spatial_label"] == "左上"
    assert first_output["name"] == (
        "phase-1/camera-a.avi · T01 00:00.000–00:00.500 阶段A "
        "· Q01-R1C1 左上"
    )
    assert {
        item["transformation"]["identity"]["spatial_label"]
        for item in outputs
    } == {"左上", "右上", "左下", "右下"}

    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=auth_headers,
        json={"mouse_id": f"STAGING-{suffix}", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={
            "name": "跨暂存区分配",
            "paradigm": "OF",
            "mouse_ids": [mouse["id"]],
        },
    ).json()
    assigned = client.post(
        "/api/v1/preprocessing/assignments",
        headers=auth_headers,
        json={
            "output_id": first_output["id"],
            "experiment_id": experiment["id"],
            "mouse_id": mouse["id"],
            "role": "focal",
            "slot_key": "test",
        },
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["mouse_id"] == mouse["id"]


def test_three_chamber_batch_creates_twelve_manual_units_and_gates_analysis(
    client, auth_headers, tmp_path
):
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"三箱人工装配-{suffix}"},
    ).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=auth_headers,
        json={"mouse_id": f"3CT-{suffix}", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={
            "name": "三箱三阶段",
            "paradigm": "3CT",
            "mouse_ids": [mouse["id"]],
        },
    ).json()

    paths = []
    for index in range(3):
        source = tmp_path / f"technical-source-{index + 1}.avi"
        _synthetic_quadrant_video(source)
        paths.append(str(source))
    recordings = client.post(
        "/api/v1/preprocessing/recordings/register",
        headers=auth_headers,
        json={"project_id": project["id"], "paths": paths},
    ).json()
    recipe = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "name": "三段录像四格技术切割",
            "materialize": False,
            "operations": [{
                "type": "grid_split",
                "rows": 2,
                "cols": 2,
            }],
        },
    ).json()
    executed = client.post(
        "/api/v1/preprocessing/runs/batch",
        headers=auth_headers,
        json={
            "recording_ids": [item["id"] for item in recordings],
            "recipe_id": recipe["id"],
            "job_id": f"three-chamber-{suffix}",
        },
    )
    assert executed.status_code == 200, executed.text
    outputs = executed.json()["outputs"]
    assert len(executed.json()["runs"]) == 3
    assert len(outputs) == 12
    assert all("technical-source" in item["name"] for item in outputs)
    progress = client.get(
        f"/api/v1/preprocessing/runs/batch-progress/three-chamber-{suffix}",
        headers=auth_headers,
    )
    assert progress.status_code == 200, progress.text
    assert progress.json()["status"] == "completed"
    assert progress.json()["percent"] == 100.0
    assert progress.json()["completed_recordings"] == 3

    timed_recipe = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "name": "单录像三时间段四格切割",
            "materialize": False,
            "operations": [{
                "type": "grid_split",
                "rows": 2,
                "cols": 2,
                "time_segments": [
                    {"label": "segment-A", "start_sec": 0, "end_sec": 0.5},
                    {"label": "segment-B", "start_sec": 0.5, "end_sec": 1.0},
                    {"label": "segment-C", "start_sec": 1.0, "end_sec": 1.4},
                ],
            }],
        },
    ).json()
    timed = client.post(
        "/api/v1/preprocessing/runs",
        headers=auth_headers,
        json={
            "recording_id": recordings[0]["id"],
            "recipe_id": timed_recipe["id"],
        },
    )
    assert timed.status_code == 200, timed.text
    assert len(timed.json()["outputs"]) == 12
    assert {
        item["transformation"]["time_segment_label"]
        for item in timed.json()["outputs"]
    } == {"segment-A", "segment-B", "segment-C"}

    readiness_url = (
        f"/api/v1/workflows/experiments/{experiment['id']}"
        f"/mice/{mouse['id']}/readiness"
    )
    initial = client.get(readiness_url, headers=auth_headers).json()
    assert initial["ready"] is False
    assert {
        item["slot_key"] for item in initial["missing_slots"]
    } == {"phase1", "phase2", "phase3"}
    blocked = client.post(
        f"/api/v1/workflows/experiments/{experiment['id']}/analyze",
        headers=auth_headers,
        json={
            "subject_label": mouse["mouse_id"],
            "mouse_id": mouse["id"],
            "tracking_data": {
                "phase1": [{"X": 100, "Y": 100}, {"X": 110, "Y": 110}]
            },
        },
    )
    assert blocked.status_code == 409
    assert {
        item["slot_key"]
        for item in blocked.json()["detail"]["missing_slots"]
    } == {"phase2", "phase3"}
    # 就绪检查失败必须回滚临时轨迹观测，避免污染随后的人工作业。
    assert client.get(
        readiness_url, headers=auth_headers
    ).json()["observation_units"] == []

    assignments = []
    for output, slot_key in zip(outputs[:3], ["phase1", "phase2", "phase3"]):
        assigned = client.post(
            "/api/v1/preprocessing/assignments",
            headers=auth_headers,
            json={
                "output_id": output["id"],
                "experiment_id": experiment["id"],
                "mouse_id": mouse["id"],
                "role": "focal",
                "slot_key": slot_key,
                "assignment_note": "研究者根据画面人工确认",
            },
        )
        assert assigned.status_code == 200, assigned.text
        payload = assigned.json()
        assert payload["slot_key"] == slot_key
        assert payload["experiment_record_id"]
        assert payload["observation_unit_id"]
        assignments.append(payload)

    ready = client.get(readiness_url, headers=auth_headers).json()
    assert ready["ready"] is True
    assert set(ready["resolved_assets"]) == {"phase1", "phase2", "phase3"}
    assert len(ready["observation_units"]) == 3

    duplicate = client.post(
        "/api/v1/preprocessing/assignments",
        headers=auth_headers,
        json={
            "output_id": outputs[3]["id"],
            "experiment_id": experiment["id"],
            "mouse_id": mouse["id"],
            "role": "focal",
            "slot_key": "phase1",
        },
    )
    assert duplicate.status_code == 400
    assert "最多允许 1 个" in duplicate.text

    deleted = client.delete(
        f"/api/v1/preprocessing/assignments/{assignments[1]['id']}",
        headers=auth_headers,
    )
    assert deleted.status_code == 204
    after_delete = client.get(readiness_url, headers=auth_headers).json()
    assert after_delete["ready"] is False
    assert [item["slot_key"] for item in after_delete["missing_slots"]] == [
        "phase2"
    ]
    sdk = BehaviorAppClient(http_client=client, token=auth_headers["Authorization"].split(" ", 1)[1])
    assert sdk.workflows.readiness(
        experiment["id"], mouse["id"]
    )["missing_slots"][0]["slot_key"] == "phase2"
    mcp = sdk.agent.mcp("tools/call", {
        "name": "behaviorapp.get_experiment_readiness",
        "arguments": {
            "experiment_id": experiment["id"],
            "mouse_id": mouse["id"],
        },
    })
    assert mcp["result"]["structuredContent"]["ready"] is False
    listed = sdk.agent.mcp("tools/list")
    names = {
        item["name"] for item in listed["result"]["tools"]
    }
    assert {
        "behaviorapp.execute_preprocessing_batch",
        "behaviorapp.get_experiment_readiness",
    }.issubset(names)


def test_five_paradigms_publish_explicit_mouse_input_contracts(
    client, auth_headers
):
    definitions = client.get(
        "/api/v1/workflows/paradigms", headers=auth_headers
    ).json()
    contracts = {
        item["code"]: item["input_contract"] for item in definitions
    }
    assert set(contracts) == {"OF", "NOR", "EPM", "3CT", "BARNES"}
    assert [slot["key"] for slot in contracts["OF"]["slots"]] == ["test"]
    assert [slot["key"] for slot in contracts["EPM"]["slots"]] == ["test"]
    assert [slot["key"] for slot in contracts["NOR"]["slots"]] == [
        "familiarization", "test"
    ]
    assert all(slot["required"] for slot in contracts["NOR"]["slots"])
    assert all(slot["min_assets"] == 1 for slot in contracts["NOR"]["slots"])
    assert [slot["key"] for slot in contracts["3CT"]["slots"]] == [
        "phase1", "phase2", "phase3"
    ]
    training, probe = contracts["BARNES"]["slots"]
    assert training["key"] == "training"
    assert training["max_assets"] is None
    assert training["dimensions"] == ["session_number", "trial_number"]
    assert probe["key"] == "probe"
    assert probe["required"] is False


def test_nor_requires_user_assignment_to_both_experiment_phases(
    client, auth_headers, tmp_path
):
    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"NOR 双阶段-{suffix}"},
    ).json()
    mouse = client.post(
        f"/api/v1/mice?project_id={project['id']}",
        headers=auth_headers,
        json={"mouse_id": f"NOR-{suffix}", "genotype": "WT"},
    ).json()
    experiment = client.post(
        f"/api/v1/experiments?project_id={project['id']}",
        headers=auth_headers,
        json={
            "name": f"NOR 双阶段实验-{suffix}",
            "paradigm": "NOR",
            "mouse_ids": [mouse["id"]],
        },
    ).json()
    source = tmp_path / "nor-two-phases.avi"
    _synthetic_quadrant_video(source)
    recording = client.post(
        "/api/v1/preprocessing/recordings/register",
        headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    recipe = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "name": "生成两个人工确认的技术子单元",
            "materialize": False,
            "operations": [{"type": "grid_split", "rows": 1, "cols": 2}],
        },
    ).json()
    outputs = client.post(
        "/api/v1/preprocessing/runs",
        headers=auth_headers,
        json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
    ).json()["outputs"]
    readiness_url = (
        f"/api/v1/workflows/experiments/{experiment['id']}"
        f"/mice/{mouse['id']}/readiness"
    )
    initial = client.get(readiness_url, headers=auth_headers).json()
    assert {
        item["slot_key"] for item in initial["missing_slots"]
    } == {"familiarization", "test"}

    for output, slot_key in zip(outputs, ["familiarization", "test"]):
        assigned = client.post(
            "/api/v1/preprocessing/assignments",
            headers=auth_headers,
            json={
                "output_id": output["id"],
                "experiment_id": experiment["id"],
                "mouse_id": mouse["id"],
                "role": "focal",
                "slot_key": slot_key,
                "assignment_note": "研究者查看画面后确认 NOR 阶段",
            },
        )
        assert assigned.status_code == 200, assigned.text
        readiness = client.get(readiness_url, headers=auth_headers).json()
        if slot_key == "familiarization":
            assert readiness["ready"] is False
            assert [
                item["slot_key"] for item in readiness["missing_slots"]
            ] == ["test"]

    ready = client.get(readiness_url, headers=auth_headers).json()
    assert ready["ready"] is True
    assert set(ready["resolved_assets"]) == {"familiarization", "test"}
    assert {
        item["slot_key"] for item in ready["observation_units"]
    } == {"familiarization", "test"}


def test_preview_manifest_returns_stable_diagnostic_when_video_cannot_open(
    client, auth_headers, tmp_path
):
    project, _, _ = _project_experiment_and_mice(client, auth_headers)
    source = tmp_path / "preview-codec-failure.avi"
    _synthetic_quadrant_video(source)
    recording = client.post(
        "/api/v1/preprocessing/recordings/register",
        headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    source.write_bytes(b"not-a-decodable-video")

    response = client.get(
        f"/api/v1/preprocessing/recordings/{recording['id']}/preview-manifest",
        headers=auth_headers,
    )

    assert response.status_code == 422, response.text
    assert response.json()["detail"] == {
        "code": "VIDEO_OPEN_FAILED",
        "message": "无法打开视频。请检查文件是否仍存在，以及本机是否支持该视频编码。",
        "retryable": True,
    }
    missing_record = client.get(
        "/api/v1/preprocessing/recordings/999999999/preview-manifest",
        headers=auth_headers,
    )
    assert missing_record.status_code == 404
    assert missing_record.json()["detail"]["code"] == "RECORDING_NOT_FOUND"


def test_virtual_roi_output_keeps_source_immutable(client, auth_headers, tmp_path):
    project, _, _ = _project_experiment_and_mice(client, auth_headers)
    source = tmp_path / "virtual-source.avi"
    _synthetic_quadrant_video(source)
    original_checksum = source.read_bytes()

    recording = client.post(
        "/api/v1/preprocessing/recordings/register",
        headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    recipe = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "name": "虚拟自定义区域",
            "materialize": False,
            "operations": [{
                "type": "crop_rois",
                "rois": [{
                    "label": "left",
                    "coordinate_space": "normalized",
                    "x": 0,
                    "y": 0,
                    "width": 0.5,
                    "height": 1,
                }],
                "rotate": 90,
            }],
        },
    ).json()
    payload = client.post(
        "/api/v1/preprocessing/runs",
        headers=auth_headers,
        json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
    ).json()
    output = payload["outputs"][0]
    assert output["is_virtual"] is True
    assert output["file_path"] == str(source.resolve())
    assert output["media_info"]["width"] == 80
    assert output["media_info"]["height"] == 48
    assert source.read_bytes() == original_checksum


def test_library_sync_repairs_unique_stale_unicode_path_in_place(
    client, auth_headers
):
    from backend.app.config import get_settings

    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"Raw Unicode 修复-{suffix}"},
    ).json()
    originals = Path(get_settings().raw_library_root) / "originals"
    stale = originals / f"broken-{suffix}" / f"trial-{suffix}.avi"
    stale.parent.mkdir(parents=True, exist_ok=True)
    _synthetic_quadrant_video(stale)

    registered = client.post(
        "/api/v1/preprocessing/recordings/register",
        headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(stale)]},
    )
    assert registered.status_code == 200, registered.text
    recording_id = registered.json()[0]["id"]

    canonical = originals / "巴恩斯" / suffix / stale.name
    canonical.parent.mkdir(parents=True, exist_ok=True)
    stale.replace(canonical)

    synced = client.post(
        "/api/v1/preprocessing/recordings/sync-library",
        headers=auth_headers,
        params={"project_id": project["id"]},
    )
    assert synced.status_code == 200, synced.text
    repaired = next(
        item for item in synced.json() if item["id"] == recording_id
    )
    assert repaired["storage_key"].endswith(
        f"巴恩斯/{suffix}/{canonical.name}"
    )
    assert Path(repaired["original_path"]) == canonical.resolve()
    matching = [
        item for item in client.get(
            "/api/v1/preprocessing/recordings",
            headers=auth_headers,
            params={"q": canonical.name},
        ).json()
        if item["filename"] == canonical.name
    ]
    assert [item["id"] for item in matching] == [recording_id]


def test_library_sync_skips_inaccessible_legacy_recording_paths(
    client, auth_headers, monkeypatch
):
    from backend.app.config import get_settings
    from backend.app.services.raw_media_service import RawMediaService

    suffix = uuid.uuid4().hex[:8]
    project = client.post(
        "/api/v1/projects",
        headers=auth_headers,
        json={"name": f"Raw 不可访问历史路径-{suffix}"},
    ).json()
    originals = Path(get_settings().raw_library_root) / "originals"
    source = originals / f"inaccessible-{suffix}.avi"
    source.parent.mkdir(parents=True, exist_ok=True)
    _synthetic_quadrant_video(source)
    registered = client.post(
        "/api/v1/preprocessing/recordings/register",
        headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    )
    assert registered.status_code == 200, registered.text
    recording_id = registered.json()[0]["id"]

    original_recording_path = RawMediaService.recording_path

    def inaccessible_path(self, recording):
        if recording.id == recording_id:
            raise PermissionError("legacy path is not readable")
        return original_recording_path(self, recording)

    monkeypatch.setattr(
        RawMediaService, "recording_path", inaccessible_path
    )
    synced = client.post(
        "/api/v1/preprocessing/recordings/sync-library",
        headers=auth_headers,
        params={"project_id": project["id"]},
    )
    assert synced.status_code == 200, synced.text


def test_activity_mask_is_saved_previewed_assigned_and_used_for_tracking(
    client, auth_headers, tmp_path
):
    project, experiment, mice = _project_experiment_and_mice(
        client, auth_headers
    )
    source = tmp_path / "single-arena.avi"
    _synthetic_quadrant_video(source)
    source_bytes = source.read_bytes()

    recording = client.post(
        "/api/v1/preprocessing/recordings/register",
        headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    preview = client.get(
        f"/api/v1/preprocessing/recordings/{recording['id']}/preview-frame",
        headers=auth_headers,
    )
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("image/jpeg")
    assert len(preview.content) > 100

    recipe_response = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "name": "Barnes 圆形活动区域",
            "materialize": True,
            "operations": [{
                "type": "activity_mask",
                "mask": {
                    "shape": "circle",
                    "coordinate_space": "normalized",
                    "center": {"x": 0.5, "y": 0.5},
                    "radius": 0.35,
                    "margin_px": 0,
                },
            }],
        },
    )
    assert recipe_response.status_code == 200, recipe_response.text
    executed = client.post(
        "/api/v1/preprocessing/runs",
        headers=auth_headers,
        json={
            "recording_id": recording["id"],
            "recipe_id": recipe_response.json()["id"],
        },
    )
    assert executed.status_code == 200, executed.text
    output = executed.json()["outputs"][0]
    assert output["is_virtual"] is False
    assert output["mask_path"]
    assert output["transformation"]["activity_mask"]["shape"] == "circle"
    assert 0.25 < output["transformation"]["mask_coverage"] < 0.5

    mask = cv2.cvtColor(
        imread_cn(output["mask_path"]), cv2.COLOR_BGR2GRAY
    )
    assert mask.shape == (80, 96)
    assert mask[40, 48] == 255
    assert mask[0, 0] == 0

    capture = cv2.VideoCapture(output["file_path"])
    ok, masked_frame = capture.read()
    capture.release()
    assert ok
    assert np.max(masked_frame[0, 0]) <= 5
    assert np.max(masked_frame[40, 48]) > 5
    assert source.read_bytes() == source_bytes

    assigned = client.post(
        "/api/v1/preprocessing/assignments",
        headers=auth_headers,
        json={
            "output_id": output["id"],
            "experiment_id": experiment["id"],
            "mouse_id": mice[0]["id"],
            "role": "focal",
            "phase": "test",
        },
    )
    assert assigned.status_code == 200, assigned.text
    workflow = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}",
        headers=auth_headers,
    ).json()
    workflow_video = next(
        item for item in workflow["videos"]
        if item.get("preprocess_output_id") == output["id"]
    )
    assert workflow_video["mask_path"] == output["mask_path"]

    tracked = client.post(
        "/api/v1/pipelines/track",
        headers=auth_headers,
        json={
            "experiment_id": experiment["id"],
            "mouse_ids": [mice[0]["id"]],
        },
    )
    assert tracked.status_code == 200, tracked.text
    results = tracked.json()["results"]
    assert len(results) == 1
    assert results[0]["ok"] is True
    assert results[0]["mask_applied"] is True
    assert results[0]["mask_path"] == output["mask_path"]

    polygon_recipe = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "name": "EPM 十字活动区域",
            "materialize": False,
            "operations": [{
                "type": "activity_mask",
                "mask": {
                    "shape": "polygon",
                    "coordinate_space": "normalized",
                    "points": [
                        {"x": 0.42, "y": 0.05},
                        {"x": 0.58, "y": 0.05},
                        {"x": 0.58, "y": 0.42},
                        {"x": 0.95, "y": 0.42},
                        {"x": 0.95, "y": 0.58},
                        {"x": 0.58, "y": 0.58},
                        {"x": 0.58, "y": 0.95},
                        {"x": 0.42, "y": 0.95},
                        {"x": 0.42, "y": 0.58},
                        {"x": 0.05, "y": 0.58},
                        {"x": 0.05, "y": 0.42},
                        {"x": 0.42, "y": 0.42},
                    ],
                },
            }],
        },
    ).json()
    polygon_output = client.post(
        "/api/v1/preprocessing/runs",
        headers=auth_headers,
        json={
            "recording_id": recording["id"],
            "recipe_id": polygon_recipe["id"],
        },
    ).json()["outputs"][0]
    assert polygon_output["is_virtual"] is True
    assert polygon_output["file_path"] == str(source.resolve())
    assert polygon_output["mask_path"]
    polygon_mask = cv2.cvtColor(
        imread_cn(polygon_output["mask_path"]), cv2.COLOR_BGR2GRAY
    )
    assert polygon_mask[40, 48] == 255
    assert polygon_mask[8, 8] == 0


def test_raw_delete_protection_and_cross_mouse_assignment_isolation(
    client, auth_headers, tmp_path
):
    project, experiment, mice = _project_experiment_and_mice(
        client, auth_headers
    )
    source = tmp_path / "shared-source.avi"
    _synthetic_quadrant_video(source)
    recording = client.post(
        "/api/v1/preprocessing/recordings/register",
        headers=auth_headers,
        json={"project_id": project["id"], "paths": [str(source)]},
    ).json()[0]
    recipe = client.post(
        "/api/v1/preprocessing/recipes",
        headers=auth_headers,
        json={
            "project_id": project["id"],
            "name": "跨鼠删除隔离",
            "materialize": False,
            "operations": [{"type": "grid_split", "rows": 1, "cols": 2}],
        },
    ).json()
    outputs = client.post(
        "/api/v1/preprocessing/runs",
        headers=auth_headers,
        json={"recording_id": recording["id"], "recipe_id": recipe["id"]},
    ).json()["outputs"]

    assignments = []
    for output, mouse in zip(outputs, mice[:2]):
        response = client.post(
            "/api/v1/preprocessing/assignments",
            headers=auth_headers,
            json={
                "output_id": output["id"],
                "experiment_id": experiment["id"],
                "mouse_id": mouse["id"],
                "slot_key": "test",
                "role": "focal",
            },
        )
        assert response.status_code == 200, response.text
        assignments.append(response.json())

    protected = client.delete(
        f"/api/v1/preprocessing/recordings/{recording['id']}",
        headers=auth_headers,
    )
    assert protected.status_code == 409
    assert "预处理子单元" in protected.text

    removed = client.delete(
        f"/api/v1/preprocessing/assignments/{assignments[0]['id']}",
        headers=auth_headers,
    )
    assert removed.status_code == 204
    remaining = client.get(
        f"/api/v1/preprocessing/assignments?experiment_id={experiment['id']}",
        headers=auth_headers,
    ).json()
    assert {item["id"] for item in remaining} == {assignments[1]["id"]}
    second_readiness = client.get(
        f"/api/v1/workflows/experiments/{experiment['id']}"
        f"/mice/{mice[1]['id']}/readiness",
        headers=auth_headers,
    ).json()
    assert second_readiness["ready"] is True
