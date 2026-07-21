# -*- coding: utf-8 -*-
"""小鼠追踪 — 背景差分算法"""
import os
import csv
import cv2
import numpy as np
from behavior_app.core.file_utils import find_file_recursive, imread_cn, imwrite_cn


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
