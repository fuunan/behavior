# -*- coding: utf-8 -*-
"""视频分割 — 四分象限分割 + 运动检测"""
import os
import cv2
import numpy as np


def split_one_video(video_path, output_dir):
    """四分分割视频 → 输出 {原文件名}_{象限}.mp4

    自动检测空象限跳过，保证多视频批量分割不重名。
    v0.3.2 移除 meta_map 参数，固定 auto-name 命名。

    参数:
        video_path:  原始视频路径
        output_dir:  输出目录

    返回: (mouse_ids, output_paths, skip_info)
    """
    fn = os.path.basename(video_path)
    name = fn.rsplit('.', 1)[0]  # 无扩展名的 basename

    cap = cv2.VideoCapture(video_path)
    fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    sw, sh = fw // 2, fh // 2

    quadrants = [
        (0, 0, 1),     # 左上
        (sw, 0, 2),    # 右上
        (0, sh, 3),    # 左下
        (sw, sh, 4),   # 右下
    ]

    # 运动检测：跳过空象限
    active = []
    skip_list = []
    for qx, qy, qnum in quadrants:
        if _quadrant_has_motion(video_path, qx, qy, sw, sh):
            active.append((qx, qy, qnum))
        else:
            skip_list.append(str(qnum))

    if not active:
        return [], [], f"4格全空，已跳过"

    # 写入活跃象限
    cap2 = cv2.VideoCapture(video_path)
    writers = []
    outputs = []
    ids = []
    for qx, qy, qnum in active:
        out = os.path.join(output_dir, f"{name}_{qnum}.mp4")
        outputs.append(out)
        ids.append(f"{name}_{qnum}")
        w = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*'mp4v'), fps, (sw, sh))
        writers.append(w)

    while True:
        ret, frame = cap2.read()
        if not ret:
            break
        for (qx, qy, _), w in zip(active, writers):
            w.write(frame[qy:qy + sh, qx:qx + sw])

    for w in writers:
        w.release()
    cap2.release()

    skip_info = f"跳过象限{','.join(skip_list)}" if skip_list else None
    return ids, outputs, skip_info


# ==================== 空腔室运动检测 ====================

def _quadrant_has_motion(video_path, x, y, sw, sh, sample_frames=20, sample_step=15):
    """检测视频指定象限是否有运动（老鼠活动）

    参数:
        video_path:  视频文件路径
        x, y:        象限左上角坐标
        sw, sh:      象限宽高
        sample_frames: 采样帧数（默认 20 帧）
        sample_step:  每 N 帧取一帧（默认 15）

    返回:
        True  = 有运动（有鼠），保留该格子
        False = 无运动（空腔），跳过该格子
    """
    cap = cv2.VideoCapture(video_path)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total_frames <= sample_frames * sample_step:
        cap.release()
        return True  # 视频太短，保守保留

    change_ratios = []
    prev_gray = None
    sampled = 0
    frame_idx = 0
    while sampled < sample_frames:
        ret, frame = cap.read()
        if not ret:
            break
        if frame_idx % sample_step == 0:
            region = frame[y:y + sh, x:x + sw]
            gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                # 变化像素比例：absdiff > 5 的像素占比，对鼠活动敏感、对相机噪声不敏感
                changed = np.sum(cv2.absdiff(gray, prev_gray) > 5)
                change_ratios.append(changed / gray.size * 100)
            prev_gray = gray
            sampled += 1
        frame_idx += 1

    cap.release()

    if len(change_ratios) < 3:
        return True  # 采样不足，保守保留

    # 75分位数：容忍小鼠间歇静止（静止帧比率低，但不影响75分位）
    active_ratio = np.percentile(change_ratios, 75)
    return active_ratio > 0.15  # 空腔75分位 ~0.10%，有鼠75分位 ~0.28%+
