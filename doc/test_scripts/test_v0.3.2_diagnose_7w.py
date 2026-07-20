# 诊断 7W-12W-13W-in-F-3 视频 — 为什么只切出2个
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import cv2, numpy as np
from common_utils import _quadrant_has_motion, split_one_video

video_path = r"e:\数据\animal behave\BehaviorApp\test_data\三箱\7W-12W-13W-in-F-3_2026-06-28_17_55_54_0.avi"

cap = cv2.VideoCapture(video_path)
fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
fps = cap.get(cv2.CAP_PROP_FPS)
cap.release()
sw, sh = fw // 2, fh // 2
print(f"分辨率: {fw}x{fh}, 总帧数: {total_frames}, FPS: {fps:.2f}")
print(f"象限尺寸: {sw}x{sh}")

print("\n=== 各象限详细诊断 ===")
for qx, qy, qnum in [(0, 0, 1), (sw, 0, 2), (0, sh, 3), (sw, sh, 4)]:
    cap = cv2.VideoCapture(video_path)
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
    # 也看看原始数据
    cr_list = [f"{v:.4f}" for v in change_ratios[:8]]
    has = _quadrant_has_motion(video_path, qx, qy, sw, sh)
    verdict = "KEEP" if has else "SKIP"
    print(f"  象限{qnum}: mean_diff={md:.3f}  change_ratio={cr:.4f}%  ratios={cr_list}  [{verdict}]")

print("\n=== split_one_video 结果 ===")
import tempfile, shutil
tmpdir = tempfile.mkdtemp()
ids, outputs, skip_info = split_one_video(video_path, tmpdir)
print(f"  输出 {len(outputs)} 个子视频, skip={skip_info}")
for o in outputs:
    print(f"    {os.path.basename(o)}")
shutil.rmtree(tmpdir, ignore_errors=True)
