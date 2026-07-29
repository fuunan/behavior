# 三个视频全量诊断 — 对比 mean_absdiff vs pixel_change_ratio
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import cv2, numpy as np

video_dir = r"e:\数据\animal behave\BehaviorApp\test_data\三箱"
videos = sorted([f for f in os.listdir(video_dir) if f.endswith(('.avi', '.mp4'))])

for vn in videos:
    vp = os.path.join(video_dir, vn)
    cap = cv2.VideoCapture(vp)
    fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    sw, sh = fw // 2, fh // 2

    print(f"\n=== {vn} ===")
    print(f"分辨率: {fw}x{fh}, 象限: {sw}x{sh}")

    for qx, qy, qnum in [(0, 0, 1), (sw, 0, 2), (0, sh, 3), (sw, sh, 4)]:
        cap = cv2.VideoCapture(vp)
        mean_diffs = []
        change_ratios = []
        prev_gray = None
        sampled = 0
        fi = 0
        while sampled < 20:
            ret, frame = cap.read()
            if not ret:
                break
            if fi % 15 == 0:
                region = frame[qy:qy + sh, qx:qx + sw]
                gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
                if prev_gray is not None:
                    absd = cv2.absdiff(gray, prev_gray)
                    mean_diffs.append(float(np.mean(absd)))
                    change_ratios.append(np.sum(absd > 5) / gray.size * 100)
                prev_gray = gray
                sampled += 1
            fi += 1
        cap.release()

        md = np.median(mean_diffs) if mean_diffs else 0
        cr = np.median(change_ratios) if change_ratios else 0
        # 用变化比例判断（>0.15% = 有鼠，<0.15% = 空腔）
        truth = "有鼠" if cr > 0.15 else "空腔"
        print(f"  象限{qnum}: mean_diff={md:.3f}  change_ratio={cr:.4f}%  [{truth}]")
