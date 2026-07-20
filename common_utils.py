# -*- coding: utf-8 -*-
"""共用工具函数 — 视频读写、文件名解析"""

import os, re
import cv2
import numpy as np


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


# ==================== 视频裁剪 ====================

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


def track_one_mouse(video_path, bg_dir, csv_dir, mask_path=None):
    """追踪单只小鼠 — 背景差分算法

    mask_path: 可选二值掩膜路径（白色=有效区域），追踪限制在掩膜区域内
    """
    name = os.path.basename(video_path).rsplit('.', 1)[0]
    csv_out = os.path.join(csv_dir, f"{name}.csv")
    bg_out = os.path.join(bg_dir, f"{name}.png")
    if os.path.exists(csv_out):
        return name, True

    # 加载掩膜
    track_mask = None
    if mask_path and os.path.exists(mask_path):
        track_mask = cv2.imread(mask_path, cv2.IMREAD_GRAYSCALE)
        if track_mask is not None:
            # 确保是二值掩膜
            _, track_mask = cv2.threshold(track_mask, 127, 255, cv2.THRESH_BINARY)

    cap = cv2.VideoCapture(video_path)
    fc = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if fc == 0:
        cap.release()
        return name, False

    n_s = min(100, fc)
    # 用视频名称哈希作为随机种子，保证同一视频每次追踪结果可复现
    rng = np.random.RandomState(abs(hash(name)) % (2**31))
    rfs = rng.choice(fc, n_s, replace=False)
    bfs = []
    for idx in rfs:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ret, frm = cap.read()
        if ret:
            # 掩膜遮罩：非十字区域置零
            if track_mask is not None:
                frm = cv2.bitwise_and(frm, frm, mask=track_mask)
            bfs.append(frm.astype(np.float32))
    bg = np.mean(bfs, axis=0).astype(np.uint8)
    imwrite_cn(bg_out, bg)

    lx = ly = 0
    import csv
    with open(csv_out, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Frame', 'X', 'Y'])
        for fi in range(fc):
            cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
            ret, frame = cap.read()
            if not ret:
                break
            # 掩膜遮罩：非十字区域置零，消除噪点干扰
            if track_mask is not None:
                frame = cv2.bitwise_and(frame, frame, mask=track_mask)
            fd = cv2.subtract(bg, frame)
            gr = cv2.cvtColor(fd, cv2.COLOR_BGR2GRAY)
            _, th = cv2.threshold(gr, 50, 255, cv2.THRESH_BINARY)
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            er = cv2.erode(th, k, iterations=2)
            kl = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            di = cv2.dilate(er, kl, iterations=2)
            contours, _ = cv2.findContours(di, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            flt = [c for c in contours if cv2.contourArea(c) <= 2000]
            x, y = lx, ly
            if flt:
                best, bs = None, -1
                for cnt in flt:
                    area = cv2.contourArea(cnt)
                    mask = np.zeros(gr.shape, dtype=np.uint8)
                    cv2.drawContours(mask, [cnt], -1, 255, thickness=-1)
                    br = cv2.mean(gr, mask=mask)[0]
                    sc = area * br
                    if sc > bs:
                        bs, best = sc, cnt
                if best is not None:
                    M = cv2.moments(best)
                    if M['m00'] != 0:
                        x = int(M['m10'] / M['m00'])
                        y = int(M['m01'] / M['m00'])
            elif contours:
                mc = max(contours, key=cv2.contourArea)
                M = cv2.moments(mc)
                if M['m00'] != 0:
                    x = int(M['m10'] / M['m00'])
                    y = int(M['m01'] / M['m00'])
            w.writerow([fi, x, y])
            lx, ly = x, y
    cap.release()
    return name, True


# ==================== 元数据合并 ====================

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
        import pandas as pd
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


# ==================== EPM 文件名解析 ====================

def parse_epm_filename(filename):
    """解析 EPM 视频文件名，提取 编号、基因型、性别

    支持的格式: {number}{genotype}-{sex}_YYYY-MM-DD_HH_MM_SS_0.avi
    示例: 1HET-M_2026-06-29_13_41_32_0.avi → mouse_id=1HET-M, number=1, genotype=HET, sex=M
    """
    name = os.path.basename(filename)
    # 去掉扩展名和后缀（日期时间部分）
    name_no_ext = name.rsplit('.', 1)[0]  # remove .avi/.mp4

    # 匹配: 数字 + 字母 + '-' + M/F
    m = re.match(r'^(\d+)([A-Za-z]+)-(M|F)$', name_no_ext.split('_')[0])
    if m:
        return {
            'mouse_id': name_no_ext.split('_')[0],
            'number': m.group(1),
            'genotype': m.group(2).upper(),
            'sex': m.group(3),
        }
    # 兜底：整个前置部分作为 mouse_id
    return {
        'mouse_id': name_no_ext,
        'number': '',
        'genotype': '',
        'sex': '',
    }


# ==================== 递归文件查找 ====================

def find_file_recursive(base_dir, filename):
    """在 base_dir 及其子目录中递归查找文件，返回完整路径或 None"""
    for root, dirs, files in os.walk(base_dir):
        if filename in files:
            return os.path.join(root, filename)
    return None


# ==================== 动态模式检测 ====================

def classify_segment(values):
    """分类一个位置（所有文件同位置的取值集合）

    返回: (label, sample)
    """
    vals = [v for v in values if v]
    if not vals:
        return ("空", "")

    # 1. 全部是数字 → 编号
    if all(re.match(r'^\d+$', v) for v in vals):
        return ("编号", vals[0])

    # 2. 全部是基因型关键词
    upper = [v.upper() for v in vals]
    if all(v in ('WT', 'HET', 'KO', 'HOM') for v in upper):
        return ("基因型", vals[0])

    # 3. 全部是性别
    if all(v.upper() in ('F', 'M') for v in vals):
        return ("性别", vals[0])

    # 4. 全部是阶段格式 (phaseN / pN)
    if all(re.match(r'^(?:phase|p)\d+$', v, re.IGNORECASE) for v in vals):
        return ("阶段", vals[0])

    # 5. 全部相同 → 固定文本
    if len(set(vals)) == 1:
        return ("固定文本", vals[0])

    # 6. 其他（变化但无法识别）
    return ("其他", vals[0])


def detect_filename_pattern(filenames):
    """分析文件名列表，检测命名模式

    返回: dict with pattern/segments/delimiter/positions/sample_count, 或 None
    """
    from collections import Counter

    # 1. 清洗文件名：去扩展名 + 去末尾象限号（_1 ~ _4）
    stems = []
    for f in filenames:
        s = os.path.basename(f).rsplit('.', 1)[0]
        s = re.sub(r'[_\-\s][1-4]$', '', s)
        stems.append(s)

    if not stems:
        return None

    # 2. 检测分隔符（统计 _ / - / 空格 在文件名中的出现次数）
    delimiters = ['_', '-', ' ']
    counts = {d: sum(s.count(d) for s in stems) for d in delimiters}
    best_delim = max(counts, key=counts.get)
    if counts[best_delim] == 0:
        best_delim = '_'

    # 3. 按分隔符拆分
    parts_list = [s.split(best_delim) for s in stems]
    max_parts = max(len(p) for p in parts_list)

    # 补齐短文件名（右侧补空字符串）
    for p in parts_list:
        while len(p) < max_parts:
            p.append('')

    # 4. 逐位置分类
    segments = []
    pattern_parts = []

    for pos in range(max_parts):
        values = [p[pos] for p in parts_list]
        label, sample = classify_segment(values)

        segments.append({
            "position": pos,
            "label": label,
            "sample": sample,
        })

        if label == "空":
            continue
        elif label == "固定文本":
            pattern_parts.append(sample)
        else:
            pattern_parts.append(f"{{{label}}}")

    return {
        "pattern": best_delim.join(pattern_parts),
        "segments": segments,
        "delimiter": best_delim,
        "positions": max_parts,
        "sample_count": len(stems),
    }


def extract_by_pattern(filenames, segments, delimiter='_'):
    """按确认后的模式提取结构化数据

    返回: [{ "编号": "001", "基因型": "WT", ... }, ...]
    """
    results = []
    for f in filenames:
        s = os.path.basename(f).rsplit('.', 1)[0]
        s = re.sub(r'[_\-\s][1-4]$', '', s)
        parts = s.split(delimiter)

        row = {}
        for seg in segments:
            pos = seg["position"]
            label = seg["label"]
            if label in ("空", "固定文本"):
                continue
            val = parts[pos] if pos < len(parts) else ""
            row[label] = val
        results.append(row)

    return results


# ==================== 文件名自动识别 metadata ====================

def auto_detect_meta(filename):
    """从文件名自动识别元数据，容错度高，未识别返回空字符串

    识别规则:
      - 编号: 开头的 1-4 位数字（前后为边界或分隔符）
      - 基因型: WT/HET/KO/HOM（不区分大小写），单字母 W/H/K
      - 性别: 独立的 F 或 M
      - 阶段: phase + 数字 或 p + 数字

    返回: {"编号": str, "基因型": str, "性别": str, "阶段": str}
    """
    result = {"编号": "", "基因型": "", "性别": "", "阶段": ""}

    # 编号：匹配独立的 1-4 位数字（前后为边界或分隔符）
    m = re.search(r'(?:^|[_\s\-])(\d{1,4})(?:[_\s\-]|$|\.)', filename)
    if m:
        result["编号"] = m.group(1)

    # 基因型：WT/HET/KO/HOM（不区分大小写）
    m = re.search(r'\b(WT|HET|KO|HOM)\b', filename, re.IGNORECASE)
    if m:
        result["基因型"] = m.group(1).upper()
    else:
        # 单字母简写：独立的 W/H/K
        m = re.search(r'(?:^|[_\s\-])([WHKwhk])(?:[_\s\-]|$)', filename)
        if m:
            mapping = {'W': 'WT', 'H': 'HET', 'K': 'KO'}
            result["基因型"] = mapping.get(m.group(1).upper(), "")

    # 性别：独立的 F 或 M
    m = re.search(r'\b([FMfm])\b', filename)
    if m:
        result["性别"] = m.group(1).upper()

    # 阶段：phase 或 p 后跟数字
    m = re.search(r'(?:phase|p)[_\s\-]*(\d+)', filename, re.IGNORECASE)
    if m:
        result["阶段"] = f"phase{m.group(1)}"

    return result
