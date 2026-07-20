# test_v0.3.2_diagnose_motion.py - 诊断 _quadrant_has_motion 问题
import sys, os
# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import cv2, numpy as np
import common_utils

video_dir = r"e:\数据\animal behave\BehaviorApp\test_data\三箱"
videos = [f for f in os.listdir(video_dir) if f.endswith(('.avi', '.mp4'))]
video_path = os.path.join(video_dir, videos[0])

print(f"=== 诊断视频: {videos[0]} ===")

# 1. 基本信息
cap = cv2.VideoCapture(video_path)
fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
fps = cap.get(cv2.CAP_PROP_FPS)
print(f"分辨率: {fw}x{fh}, 总帧数: {total_frames}, FPS: {fps:.2f}")
sw, sh = fw // 2, fh // 2
print(f"象限尺寸: {sw}x{sh}")
cap.release()

# 2. 对每个象限，用顺序读取计算 median_diff
print("\n=== 各象限帧差 (每15帧采样, 全帧) ===")
for qx, qy, qnum in [(0, 0, 1), (sw, 0, 2), (0, sh, 3), (sw, sh, 4)]:
    cap = cv2.VideoCapture(video_path)
    diffs = []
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
                diffs.append(float(np.mean(cv2.absdiff(gray, prev_gray))))
            prev_gray = gray
            sampled += 1
        fi += 1
    cap.release()
    md = np.median(diffs) if diffs else 0
    mn = np.min(diffs) if diffs else 0
    mx = np.max(diffs) if diffs else 0
    status = "有运动" if md > 3.0 else ("疑似" if md > 0.5 else "静态")
    print(f"  象限{qnum}: median={md:.3f}  min={mn:.3f}  max={mx:.3f}  [{status}]")

# 3. 在象限内逐帧对比（更灵敏的检测）
print("\n=== 各象限像素变化比例 (% of pixels with absdiff > 5) ===")
for qx, qy, qnum in [(0, 0, 1), (sw, 0, 2), (0, sh, 3), (sw, sh, 4)]:
    cap = cv2.VideoCapture(video_path)
    prev_gray = None
    ratios = []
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
                changed = np.sum(cv2.absdiff(gray, prev_gray) > 5)
                total_pixels = gray.size
                ratios.append(changed / total_pixels * 100)
            prev_gray = gray
            sampled += 1
        fi += 1
    cap.release()
    mr = np.median(ratios) if ratios else 0
    status = "有鼠" if mr > 0.05 else "空腔"
    print(f"  象限{qnum}: 变化像素中位数={mr:.4f}%  [{status}]")

# 4. 运行当前的 _quadrant_has_motion（之前的顺序读取版本）
print("\n=== 运行当前 _quadrant_has_motion ===")
for qx, qy, qnum in [(0, 0, 1), (sw, 0, 2), (0, sh, 3), (sw, sh, 4)]:
    has = common_utils._quadrant_has_motion(video_path, qx, qy, sw, sh)
    print(f"  象限{qnum}: {'有运动' if has else '无运动'}")
