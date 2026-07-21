# -*- coding: utf-8 -*-
"""文件工具 — 视频读写、中文路径、文件名解析、视频裁剪、元数据合并"""
import os
import re
import glob
import cv2
import numpy as np
import pandas as pd


def imread_cn(path):
    """中文路径安全读取图像"""
    with open(path, 'rb') as f:
        return cv2.imdecode(np.frombuffer(f.read(), np.uint8), cv2.IMREAD_COLOR)


def imwrite_cn(path, img):
    """中文路径安全写入图像"""
    ok, buf = cv2.imencode('.png', img)
    if ok:
        buf.tofile(path)
    return ok


def parse_filename(filename):
    """解析 OF/NOR 原始视频文件名

    OF格式: {Group}_{Range}_YYYY-MM-DD_HH_MM_SS_0.avi
    NOR格式: {Group}_{Range}_{old/new}_YYYY-MM-DD_HH_MM_SS_0.avi
    双组格式: {G1}_{R1}_{G2}_{R2}_{old/new}_...

    返回: (mouse_ids, is_2x2, object_type)
    """
    name = filename.replace('.avi', '').replace('.mp4', '')
    parts = name.split('_')

    # 查找 object_type
    obj_type = None
    obj_idx = -1
    for i, p in enumerate(parts):
        if p in ('old', 'new', 'OF', 'phase1', 'phase2', 'phase3'):
            obj_type = p
            obj_idx = i
            break

    if obj_type is None:
        obj_type = 'unknown'
        obj_idx = len(parts)

    id_parts = parts[:obj_idx]
    ids = []

    if len(id_parts) == 2:
        g, nr = id_parts
        if '-' in nr:
            s, e = nr.split('-')
            ids = [f"{g}_{i}" for i in range(int(s), int(e) + 1)]
        else:
            ids = [f"{g}_{nr}"]
    elif len(id_parts) == 4:
        g1, r1, g2, r2 = id_parts
        try:
            s1, e1 = r1.split('-')
            s2, e2 = r2.split('-')
            ids = [f"{g1}_{i}" for i in range(int(s1), int(e1) + 1)]
            ids += [f"{g2}_{i}" for i in range(int(s2), int(e2) + 1)]
        except (ValueError, IndexError):
            ids = ['_'.join(id_parts)]  # 格式异常，整体作为 mouse_id
    else:
        ids = ['_'.join(id_parts)]

    is_2x2 = len(ids) >= 4 or (len(id_parts) >= 2 and '-' in id_parts[1])
    return ids, is_2x2, obj_type


def find_file_recursive(base_dir, filename):
    """在 base_dir 及其子目录中递归查找文件，返回完整路径或 None"""
    for root, dirs, files in os.walk(base_dir):
        if filename in files:
            return os.path.join(root, filename)
    return None


def trim_video(src_path, dst_path, trim_start_sec=0, trim_end_sec=0):
    """裁剪视频开头和结尾，保存到 dst_path

    返回 (success, duration_sec, fps)
    trim_start_sec / trim_end_sec = 0 表示不裁剪
    """
    if trim_start_sec <= 0 and trim_end_sec <= 0:
        # 无需裁剪，直接复制
        import shutil
        if src_path != dst_path:
            shutil.copy2(src_path, dst_path)
        cap = cv2.VideoCapture(src_path)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        fc = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        return True, fc / fps if fps > 0 else 0, fps

    cap = cv2.VideoCapture(src_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    start_frame = int(trim_start_sec * fps)
    end_frame = total_frames - int(trim_end_sec * fps) if trim_end_sec > 0 else total_frames
    if start_frame < 0:
        start_frame = 0
    if end_frame > total_frames:
        end_frame = total_frames
    if start_frame >= end_frame:
        cap.release()
        return False, 0, fps

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    writer = cv2.VideoWriter(dst_path, fourcc, fps, (w, h))
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
    for _ in range(start_frame, end_frame):
        ret, frame = cap.read()
        if not ret:
            break
        writer.write(frame)

    writer.release()
    cap.release()
    duration = (end_frame - start_frame) / fps if fps > 0 else 0
    return True, duration, fps


def crop_region_video(video_path, output_dir, x1, y1, x2, y2,
                       shape_type="矩形", shape_data=None, out_name=None):
    """按指定形状裁剪视频，形状区域外置黑

    参数:
        x1,y1,x2,y2: bounding box 坐标
        shape_type: "矩形" | "圆形" | "多边形"
        shape_data: 圆形→(cx,cy,r) 绝对坐标 | 多边形→[(x,y),...] 绝对坐标
        out_name: 输出文件名（不含扩展名），默认用 video_path 的文件名
    返回 (output_path, mouse_id) 或 (None, name) 如果失败
    """
    if out_name is None:
        fn = os.path.basename(video_path)
        out_name = fn.rsplit('.', 1)[0]
    out = os.path.join(output_dir, f"{out_name}_crop.mp4")

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap.release()
        return None, out_name
    fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    if fw <= 0 or fh <= 0:
        cap.release()
        return None, out_name

    x1c = max(0, int(x1)); y1c = max(0, int(y1))
    x2c = min(fw, int(x2)); y2c = min(fh, int(y2))
    cw, ch = x2c - x1c, y2c - y1c
    if cw <= 4 or ch <= 4:
        cap.release()
        return None, out_name

    # ---- 构建形状掩膜（相对于裁剪区域坐标） ----
    mask = np.full((ch, cw), 255, dtype=np.uint8)

    if shape_type == "圆形" and shape_data:
        cx_abs, cy_abs, r = shape_data
        cx = int(cx_abs - x1c); cy = int(cy_abs - y1c)
        mask.fill(0)
        cv2.circle(mask, (cx, cy), int(r), 255, -1, cv2.LINE_AA)
    elif shape_type == "多边形" and shape_data:
        pts_rel = [(int(px - x1c), int(py - y1c)) for px, py in shape_data]
        mask.fill(0)
        if len(pts_rel) >= 2 and pts_rel[0] == pts_rel[-1]:
            pts_rel = pts_rel[:-1]
        if len(pts_rel) >= 3:
            cv2.fillPoly(mask, [np.array(pts_rel, dtype=np.int32)], 255, cv2.LINE_AA)

    try:
        writer = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*'mp4v'), fps, (cw, ch))
    except Exception:
        cap.release()
        return None, out_name

    if not writer.isOpened():
        cap.release()
        return None, out_name

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        crop = frame[y1c:y2c, x1c:x2c]
        if shape_type != "矩形":
            crop = cv2.bitwise_and(crop, crop, mask=mask)
        writer.write(crop)
    writer.release()
    cap.release()

    # ---- 非矩形形状：保存掩膜文件供追踪模块使用 ----
    if shape_type != "矩形":
        mask_path = os.path.join(output_dir, f"{out_name}_mask.png")
        imwrite_cn(mask_path, mask)

    return out, out_name


def merge_metadata(df, metadata_csv_path):
    """将小鼠元数据合并到分析结果 DataFrame

    参数:
        df:                 分析结果 DataFrame（须含 'mouse_id' 列）
        metadata_csv_path:  mice_metadata.csv 的完整路径

    返回:
        合并后的 DataFrame（metadata 列追加在 mouse_id 之后、指标列之前）
        如果 metadata 文件不存在或无法读取，返回原 df（不做合并）

    匹配逻辑:
        - 读取 metadata CSV 的第一列作为键列（通常为 'Video'）
        - 按 df['mouse_id'] == metadata[键列] 进行 LEFT JOIN
        - metadata 的键列本身不重复输出（已由 mouse_id 代替）
    """
    if not metadata_csv_path or not os.path.exists(metadata_csv_path):
        return df

    try:
        meta = pd.read_csv(metadata_csv_path, dtype=str, keep_default_na=False)
    except Exception:
        return df

    if meta.empty:
        return df

    # 取第一列作为键列
    key_col = meta.columns[0]
    meta_cols = [c for c in meta.columns if c != key_col]  # 去掉键列

    if not meta_cols:
        return df  # 只有键列没有数据列，无需合并

    # LEFT JOIN
    merged = df.merge(
        meta, how='left',
        left_on='mouse_id', right_on=key_col
    )

    # 去掉冗余的键列（数据已在 mouse_id 中）
    if key_col != 'mouse_id':
        merged = merged.drop(columns=[key_col])

    # 调整列顺序：mouse_id → metadata columns → 指标列
    indicator_cols = [c for c in merged.columns
                      if c not in meta_cols and c != 'mouse_id']
    merged = merged[['mouse_id'] + meta_cols + indicator_cols]

    return merged
