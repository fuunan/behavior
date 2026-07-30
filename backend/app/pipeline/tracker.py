# -*- coding: utf-8 -*-
"""小鼠追踪 — 可复现的背景差分算法。"""
import os
import csv
import hashlib
from typing import Callable
import cv2
import numpy as np
from backend.app.pipeline.file_utils import find_file_recursive, imread_cn, imwrite_cn


TRACKER_ALGORITHM_VERSION = (
    "bgdiff-continuity-keypoints-v17-barnes-dark-subject-scaled-anchor"
)


class TrackingCanceled(RuntimeError):
    """Raised at cooperative checkpoints when the owning analysis job is canceled."""


def _technical_frame(frame, transformation):
    """在内存中应用虚拟视频的确定性空间变换。"""
    transformation = transformation or {}
    crop = transformation.get("crop") or {}
    if crop:
        x = max(0, int(crop.get("x", 0)))
        y = max(0, int(crop.get("y", 0)))
        width = max(1, int(crop.get("width", frame.shape[1] - x)))
        height = max(1, int(crop.get("height", frame.shape[0] - y)))
        frame = frame[y:y + height, x:x + width]
    rotate = int(transformation.get("rotate", 0)) % 360
    if rotate == 90:
        frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    elif rotate == 180:
        frame = cv2.rotate(frame, cv2.ROTATE_180)
    elif rotate == 270:
        frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return frame


def _bounding_box_gap(first, second):
    """返回两个外接矩形之间的最短欧氏距离（相交时为 0）。"""
    ax, ay, aw, ah = cv2.boundingRect(first)
    bx, by, bw, bh = cv2.boundingRect(second)
    horizontal = max(ax - (bx + bw), bx - (ax + aw), 0)
    vertical = max(ay - (by + bh), by - (ay + ah), 0)
    return float(np.hypot(horizontal, vertical))


def _group_nearby_contours(contours, max_gap_px):
    """合并同一鼠体被腐蚀或装置边缘切开的相邻前景碎片。"""
    groups = [[contour] for contour in contours]
    if max_gap_px <= 0:
        return groups
    merged = True
    while merged:
        merged = False
        for first_index in range(len(groups)):
            for second_index in range(first_index + 1, len(groups)):
                if min(
                    _bounding_box_gap(first, second)
                    for first in groups[first_index]
                    for second in groups[second_index]
                ) <= max_gap_px:
                    groups[first_index].extend(groups.pop(second_index))
                    merged = True
                    break
            if merged:
                break
    return groups


def _identity_candidate_allowed(
    candidate,
    exclusions,
    *,
    conservative,
    has_previous,
    missed_frames,
    max_gap_frames,
    previous_area,
):
    """Keep a focal-mouse candidate without silently switching identities.

    The cage centre is never a valid focal-mouse centroid.  After a tracking
    gap, use a slightly wider guard and a loose area-consistency check.  A
    rejected candidate becomes an explicit missing frame, which is safer than
    fabricating a continuous trajectory for the stimulus mouse.
    """
    distances = [
        float(np.hypot(
            candidate["x"] - exclusion["cx"],
            candidate["y"] - exclusion["cy"],
        ))
        for exclusion in exclusions
    ]
    inside_core = any(
        distance <= exclusion["radius"]
        for distance, exclusion in zip(distances, exclusions)
    )
    # Never acquire or reacquire an identity from inside a stimulus cage.
    # A continuously linked focal mouse may enter the cage footprint; that is
    # retained as cage-climbing behaviour rather than erased from the video.
    if inside_core and (not has_previous or missed_frames > 0):
        return False
    # The extra guard is for short ambiguity around an occlusion.  Keeping it
    # forever after a long loss can prevent the real mouse from ever being
    # acquired again, so long-gap acquisition falls back to the hard core.
    if conservative and 0 < missed_frames < max_gap_frames:
        if any(
            distance <= exclusion["radius"] * 1.18
            for distance, exclusion in zip(distances, exclusions)
        ):
            return False
        if previous_area:
            area_ratio = candidate["area"] / max(previous_area, 1.0)
            if not 0.35 <= area_ratio <= 2.8:
                return False
    return True


def track_one_mouse(
    video_path,
    bg_dir,
    csv_dir,
    mask_path=None,
    *,
    output_name=None,
    parameters=None,
    transformation=None,
    progress_callback: Callable[[float], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
):
    """追踪单只小鼠 — 背景差分算法

    mask_path: 可选二值掩膜路径（白色=有效区域），追踪限制在掩膜区域内
    parameters: 用户可理解的追踪参数，包括背景采样数、差异阈值和目标面积范围。
    """
    parameters = parameters or {}
    progress_callback = progress_callback or (lambda _progress: None)
    cancel_check = cancel_check or (lambda: False)
    if cancel_check():
        raise TrackingCanceled("分析任务已由用户取消")
    progress_callback(0.0)
    background_samples = max(10, min(500, int(parameters.get("background_samples", 100))))
    difference_threshold = max(1, min(255, int(parameters.get("difference_threshold", 50))))
    min_area_px = max(0.0, float(parameters.get("min_area_px", 20)))
    max_area_px = max(min_area_px + 1, float(parameters.get("max_area_px", 2000)))
    continuation_min_area_px = max(
        3.0,
        min_area_px * max(
            0.05,
            min(1.0, float(parameters.get("continuation_min_area_ratio", 1.0))),
        ),
    )
    max_link_distance_px = max(
        1.0, float(parameters.get("max_link_distance_px", 45))
    )
    max_gap_frames = max(0, int(parameters.get("max_gap_frames", 15)))
    component_merge_distance_px = max(
        0.0, float(parameters.get("component_merge_distance_px", 25))
    )
    erosion_iterations = max(
        0, min(5, int(parameters.get("erosion_iterations", 2)))
    )
    background_method = str(
        parameters.get("background_method", "mean")
    ).strip().lower()
    if background_method not in {"mean", "median", "bright_percentile"}:
        background_method = "mean"
    requested_backend = str(
        parameters.get("compute_backend")
        or parameters.get("tracking_backend")
        or "cpu_opencv"
    ).strip().lower()

    name = output_name or os.path.basename(video_path).rsplit('.', 1)[0]
    csv_out = os.path.join(csv_dir, f"{name}.csv")
    bg_out = os.path.join(bg_dir, f"{name}.png")
    if os.path.exists(csv_out):
        return name, True

    # 加载掩膜
    track_mask = None
    if mask_path and os.path.exists(mask_path):
        mask_image = imread_cn(mask_path)
        if mask_image is not None:
            track_mask = cv2.cvtColor(mask_image, cv2.COLOR_BGR2GRAY)
            # 确保是二值掩膜
            _, track_mask = cv2.threshold(track_mask, 127, 255, cv2.THRESH_BINARY)

    cap = cv2.VideoCapture(video_path)
    source_fc = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    source_fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    if source_fc == 0:
        cap.release()
        return name, False
    transformation = transformation or {}
    start_frame = max(
        0, min(source_fc, round(float(transformation.get("start_sec", 0)) * source_fps))
    )
    end_sec = transformation.get("end_sec")
    end_frame = (
        min(source_fc, round(float(end_sec) * source_fps))
        if end_sec is not None
        else source_fc
    )
    end_frame = max(start_frame, end_frame)
    fc = end_frame - start_frame
    if fc <= 0:
        cap.release()
        return name, False

    n_s = min(background_samples, fc)
    # 随机背景采样只由视频及虚拟区段决定。调整追踪参数时仍使用同一组
    # 背景帧，保证参数对照不会被随机样本差异混淆。
    seed_material = (
        f"{os.path.abspath(video_path)}:{start_frame}:{end_frame}:"
        f"{transformation.get('crop')}:{transformation.get('rotate', 0)}"
    )
    stable_seed = int(
        hashlib.sha1(seed_material.encode("utf-8")).hexdigest()[:8], 16
    )
    rng = np.random.RandomState(stable_seed)
    rfs = rng.choice(fc, n_s, replace=False)
    background_sum = None
    background_frames = []
    sampled = 0
    for idx in rfs:
        if cancel_check():
            cap.release()
            raise TrackingCanceled("分析任务已由用户取消")
        cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame + int(idx))
        ret, frm = cap.read()
        if ret:
            frm = _technical_frame(frm, transformation)
            # 掩膜遮罩：非十字区域置零
            if track_mask is not None:
                frm = cv2.bitwise_and(frm, frm, mask=track_mask)
            if background_method in {"median", "bright_percentile"}:
                background_frames.append(
                    cv2.cvtColor(frm, cv2.COLOR_BGR2GRAY)
                    if background_method == "bright_percentile"
                    else frm
                )
            else:
                frame_float = frm.astype(np.float32)
                if background_sum is None:
                    background_sum = frame_float
                else:
                    background_sum += frame_float
            sampled += 1
        progress_callback(min(0.12, 0.12 * sampled / max(n_s, 1)))
    if sampled == 0 or (
        background_method in {"median", "bright_percentile"}
        and not background_frames
    ) or (
        background_method == "mean" and background_sum is None
    ):
        cap.release()
        return name, False
    if background_method == "median":
        bg = np.median(
            np.stack(background_frames, axis=0), axis=0
        ).astype(np.uint8)
    elif background_method == "bright_percentile":
        # 黑色小鼠在明亮装置上停留时，均值背景会吸收鼠体。逐像素较亮
        # 百分位可恢复“无鼠背景”，再仅检测相对背景变暗的前景。
        bg = np.percentile(
            np.stack(background_frames, axis=0), 90, axis=0
        ).astype(np.uint8)
    else:
        bg = np.clip(background_sum / sampled, 0, 255).astype(np.uint8)
    imwrite_cn(bg_out, bg)

    identity_exclusions = []
    identity_canvas = parameters.get("identity_exclusion_canvas") or {}
    identity_scale_x = bg.shape[1] / max(
        float(identity_canvas.get("width") or bg.shape[1]), 1.0
    )
    identity_scale_y = bg.shape[0] / max(
        float(identity_canvas.get("height") or bg.shape[0]), 1.0
    )
    for exclusion in parameters.get("identity_exclusions") or []:
        if exclusion.get("shape") != "circle":
            continue
        identity_exclusions.append({
            "cx": float(exclusion["cx"]) * identity_scale_x,
            "cy": float(exclusion["cy"]) * identity_scale_y,
            "radius": float(exclusion["radius"])
            * (identity_scale_x + identity_scale_y) / 2,
        })
    conservative_identity = bool(parameters.get("conservative_identity"))

    # Random background sampling leaves some AVI decoders at a late keyframe.
    # Seeking that decoder back to the virtual clip start is not reliable and
    # can silently produce only the tail of a phase. Reopen it before the
    # sequential tracking pass so every phase starts from the requested frame.
    cap.release()
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return name, False
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

    gpu_processor = None
    if requested_backend in {"cuda", "cuda_opencv", "cuda_torch"}:
        from backend.app.pipeline.gpu_ops import (
            CudaForegroundProcessor, torch_cuda_status,
        )

        cuda_available, cuda_info = torch_cuda_status()
        if not cuda_available:
            cap.release()
            raise RuntimeError(
                "已要求 GPU 追踪，但 CUDA Python 运行时不可用: "
                f"{cuda_info}"
            )
        gpu_processor = CudaForegroundProcessor(
            bg, background_method, difference_threshold
        )

    def processed_frames():
        batch_size = 16 if gpu_processor is not None else 1
        frames_read = 0
        while True:
            frames = []
            for _ in range(batch_size):
                if frames_read >= fc:
                    break
                ret, raw_frame = cap.read()
                if not ret:
                    break
                frame = _technical_frame(raw_frame, transformation)
                if track_mask is not None:
                    frame = cv2.bitwise_and(frame, frame, mask=track_mask)
                frames.append(frame)
                frames_read += 1
            if not frames:
                break
            if gpu_processor is not None:
                gray_batch, threshold_batch = gpu_processor.foreground_batch(frames)
            else:
                gray_batch = threshold_batch = None
            for index, frame in enumerate(frames):
                yield (
                    frame,
                    gray_batch[index] if gray_batch is not None else None,
                    threshold_batch[index] if threshold_batch is not None else None,
                )

    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    initial_anchor = parameters.get("initial_anchor") or {}
    initial_anchor_canvas = parameters.get("initial_anchor_canvas") or {}
    initial_anchor_scale_x = bg.shape[1] / max(
        float(initial_anchor_canvas.get("width") or bg.shape[1]), 1.0
    )
    initial_anchor_scale_y = bg.shape[0] / max(
        float(initial_anchor_canvas.get("height") or bg.shape[0]), 1.0
    )
    has_initial_anchor = all(key in initial_anchor for key in ("x", "y"))
    lx = float(initial_anchor.get("x") or 0) * initial_anchor_scale_x
    ly = float(initial_anchor.get("y") or 0) * initial_anchor_scale_y
    has_previous = has_initial_anchor
    missed_frames = 0
    previous_nose = None
    previous_tail = None
    previous_area = None
    with open(csv_out, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow([
            'Frame', 'X', 'Y', 'Body_X', 'Body_Y',
            'Nose_X', 'Nose_Y', 'Tailbase_X', 'Tailbase_Y',
            'Detected', 'ContourArea', 'DifferenceScore',
            'IdentityState',
        ])
        for fi, (frame, gpu_gr, gpu_th) in enumerate(processed_frames()):
            if fi % max(1, fc // 200) == 0:
                if cancel_check():
                    cap.release()
                    raise TrackingCanceled("分析任务已由用户取消")
                progress_callback(0.12 + 0.88 * fi / max(fc, 1))
            if gpu_processor is not None:
                gr, th = gpu_gr, gpu_th
            else:
                if background_method == "bright_percentile":
                    gr = cv2.subtract(
                        bg,
                        cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
                    )
                else:
                    fd = cv2.absdiff(bg, frame)
                    gr = cv2.cvtColor(fd, cv2.COLOR_BGR2GRAY)
                _, th = cv2.threshold(
                    gr, difference_threshold, 255, cv2.THRESH_BINARY
                )
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            er = cv2.erode(th, k, iterations=erosion_iterations)
            kl = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            di = cv2.dilate(er, kl, iterations=2)
            contours, _ = cv2.findContours(di, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            fragments = [
                c for c in contours
                if max(3.0, continuation_min_area_px * 0.5)
                <= cv2.contourArea(c) <= max_area_px
            ]
            x, y = lx, ly
            detected = False
            contour_area = 0.0
            difference_score = 0.0
            nose = previous_nose if previous_nose is not None else (x, y)
            tail = previous_tail if previous_tail is not None else (x, y)
            if fragments:
                candidates = []
                for group in _group_nearby_contours(
                    fragments, component_merge_distance_px
                ):
                    areas = [float(cv2.contourArea(cnt)) for cnt in group]
                    area = float(sum(areas))
                    if not continuation_min_area_px <= area <= max_area_px:
                        continue
                    mask = np.zeros(gr.shape, dtype=np.uint8)
                    cv2.drawContours(mask, group, -1, 255, thickness=-1)
                    br = cv2.mean(gr, mask=mask)[0]
                    moments = [cv2.moments(cnt) for cnt in group]
                    moment_areas = [float(item["m00"]) for item in moments]
                    total_moment_area = sum(moment_areas)
                    if total_moment_area == 0:
                        continue
                    cx = float(
                        sum(item["m10"] for item in moments) / total_moment_area
                    )
                    cy = float(
                        sum(item["m01"] for item in moments) / total_moment_area
                    )
                    candidates.append({
                        "points": np.vstack(
                            [cnt.reshape(-1, 2) for cnt in group]
                        ).astype(np.float32),
                        "x": cx,
                        "y": cy,
                        "area": area,
                        "score": float(area * br),
                        "acquisition_ready": area >= min_area_px,
                    })
                candidates = [
                    candidate for candidate in candidates
                    if _identity_candidate_allowed(
                        candidate,
                        identity_exclusions,
                        conservative=conservative_identity,
                        has_previous=has_previous,
                        missed_frames=missed_frames,
                        max_gap_frames=max_gap_frames,
                        previous_area=previous_area,
                    )
                ]
                best = None
                if candidates and has_previous:
                    # Reacquisition must remain physically plausible.  The
                    # former /3 expansion allowed a missed mouse to jump to
                    # a bright fixed arm edge several hundred pixels away.
                    # Keep a modest allowance for short gaps and let QC
                    # report longer gaps instead of fabricating continuity.
                    link_limit = max_link_distance_px * (
                        1.0 + min(missed_frames, max_gap_frames) / 10.0
                    )
                    eligible = (
                        [
                            candidate for candidate in candidates
                            if candidate["acquisition_ready"]
                        ]
                        if missed_frames >= max_gap_frames
                        else candidates
                    )
                    linked = []
                    for candidate in eligible:
                        distance = float(np.hypot(
                            candidate["x"] - lx, candidate["y"] - ly
                        ))
                        if distance <= link_limit:
                            # 单帧前景强度只在空间连续的候选之间比较。距离惩罚
                            # 防止箱壁反光压过紧邻上一帧位置的真实鼠体。
                            candidate["link_score"] = candidate["score"] / (
                                1.0 + distance / max_link_distance_px
                            ) ** 2
                            if any(
                                float(np.hypot(
                                    candidate["x"] - exclusion["cx"],
                                    candidate["y"] - exclusion["cy"],
                                )) <= exclusion["radius"]
                                for exclusion in identity_exclusions
                            ):
                                # Prefer an equally plausible focal-mouse blob
                                # outside the cage, but retain a continuous
                                # cage-top track when it is the only candidate.
                                candidate["link_score"] *= 0.2
                            linked.append(candidate)
                    if linked:
                        best = max(linked, key=lambda item: item["link_score"])
                    elif missed_frames >= max_gap_frames:
                        # 长时间未检出后允许重捕获；大位移仍会由统一跳点质控
                        # 明确记录，不会在分析器中被静默修正。
                        acquisition_candidates = [
                            candidate for candidate in candidates
                            if candidate["acquisition_ready"]
                            and float(np.hypot(
                                candidate["x"] - lx, candidate["y"] - ly
                            )) <= link_limit
                        ]
                        if acquisition_candidates:
                            best = max(
                                acquisition_candidates,
                                key=lambda item: item["score"],
                            )
                elif candidates:
                    acquisition_candidates = [
                        candidate for candidate in candidates
                        if candidate["acquisition_ready"]
                    ]
                    if acquisition_candidates:
                        best = max(
                            acquisition_candidates,
                            key=lambda item: item["score"],
                        )
                if best is not None and has_previous:
                    reacquisition_distance = float(np.hypot(
                        best["x"] - lx, best["y"] - ly
                    ))
                    if reacquisition_distance > max_link_distance_px * 1.5:
                        # Do not emit a synthetic cross-arm jump.  Keep the
                        # previous position with Detected=0 so downstream
                        # QC can represent the uncertainty explicitly.
                        best = None
                if best is not None:
                    x = int(round(best["x"]))
                    y = int(round(best["y"]))
                    points = best["points"]
                    if len(points) >= 2:
                        centered = points - np.array([[x, y]], dtype=np.float32)
                        covariance = np.cov(centered.T)
                        eigenvalues, eigenvectors = np.linalg.eigh(covariance)
                        axis = eigenvectors[:, int(np.argmax(eigenvalues))]
                        projections = centered @ axis
                        endpoint_a = points[int(np.argmin(projections))]
                        endpoint_b = points[int(np.argmax(projections))]
                        if has_previous:
                            motion = np.array([x - lx, y - ly], dtype=float)
                            if np.linalg.norm(motion) >= 2.0:
                                if np.dot(endpoint_b - [x, y], motion) >= np.dot(
                                    endpoint_a - [x, y], motion
                                ):
                                    nose_point, tail_point = endpoint_b, endpoint_a
                                else:
                                    nose_point, tail_point = endpoint_a, endpoint_b
                            elif previous_nose is not None:
                                distance_a = np.linalg.norm(
                                    endpoint_a - np.asarray(previous_nose)
                                )
                                distance_b = np.linalg.norm(
                                    endpoint_b - np.asarray(previous_nose)
                                )
                                if distance_a <= distance_b:
                                    nose_point, tail_point = endpoint_a, endpoint_b
                                else:
                                    nose_point, tail_point = endpoint_b, endpoint_a
                            else:
                                nose_point, tail_point = endpoint_a, endpoint_b
                        else:
                            nose_point, tail_point = endpoint_a, endpoint_b
                        nose = (
                            int(round(float(nose_point[0]))),
                            int(round(float(nose_point[1]))),
                        )
                        tail = (
                            int(round(float(tail_point[0]))),
                            int(round(float(tail_point[1]))),
                        )
                    detected = True
                    contour_area = best["area"]
                    difference_score = best["score"]
            if detected and has_previous:
                final_step = float(np.hypot(x - lx, y - ly))
                if final_step > max_link_distance_px * 1.5:
                    detected = False
                    x, y = lx, ly
                    nose = previous_nose if previous_nose is not None else (x, y)
                    tail = previous_tail if previous_tail is not None else (x, y)
                    contour_area = 0.0
                    difference_score = 0.0
            if detected:
                missed_frames = 0
                has_previous = True
                previous_nose = nose
                previous_tail = tail
                previous_area = contour_area
            else:
                missed_frames += 1
            identity_state = "missing"
            if detected:
                identity_state = "cage_core" if any(
                    float(np.hypot(
                        x - exclusion["cx"], y - exclusion["cy"],
                    )) <= exclusion["radius"]
                    for exclusion in identity_exclusions
                ) else "normal"
            w.writerow([
                fi, x, y, x, y,
                nose[0], nose[1], tail[0], tail[1], int(detected),
                round(contour_area, 3), round(difference_score, 3),
                identity_state,
            ])
            lx, ly = x, y
    cap.release()
    progress_callback(1.0)
    # Final continuity guard: GPU/CPU foreground extraction can occasionally
    # nominate the same bright apparatus edge for a run of frames.  Mark
    # implausible transitions as undetected rather than exporting a
    # cross-arm line.  Downstream QC then reports a transparent gap.
    try:
        with open(csv_out, "r", newline="") as source:
            rows = list(csv.DictReader(source))
        previous = None
        changed = False
        threshold = min(max_link_distance_px * 1.5, 100.0)
        for row in rows:
            detected_value = str(row.get("Detected", "0")).strip() == "1"
            x_value = float(row.get("X") or 0)
            y_value = float(row.get("Y") or 0)
            if detected_value and previous is not None:
                distance = float(np.hypot(x_value - previous[0], y_value - previous[1]))
                if distance > threshold:
                    row["Detected"] = "0"
                    row["ContourArea"] = "0"
                    row["DifferenceScore"] = "0"
                    detected_value = False
                    changed = True
            if detected_value:
                previous = (x_value, y_value)
        if changed:
            with open(csv_out, "w", newline="") as target:
                writer = csv.DictWriter(target, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
    except (OSError, ValueError, KeyError):
        pass
    return name, True
