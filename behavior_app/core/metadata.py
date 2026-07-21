# -*- coding: utf-8 -*-
"""元数据工具 — 文件名模式检测、自动识别、提取"""
import os
import re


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
