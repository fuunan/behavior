"""17只小鼠五范式真实数据分析的可恢复执行脚本。

本脚本只通过 BehaviorApp REST/MCP 业务接口写入正式数据。分析过程可以分阶段
重复执行；每个阶段都先读取现有状态，避免因中断产生重复项目或重复实验记录。
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import json
import math
from pathlib import Path
from pathlib import PurePosixPath
import re
from typing import Any

import cv2
import numpy as np
import requests


ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "data" / "real_analysis_20260726_state.json"
BASE_URL = "http://127.0.0.1:8000/api/v1"
PROJECT_NAME = "Nlrp5 正式分析 2026-07"
PROJECT_DESCRIPTION = (
    "17只小鼠五范式真实数据分析；原始数据来自 "
    "raw/originals/legacy-import。装置尺寸由用户提供并已用于正式标尺，"
    "所有标定与分析保留可重分析版本。"
)

HET_M = {1, 3, 9, 10, 11, 15}
WT_M = {2, 8, 14, 16, 17}
HET_F = {4, 6}
WT_F = {5, 7, 12, 13}


class API:
    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()

    def request(
        self,
        method: str,
        path: str,
        *,
        timeout: float = 60,
        **kwargs: Any,
    ) -> Any:
        response = self.session.request(
            method,
            f"{self.base_url}{path}",
            timeout=timeout,
            **kwargs,
        )
        if not response.ok:
            raise RuntimeError(
                f"{method} {path} -> {response.status_code}: {response.text}"
            )
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def mcp(self, name: str, arguments: dict[str, Any]) -> Any:
        payload = self.request(
            "POST",
            "/agent/mcp",
            json={
                "jsonrpc": "2.0",
                "id": name,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
            timeout=3600,
        )
        if "error" in payload:
            raise RuntimeError(f"MCP {name}: {payload['error']}")
        result = payload["result"]
        if result.get("isError"):
            raise RuntimeError(f"MCP {name}: {result}")
        content = result.get("content") or []
        if not content:
            return None
        return json.loads(content[0]["text"])


def mouse_rows() -> list[dict[str, Any]]:
    rows = []
    for number in range(1, 18):
        sex = "M" if number in HET_M | WT_M else "F"
        genotype = "HET" if number in HET_M | HET_F else "WT"
        rows.append({
            "mouse_id": f"{number}-{genotype.title()}-{sex}",
            "sex": sex,
            "genotype": genotype,
            "strain_name": "",
            "cage_id": "",
            "status": "active",
            "extra_data": {
                "source_subject_number": number,
                "metadata_authority": (
                    "OF/NOR/EPM metadata; mouse 14 confirmed WT"
                ),
            },
        })
    return rows


def save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_state() -> dict[str, Any]:
    if not STATE_PATH.is_file():
        raise RuntimeError("尚未执行 setup 阶段")
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def recording_path(item: dict[str, Any]) -> Path:
    return ROOT / "raw" / Path(*str(item["storage_key"]).split("/"))


TIMESTAMP_PATTERN = re.compile(
    r"(?P<date>\d{4}-\d{2}-\d{2})_"
    r"(?P<hour>\d{2})_(?P<minute>\d{2})_(?P<second>\d{2})_0"
)


def video_timestamp(filename: str) -> datetime:
    matched = TIMESTAMP_PATTERN.search(filename)
    if matched is None:
        raise RuntimeError(f"视频文件名没有实验时间: {filename}")
    return datetime.fromisoformat(
        f"{matched.group('date')}T{matched.group('hour')}:"
        f"{matched.group('minute')}:{matched.group('second')}"
    )


def detect_cover_removed(path: Path, duration: float) -> float:
    """估计 Barnes 中央罩完全移开的时刻。

    中央罩存在时，圆盘中心 180×180 区域的亮像素比例很低；移开后白色平台
    占主要面积。候选值只用于技术子单元起点，之后仍进入轨迹复核。
    """
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise RuntimeError(f"无法读取 Barnes 视频: {path}")
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 30.0)
    half = max(45, round(min(width, height) * 0.09))
    cx, cy = width // 2, height // 2
    sample_step = max(1, round(fps * 0.2))
    max_frames = round(min(max(duration, 0), 15.0) * fps)
    times: list[float] = []
    bright_fractions: list[float] = []
    for frame_index in range(max_frames):
        ok, frame = capture.read()
        if not ok:
            break
        if frame_index % sample_step:
            continue
        times.append(frame_index / fps)
        gray = cv2.cvtColor(
            frame[cy - half:cy + half, cx - half:cx + half],
            cv2.COLOR_BGR2GRAY,
        )
        bright_fractions.append(float(np.mean(gray > 175)))
    capture.release()
    for index in range(max(0, len(times) - 4)):
        window = bright_fractions[index:index + 5]
        if len(window) == 5 and sum(value >= 0.70 for value in window) >= 4:
            return round(times[index], 3)
    # 没有中央罩或视频从移罩后才开始时，不人为丢弃开头。
    return 0.0


OF_GROUPS = {
    "5M_1-4": [2, 1, 11, 3],
    "5M_5": [8],
    "6F_1-4": [4, 6, 7, 13],
    "6F_5-6_6M_1-2": [12, 5, 17, 15],
    "6M_3-6": [9, 14, 10, 16],
}
THREE_GROUPS = {
    "15H-16W-17W-in-M": ([15, 16, 17], "in"),
    "1H-2W-3H-out-M": ([1, 2, 3], "out"),
    "4H-5W(in)-6H-out-F": ([4, 5, 6], "out"),
    "7W-12W-13W-in-F": ([7, 12, 13], "in"),
    "8W-11H-in-M": ([8, 11], "in"),
    "9H-10H-14W-out-M": ([9, 10, 14], "out"),
}
TARGET_CODE_TO_PHYSICAL_HOLE = {
    1: 11, 2: 13, 3: 15, 4: 16, 5: 18, 6: 20,
}
BARNES_TARGET_CODE_BY_MOUSE = {
    1: 1, 2: 2, 3: 3, 4: 1, 5: 2, 6: 3, 7: 4, 8: 4, 9: 1,
    10: 2, 11: 5, 12: 5, 13: 6, 14: 3, 15: 4, 16: 5, 17: 6,
}


def source_inventory(
    recordings: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    canonical = {
        item["storage_key"]: item
        for item in recordings
        if str(item.get("storage_key") or "").startswith(
            "originals/legacy-import/"
        )
        and recording_path(item).is_file()
    }
    sources: list[dict[str, Any]] = []
    for item in canonical.values():
        key = PurePosixPath(item["storage_key"])
        relative = PurePosixPath(*key.parts[2:])
        folder = relative.parts[0]
        filename = relative.name
        duration = float((item.get("media_info") or {}).get("duration_sec") or 0)
        if folder == "OF":
            group = filename.split("_2026-", 1)[0]
            mice = OF_GROUPS[group]
            sources.append({
                "paradigm": "OF",
                "recording": item,
                "mode": "grid",
                "start_sec": max(0.0, duration - 600.0),
                "end_sec": duration,
                "assignments": [
                    {"mouse_number": number, "slot_key": "test", "q": index}
                    for index, number in enumerate(mice, start=1)
                ],
            })
        elif folder == "new_object":
            phase = "familiarization" if "_old_" in filename else "test"
            group = filename.split(f"_{'old' if phase == 'familiarization' else 'new'}_", 1)[0]
            mice = OF_GROUPS[group]
            sources.append({
                "paradigm": "NOR",
                "recording": item,
                "mode": "grid",
                "start_sec": max(0.0, duration - 600.0),
                "end_sec": duration,
                "assignments": [
                    {"mouse_number": number, "slot_key": phase, "q": index}
                    for index, number in enumerate(mice, start=1)
                ],
            })
        elif folder == "三箱":
            stem = filename.split("_2026-", 1)[0]
            phase_number = int(stem.rsplit("-", 1)[1])
            group = stem.rsplit("-", 1)[0]
            mice, default_placement = THREE_GROUPS[group]
            assignments = []
            for index, number in enumerate(mice, start=1):
                placement = (
                    "in"
                    if group == "4H-5W(in)-6H-out-F" and number == 5
                    else default_placement
                )
                column = 1 if index in (1, 3) else 2
                social_side = (
                    "right" if placement == "in" and column == 1
                    else "left" if placement == "in"
                    else "left" if column == 1
                    else "right"
                )
                assignments.append({
                    "mouse_number": number,
                    "slot_key": f"phase{phase_number}",
                    "q": index,
                    "placement": placement,
                    "social_side": social_side,
                    "novel_side": (
                        "right" if social_side == "left" else "left"
                    ),
                })
            sources.append({
                "paradigm": "3CT",
                "recording": item,
                "mode": "grid",
                "start_sec": max(0.0, duration - 600.0),
                "end_sec": duration,
                "assignments": assignments,
            })
        elif folder == "十字高架" and len(relative.parts) == 2:
            number = int(re.match(r"(\d+)", filename).group(1))
            sources.append({
                "paradigm": "EPM",
                "recording": item,
                "mode": "epm_mask",
                "start_sec": max(0.0, duration - 600.0),
                "end_sec": duration,
                "assignments": [{
                    "mouse_number": number,
                    "slot_key": "test",
                    "q": None,
                }],
            })
        elif folder == "巴恩斯" and len(relative.parts) == 3:
            mouse_folder = relative.parts[1]
            folder_match = re.match(
                r"(?P<number>\d+)[a-z]+-[mf]-(?P<target>\d+)",
                mouse_folder.lower(),
            )
            if folder_match is None:
                continue
            if filename.lower().startswith("test5d"):
                slot_key = "probe"
                session_number = 5
                trial_number = None
                global_trial = None
            else:
                trial_match = re.match(r".*trie(?P<trial>\d+)", filename.lower())
                if trial_match is None:
                    continue
                global_trial = int(trial_match.group("trial"))
                slot_key = "training"
                session_number = (global_trial - 1) // 3 + 1
                trial_number = (global_trial - 1) % 3 + 1
            number = int(folder_match.group("number"))
            # 3号文件夹中较早的 trie11 实际属于8号；较晚者属于3号。
            if (
                number == 3
                and global_trial == 11
                and "15_37_04" in filename
            ):
                number = 8
            target_code = (
                4 if number == 8
                else int(folder_match.group("target"))
            )
            start_sec = detect_cover_removed(recording_path(item), duration)
            sources.append({
                "paradigm": "BARNES",
                "recording": item,
                "mode": "barnes_mask",
                "start_sec": start_sec,
                "end_sec": min(duration, start_sec + 300.0),
                "assignments": [{
                    "mouse_number": number,
                    "slot_key": slot_key,
                    "q": None,
                    "session_number": session_number,
                    "trial_number": trial_number,
                    "global_trial": global_trial,
                    "target_code": target_code,
                    "target_hole": TARGET_CODE_TO_PHYSICAL_HOLE[target_code],
                }],
            })
    expected = {"OF": 5, "NOR": 10, "3CT": 18, "EPM": 17, "BARNES": 221}
    actual = {
        paradigm: sum(item["paradigm"] == paradigm for item in sources)
        for paradigm in expected
    }
    if actual != expected:
        raise RuntimeError(f"真实源视频盘点不一致: {actual} != {expected}")
    return sources


def experiment_params(paradigm: str, assignment: dict[str, Any]) -> dict[str, Any]:
    common = {
        "analysis_window_policy": (
            "release_to_600s_or_video_end"
            if paradigm != "BARNES"
            else "cover_removed_to_escape_or_300s"
        ),
        "provisional_calibration": False,
        "calibration_source": "user_provided_apparatus_dimensions",
        "recalibration_creates_new_analysis_version": True,
    }
    if paradigm == "OF":
        return {
            **common,
            "arena_width_cm": 40.0,
            "arena_depth_cm": 40.0,
            "arena_height_cm": 30.0,
        }
    if paradigm == "NOR":
        return {
            **common,
            "arena_width_cm": 40.0,
            "arena_depth_cm": 40.0,
            "arena_height_cm": 30.0,
            "familiar_object_position": "upper_left",
            "novel_object_position": "lower_right",
        }
    if paradigm == "3CT":
        return {
            **common,
            "apparatus_width_cm": 60.0,
            "apparatus_depth_cm": 40.0,
            "wall_height_cm": 22.0,
            "phase1": "habituation",
            "phase2": "sociability",
            "phase3": "social_novelty",
            "placement": assignment["placement"],
            "phase2_social_side": assignment["social_side"],
            "phase3_novel_side": assignment["novel_side"],
        }
    if paradigm == "EPM":
        return {
            **common,
            "closed_arm_length_cm": 67.2,
            "open_arm_length_cm": 67.5,
            "apparatus_height_cm": 63.0,
        }
    return {
        **common,
        "arena_diameter_cm": 100.0,
        "apparatus_height_cm": 89.0,
        "hole_count": 20,
        "hole_1_position": "top",
        "hole_numbering": "counterclockwise",
        "target_position_code": assignment["target_code"],
        "target_hole": assignment["target_hole"],
    }


def ensure_experiment_records(
    api: API,
    state: dict[str, Any],
    sources: list[dict[str, Any]],
) -> dict[str, dict[str, int]]:
    performed: dict[tuple[int, str], datetime] = {}
    first_assignment: dict[tuple[int, str], dict[str, Any]] = {}
    for source in sources:
        when = video_timestamp(source["recording"]["filename"])
        for assignment in source["assignments"]:
            key = (assignment["mouse_number"], source["paradigm"])
            performed[key] = min(performed.get(key, when), when)
            first_assignment.setdefault(key, assignment)
    existing = api.mcp(
        "behaviorapp.list_project_experiment_records",
        {"project_id": state["project_id"]},
    )
    by_key = {
        (int(item["mouse_label"].split("-", 1)[0]), item["paradigm"]): item
        for item in existing
    }
    mouse_ids = {
        int(label.split("-", 1)[0]): db_id
        for label, db_id in state["mice"].items()
    }
    labels = {
        "OF": "旷场",
        "NOR": "新物体识别",
        "3CT": "三箱社交",
        "EPM": "十字高架",
        "BARNES": "Barnes迷宫",
    }
    for key in sorted(performed):
        number, paradigm = key
        if key in by_key:
            continue
        when = performed[key]
        result = api.mcp(
            "behaviorapp.create_mouse_experiment",
            {
                "mouse_id": mouse_ids[number],
                "name": f"{labels[paradigm]} · {when:%Y-%m-%d}",
                "paradigm": paradigm,
                "performed_at": when.isoformat(),
                "repeat_number": 1,
                "status": "pending",
                "notes": "真实实验数据；由已确认的采集记录和原始视频建立。",
                "params": experiment_params(
                    paradigm, first_assignment[key]
                ),
                "extra_data": {
                    "real_analysis": True,
                    "source_root": "raw/originals/legacy-import",
                },
            },
        )
        by_key[key] = {
            **result,
            "mouse_label": next(
                label for label, db_id in state["mice"].items()
                if db_id == mouse_ids[number]
            ),
            "paradigm": paradigm,
        }
    if len(by_key) != 85:
        raise RuntimeError(f"逐鼠实验记录应为85条，实际为{len(by_key)}条")
    return {
        f"{number}:{paradigm}": {
            "record_id": int(item["record_id"]),
            "experiment_id": int(item["experiment_id"]),
        }
        for (number, paradigm), item in by_key.items()
    }


def recipe_operation(source: dict[str, Any]) -> dict[str, Any]:
    common = {
        "start_sec": round(float(source["start_sec"]), 3),
        "end_sec": round(float(source["end_sec"]), 3),
    }
    if source["mode"] == "grid":
        return {"type": "grid_split", "rows": 2, "cols": 2, **common}
    if source["mode"] == "epm_mask":
        return {
            "type": "activity_mask",
            "mask": {
                "shape": "polygon",
                "coordinate_space": "pixel",
                "points": [
                    {"x": 595, "y": 155}, {"x": 704, "y": 155},
                    {"x": 704, "y": 380}, {"x": 910, "y": 395},
                    {"x": 910, "y": 510}, {"x": 705, "y": 510},
                    {"x": 702, "y": 730}, {"x": 585, "y": 730},
                    {"x": 585, "y": 510}, {"x": 375, "y": 505},
                    {"x": 375, "y": 375}, {"x": 595, "y": 380},
                ],
                "margin_px": 8,
            },
            **common,
        }
    return {
        "type": "activity_mask",
        "mask": {
            "shape": "circle",
            "coordinate_space": "pixel",
            "center": {"x": 640, "y": 480},
            "radius": 435,
            "margin_px": 0,
        },
        **common,
    }


def expected_spatial_codes(source: dict[str, Any]) -> set[str]:
    if source["mode"] == "grid":
        return {f"Q{index:02d}-R{row}C{col}" for index, (row, col) in enumerate(
            ((1, 1), (1, 2), (2, 1), (2, 2)), start=1
        )}
    return {
        "MASK-POLYGON" if source["mode"] == "epm_mask" else "MASK-CIRCLE"
    }


def ensure_outputs(
    api: API,
    state: dict[str, Any],
    sources: list[dict[str, Any]],
) -> dict[str, dict[str, int]]:
    recipes = api.request(
        "GET", "/preprocessing/recipes",
        params={"project_id": state["project_id"]},
    )
    recipes_by_name = {item["name"]: item for item in recipes}
    output_maps: dict[str, dict[str, int]] = {}
    total = len(sources)
    for index, source in enumerate(sorted(
        sources, key=lambda item: item["recording"]["id"]
    ), start=1):
        recording = source["recording"]
        operation = recipe_operation(source)
        codes = expected_spatial_codes(source)
        existing = api.request(
            "GET",
            "/preprocessing/outputs",
            params={"recording_id": recording["id"]},
        )
        matched = {}
        for output in existing:
            transform = output.get("transformation") or {}
            identity = transform.get("identity") or {}
            if (
                identity.get("spatial_code") in codes
                and abs(float(transform.get("start_sec") or 0) - operation["start_sec"]) < 0.01
                and abs(float(transform.get("end_sec") or 0) - operation["end_sec"]) < 0.01
            ):
                matched[identity["spatial_code"]] = output["id"]
        if set(matched) != codes:
            recipe_name = (
                f"REAL-{recording['id']}-{source['mode']}-"
                f"{operation['start_sec']:.3f}-{operation['end_sec']:.3f}"
            )
            recipe = recipes_by_name.get(recipe_name)
            if recipe is None:
                recipe = api.mcp(
                    "behaviorapp.create_preprocess_recipe",
                    {
                        "project_id": state["project_id"],
                        "name": recipe_name,
                        "operations": [operation],
                        "materialize": False,
                    },
                )
                recipes_by_name[recipe_name] = recipe
            executed = api.mcp(
                "behaviorapp.execute_preprocessing",
                {
                    "recording_id": recording["id"],
                    "recipe_id": recipe["id"],
                },
            )
            matched = {
                item["transformation"]["identity"]["spatial_code"]: item["id"]
                for item in executed["outputs"]
            }
        output_maps[str(recording["id"])] = matched
        if index % 25 == 0 or index == total:
            print(f"preprocessing {index}/{total}", flush=True)
    return output_maps


def ensure_acquisitions_and_assignments(
    api: API,
    state: dict[str, Any],
    sources: list[dict[str, Any]],
    records: dict[str, dict[str, int]],
    outputs: dict[str, dict[str, int]],
) -> dict[str, int]:
    mouse_ids = {
        int(label.split("-", 1)[0]): db_id
        for label, db_id in state["mice"].items()
    }
    source_by_paradigm: dict[str, list[dict[str, Any]]] = {}
    for source in sources:
        source_by_paradigm.setdefault(source["paradigm"], []).append(source)
    existing = api.request(
        "GET",
        "/preprocessing/acquisitions",
        params={"project_id": state["project_id"]},
    )
    by_name = {item["name"]: item for item in existing}
    acquisition_ids: dict[str, int] = {}
    for paradigm, paradigm_sources in source_by_paradigm.items():
        rules = []
        recording_ids = []
        for source in paradigm_sources:
            recording = source["recording"]
            recording_ids.append(recording["id"])
            for assignment in source["assignments"]:
                code = (
                    f"Q{assignment['q']:02d}-R"
                    f"{1 if assignment['q'] <= 2 else 2}C"
                    f"{1 if assignment['q'] in (1, 3) else 2}"
                    if assignment["q"] is not None
                    else "MASK-POLYGON"
                    if source["mode"] == "epm_mask"
                    else "MASK-CIRCLE"
                )
                record = records[
                    f"{assignment['mouse_number']}:{paradigm}"
                ]
                note_parts = [
                    "真实数据自动分配草稿经确认",
                    f"源={recording['relative_path']}",
                ]
                if assignment.get("global_trial"):
                    note_parts.append(
                        f"全局训练轮次={assignment['global_trial']}"
                    )
                rules.append({
                    "match": {
                        "recording_id": recording["id"],
                        "spatial_code": code,
                    },
                    "target": {
                        "experiment_id": record["experiment_id"],
                        "mouse_id": mouse_ids[assignment["mouse_number"]],
                        "slot_key": assignment["slot_key"],
                        "session_number": assignment.get("session_number"),
                        "trial_number": assignment.get("trial_number"),
                        "role": "focal",
                        "assignment_note": "；".join(note_parts),
                    },
                })
        name = f"真实数据采集记录 · {paradigm}"
        acquisition = by_name.get(name)
        if acquisition is None:
            acquisition = api.mcp(
                "behaviorapp.create_raw_acquisition",
                {
                    "project_id": state["project_id"],
                    "name": name,
                    "paradigm": paradigm,
                    "acquired_at": min(
                        video_timestamp(item["recording"]["filename"])
                        for item in paradigm_sources
                    ).isoformat(),
                    "notes": (
                        "依据用户确认的metadata、视频象限、阶段和轮次建立；"
                        "正式分配可回溯到源视频与技术子单元。"
                    ),
                    "recording_ids": sorted(set(recording_ids)),
                    "assignment_rules": rules,
                },
            )
        result = api.mcp(
            "behaviorapp.confirm_raw_assignment_drafts",
            {"acquisition_id": acquisition["id"]},
        )
        acquisition_ids[paradigm] = acquisition["id"]
        print(
            f"{paradigm}: confirmed "
            f"{len(result['confirmed_assignments'])} new assignments",
            flush=True,
        )
    return acquisition_ids


def ingest(api: API) -> dict[str, Any]:
    state = load_state()
    recordings = api.request(
        "GET", "/preprocessing/recordings", timeout=120
    )
    sources = source_inventory(recordings)
    records = ensure_experiment_records(api, state, sources)
    state["experiment_records"] = records
    save_state(state)
    outputs = ensure_outputs(api, state, sources)
    state["preprocess_outputs"] = outputs
    save_state(state)
    acquisitions = ensure_acquisitions_and_assignments(
        api, state, sources, records, outputs
    )
    state["acquisitions"] = acquisitions
    state["ingest_complete"] = True
    save_state(state)
    return {
        "project_id": state["project_id"],
        "experiment_record_count": len(records),
        "source_video_count": len(sources),
        "preprocess_output_count": sum(
            len(item) for item in outputs.values()
        ),
        "acquisitions": acquisitions,
    }


def _scale_line(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    real_length: float,
) -> dict[str, float | str]:
    pixel_length = math.hypot(x2 - x1, y2 - y1)
    return {
        "x1": x1,
        "y1": y1,
        "x2": x2,
        "y2": y2,
        "pixel_length": pixel_length,
        "real_length": real_length,
        "unit": "cm",
        "pixel2cm": real_length / pixel_length,
    }


def _social_side_by_mouse() -> dict[int, str]:
    result: dict[int, str] = {}
    for group, (mice, default_placement) in THREE_GROUPS.items():
        for index, number in enumerate(mice, start=1):
            placement = (
                "in"
                if group == "4H-5W(in)-6H-out-F" and number == 5
                else default_placement
            )
            column = 1 if index in (1, 3) else 2
            result[number] = (
                "right" if placement == "in" and column == 1
                else "left" if placement == "in"
                else "left" if column == 1
                else "right"
            )
    return result


def _three_assignment_by_mouse(mouse_number: int) -> dict[str, str]:
    for group, (mice, default_placement) in THREE_GROUPS.items():
        if mouse_number not in mice:
            continue
        index = mice.index(mouse_number) + 1
        placement = (
            "in"
            if group == "4H-5W(in)-6H-out-F" and mouse_number == 5
            else default_placement
        )
        column = 1 if index in (1, 3) else 2
        social_side = (
            "right" if placement == "in" and column == 1
            else "left" if placement == "in"
            else "left" if column == 1
            else "right"
        )
        return {
            "placement": placement,
            "social_side": social_side,
            "novel_side": "right" if social_side == "left" else "left",
        }
    raise KeyError(mouse_number)


def _barnes_holes() -> list[dict[str, float | int]]:
    """实拍 1280×960 画面中的 20 个洞位。

    1号物理洞位位于正上方，编号按画面逆时针方向增加。洞位仍保存于逐鼠
    标定中，用户之后量尺或拖动洞位会产生新的分析版本。
    """
    center_x, center_y = 640.0, 480.0
    ring_radius = 392.0
    holes: list[dict[str, float | int]] = []
    for number in range(1, 21):
        angle = -math.pi / 2 - (number - 1) * math.tau / 20
        holes.append({
            "number": number,
            "cx": center_x + math.cos(angle) * ring_radius,
            "cy": center_y + math.sin(angle) * ring_radius,
            "radius": 22.0,
        })
    return holes


def calibration_config(paradigm: str, mouse_number: int) -> dict[str, Any]:
    if paradigm in {"OF", "NOR"}:
        line = _scale_line(177, 360, 426, 360, 40.0)
        common = {
            "arena": {"x1": 177, "y1": 112, "x2": 426, "y2": 360},
            "pixel2cm": line["pixel2cm"],
            "scale_line": line,
            "_canvas": {"width": 640, "height": 480},
            "calibration_status": "device_dimension_calibrated",
        }
        if paradigm == "OF":
            return common
        return {
            **common,
            # 用户已确认：测试期左上为熟悉物、右下为新物。
            # 物体半径约 22 px；外加约 2 cm 鼻尖探索距离（约 12 px）。
            "old_object": {"cx": 238, "cy": 179, "r": 35},
            "new_object": {"cx": 361, "cy": 291, "r": 35},
            "max_exploration_angle_deg": 60.0,
        }
    if paradigm == "3CT":
        line = _scale_line(56, 392, 606, 392, 60.0)
        return {
            "left_rect": {"x1": 55, "y1": 52, "x2": 238, "y2": 397},
            "right_rect": {"x1": 427, "y1": 52, "x2": 607, "y2": 397},
            "left_zone": {"x1": 78, "y1": 135, "x2": 222, "y2": 286},
            "right_zone": {"x1": 443, "y1": 135, "x2": 587, "y2": 286},
            # 网杯内的刺激鼠会产生运动前景，必须从“焦点鼠追踪”中排除；
            # 杯外鼻尖仍可进入上面的交互区并计入社交探索。
            "tracking_exclusions": [
                {"shape": "circle", "cx": 154, "cy": 210, "radius": 45},
                {"shape": "circle", "cx": 510, "cy": 210, "radius": 45},
            ],
            "social_side": _social_side_by_mouse()[mouse_number],
            "pixel2cm": line["pixel2cm"],
            "scale_line": line,
            "_canvas": {"width": 640, "height": 480},
            "calibration_status": "device_dimension_calibrated",
        }
    if paradigm == "EPM":
        line = _scale_line(
            668.876, 417.648, 668.876, 178.638, 67.2
        )
        return {
            "open_arms": [
                {"x1": 386.4895, "y1": 384.0, "x2": 594.8192, "y2": 495.1527},
                {"x1": 697.0121, "y1": 401.747, "x2": 901.3980, "y2": 501.0684},
            ],
            "close_arms": [
                {"x1": 598.763, "y1": 163.666, "x2": 697.012, "y2": 415.550},
                {"x1": 592.847, "y1": 469.518, "x2": 695.040, "y2": 721.402},
            ],
            "pixel2cm": line["pixel2cm"],
            "closed_arm_length_cm": 67.2,
            "open_arm_length_cm": 67.5,
            "apparatus_height_cm": 63.0,
            "scale_line": line,
            "_canvas": {"width": 1280, "height": 960},
            "calibration_status": "device_dimension_calibrated",
        }
    if paradigm == "BARNES":
        line = _scale_line(205, 480, 1075, 480, 100.0)
        target_code = BARNES_TARGET_CODE_BY_MOUSE[mouse_number]
        return {
            "target_hole": TARGET_CODE_TO_PHYSICAL_HOLE[target_code],
            "holes": _barnes_holes(),
            "arena": {"cx": 640, "cy": 480, "radius": 435},
            "pixel2cm": line["pixel2cm"],
            "arena_diameter_cm": 100.0,
            "apparatus_height_cm": 89.0,
            "max_duration_sec": 300,
            "start_rule": "cover_removed",
            "end_rule": "whole_body_in_escape_box",
            "video_overrides": {},
            "canvas_size": {"width": 1280, "height": 960},
            "scale_line": line,
            "calibration_status": "device_dimension_calibrated",
        }
    raise KeyError(paradigm)


def calibrate(api: API) -> dict[str, Any]:
    state = load_state()
    if not state.get("ingest_complete"):
        raise RuntimeError("请先执行 ingest 阶段")
    api.request(
        "PATCH",
        f"/projects/{state['project_id']}",
        json={"description": PROJECT_DESCRIPTION},
    )
    saved = 0
    for number in range(1, 18):
        mouse_label = next(
            label for label in state["mice"]
            if int(label.split("-", 1)[0]) == number
        )
        for paradigm in ("OF", "NOR", "3CT", "EPM", "BARNES"):
            record = state["experiment_records"][
                f"{number}:{paradigm}"
            ]
            experiment_id = record["experiment_id"]
            config = calibration_config(paradigm, number)
            assignment: dict[str, Any] = {}
            if paradigm == "3CT":
                assignment = _three_assignment_by_mouse(number)
            elif paradigm == "BARNES":
                target_code = BARNES_TARGET_CODE_BY_MOUSE[number]
                assignment = {
                    "target_code": target_code,
                    "target_hole": TARGET_CODE_TO_PHYSICAL_HOLE[target_code],
                }
            api.mcp(
                "behaviorapp.update_mouse_experiment",
                {
                    "mouse_id": state["mice"][mouse_label],
                    "record_id": record["record_id"],
                    "params": experiment_params(paradigm, assignment),
                },
            )
            if paradigm == "BARNES":
                # Barnes 专用工作流承载逐训练轮次结果。
                barnes_config = {
                    key: value for key, value in config.items()
                    if key != "calibration_status"
                }
                barnes_config["scale_line"] = {
                    key: value
                    for key, value in config["scale_line"].items()
                    if key != "unit"
                }
                api.mcp(
                    "behaviorapp.set_barnes_calibration",
                    {
                        "experiment_id": experiment_id,
                        "mouse_label": mouse_label,
                        "calibration": barnes_config,
                    },
                )
                # 同时写入统一工作流，确保 UI 和通用 Agent 都能读取标定状态。
                api.mcp(
                    "behaviorapp.set_calibration",
                    {
                        "experiment_id": experiment_id,
                        "scope": mouse_label,
                        "config": config,
                    },
                )
            else:
                api.mcp(
                    "behaviorapp.set_calibration",
                    {
                        "experiment_id": experiment_id,
                        "scope": "experiment",
                        "config": config,
                        "save_as_default": number == 1,
                    },
                )
            saved += 1
    state["calibration_complete"] = True
    state["calibration_count"] = saved
    save_state(state)
    return {"calibration_count": saved}


REPRESENTATIVE_MOUSE_NUMBERS = (1, 13)
REPRESENTATIVE_PARADIGMS = ("OF", "NOR", "EPM", "3CT")


def _representative_subject(
    state: dict[str, Any],
    mouse_number: int,
) -> tuple[str, int]:
    label = next(
        item for item in state["mice"]
        if int(item.split("-", 1)[0]) == mouse_number
    )
    return label, int(state["mice"][label])


def _save_trajectory_preview(
    api: API,
    experiment_id: int,
    analysis_id: str,
    paradigm: str,
    mouse_number: int,
) -> str:
    directory = ROOT / "data" / "representative_review"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (
        f"{paradigm}_{mouse_number:02d}_{analysis_id}_trajectory.jpg"
    )
    response = api.session.get(
        (
            f"{api.base_url}/workflows/experiments/{experiment_id}"
            f"/analyses/{analysis_id}/trajectory-preview"
        ),
        timeout=120,
    )
    response.raise_for_status()
    path.write_bytes(response.content)
    return str(path)


def _analyze_representative_task(
    state: dict[str, Any],
    mouse_number: int,
    paradigm: str,
) -> dict[str, Any]:
    api = API()
    subject_label, mouse_id = _representative_subject(
        state, mouse_number
    )
    record = state["experiment_records"][f"{mouse_number}:{paradigm}"]
    experiment_id = int(record["experiment_id"])
    workflow = api.mcp(
        "behaviorapp.get_workflow",
        {"experiment_id": experiment_id},
    )
    accepted = next(
        (
            item for item in workflow.get("analyses", [])
            if item.get("subject_label") == subject_label
            and item.get("review_status") == "accepted"
        ),
        None,
    )
    if accepted is not None:
        # 再次确认一个已解决事件会触发幂等的统计结果同步，用于补齐
        # Agent结果入库功能上线前已经接受的正式版本。
        review = next(
            (
                item for item in workflow.get("review_events", [])
                if item.get("analysis_id") == accepted["id"]
            ),
            None,
        )
        if review is not None:
            api.mcp(
                "behaviorapp.resolve_review",
                {
                    "experiment_id": experiment_id,
                    "event_id": review["id"],
                    "action": "confirm",
                    "note": "已接受版本幂等同步至统计结果库",
                },
            )
        preview = _save_trajectory_preview(
            api,
            experiment_id,
            accepted["id"],
            paradigm,
            mouse_number,
        )
        return {
            "key": f"{mouse_number}:{paradigm}",
            "mouse_number": mouse_number,
            "subject_label": subject_label,
            "paradigm": paradigm,
            "experiment_id": experiment_id,
            "analysis_id": accepted["id"],
            "status": "accepted_existing",
            "tracking_qc": accepted.get("tracking_qc") or {},
            "preview_path": preview,
        }

    result = api.mcp(
        "behaviorapp.analyze",
        {
            "experiment_id": experiment_id,
            "subject_label": subject_label,
            "mouse_id": mouse_id,
            "tracking_mode": "assigned_video",
        },
    )
    preview = _save_trajectory_preview(
        api,
        experiment_id,
        result["id"],
        paradigm,
        mouse_number,
    )
    quality = result.get("tracking_qc") or {}
    return {
        "key": f"{mouse_number}:{paradigm}",
        "mouse_number": mouse_number,
        "subject_label": subject_label,
        "paradigm": paradigm,
        "experiment_id": experiment_id,
        "analysis_id": result["id"],
        "status": "review_pending",
        "tracking_qc": quality,
        "indicators": result.get("indicators") or {},
        "preview_path": preview,
    }


def analyze_representatives(workers: int = 3) -> dict[str, Any]:
    state = load_state()
    if not state.get("calibration_complete"):
        raise RuntimeError("请先完成 calibrate 阶段")
    tasks = [
        (mouse_number, paradigm)
        for paradigm in REPRESENTATIVE_PARADIGMS
        for mouse_number in REPRESENTATIVE_MOUSE_NUMBERS
    ]
    workers = max(1, min(int(workers), len(tasks), 4))
    progress = state.setdefault("representative_analysis", {})
    completed: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(
                _analyze_representative_task,
                state,
                mouse_number,
                paradigm,
            ): (mouse_number, paradigm)
            for mouse_number, paradigm in tasks
        }
        for future in as_completed(futures):
            mouse_number, paradigm = futures[future]
            key = f"{mouse_number}:{paradigm}"
            try:
                result = future.result()
                progress[key] = result
                completed.append(result)
                quality = result.get("tracking_qc") or {}
                print(
                    f"[{len(completed) + len(failed)}/{len(tasks)}] "
                    f"{key} {result['status']} "
                    f"jumps={quality.get('jump_count', 0)} "
                    f"missing={quality.get('missing_fraction', 0)}",
                    flush=True,
                )
            except Exception as error:
                failure = {
                    "key": key,
                    "mouse_number": mouse_number,
                    "paradigm": paradigm,
                    "status": "failed",
                    "error": str(error),
                }
                progress[key] = failure
                failed.append(failure)
                print(
                    f"[{len(completed) + len(failed)}/{len(tasks)}] "
                    f"{key} FAILED {error}",
                    flush=True,
                )
            state["representative_analysis_updated_at"] = (
                datetime.now().astimezone().isoformat(timespec="seconds")
            )
            save_state(state)
    return {
        "workers": workers,
        "requested": len(tasks),
        "completed": len(completed),
        "failed": failed,
        "results": sorted(
            completed,
            key=lambda item: (
                REPRESENTATIVE_PARADIGMS.index(item["paradigm"]),
                item["mouse_number"],
            ),
        ),
    }


def setup(api: API) -> dict[str, Any]:
    projects = api.request("GET", "/projects")
    for project in projects:
        # 上一次因命令行编码产生的项目从未绑定视频或分析结果，可以安全清理。
        if (
            project["id"] == 22
            and "�" in project["name"]
            and project["experiment_count"] == 0
        ):
            api.request("DELETE", f"/projects/{project['id']}")
    projects = api.request("GET", "/projects")
    project = next(
        (item for item in projects if item["name"] == PROJECT_NAME),
        None,
    )
    if project is None:
        project = api.request(
            "POST",
            "/projects",
            json={
                "name": PROJECT_NAME,
                "description": PROJECT_DESCRIPTION,
            },
        )
    elif project.get("description") != PROJECT_DESCRIPTION:
        project = api.request(
            "PATCH",
            f"/projects/{project['id']}",
            json={"description": PROJECT_DESCRIPTION},
        )

    mice = api.request(
        "GET", "/mice", params={"project_id": project["id"]}
    )
    if not mice:
        imported = api.request(
            "POST",
            "/mice/import",
            json={"project_id": project["id"], "rows": mouse_rows()},
        )
        if imported.get("errors"):
            raise RuntimeError(f"小鼠导入失败: {imported['errors']}")
        mice = api.request(
            "GET", "/mice", params={"project_id": project["id"]}
        )
    if len(mice) != 17:
        raise RuntimeError(f"正式项目小鼠数量应为17，实际为{len(mice)}")

    # 不指定项目时同步到跨项目的预处理暂存区。修复后的 Raw 仍在正式分配前
    # 保持项目无关，符合产品基线。
    repaired = api.request(
        "POST",
        "/preprocessing/recordings/sync-library",
        timeout=3600,
    )
    recordings = api.request(
        "GET", "/preprocessing/recordings", timeout=120
    )
    canonical = []
    missing = []
    for item in recordings:
        storage_key = str(item.get("storage_key") or "")
        if not storage_key.startswith("originals/legacy-import/"):
            continue
        path = ROOT / "raw" / Path(*storage_key.split("/"))
        if path.is_file():
            canonical.append(item)
        else:
            missing.append(item["id"])
    by_key = {item["storage_key"]: item for item in canonical}
    if len(by_key) != 305:
        raise RuntimeError(
            "Raw素材应有305个唯一视频，"
            f"实际可读取{len(by_key)}个；失效记录ID={missing[:20]}"
        )

    agent_mice = api.mcp(
        "behaviorapp.list_mice", {"project_id": project["id"]}
    )
    if len(agent_mice) != 17:
        raise RuntimeError("Agent入口未能读取完整的17只小鼠")

    state = {
        "project_id": project["id"],
        "project_name": project["name"],
        "mice": {item["mouse_id"]: item["id"] for item in mice},
        "raw_recording_count": len(by_key),
        "raw_repaired_or_added": len(repaired),
        "setup_complete": True,
    }
    save_state(state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "phase",
        choices=[
            "setup", "ingest", "calibrate", "analyze-representatives",
        ],
        help="要执行的可恢复阶段",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=3,
        help="代表实验并行数，默认3，最大4",
    )
    args = parser.parse_args()
    api = API()
    if args.phase == "setup":
        result = setup(api)
    elif args.phase == "ingest":
        result = ingest(api)
    elif args.phase == "calibrate":
        result = calibrate(api)
    elif args.phase == "analyze-representatives":
        result = analyze_representatives(args.workers)
    else:  # pragma: no cover
        raise AssertionError(args.phase)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
