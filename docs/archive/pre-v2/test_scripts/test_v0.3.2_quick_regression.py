# 快速回归：只做 _quadrant_has_motion，不分割
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import cv2
from common_utils import _quadrant_has_motion

video_dir = r"e:\数据\animal behave\BehaviorApp\test_data\三箱"
videos = sorted([f for f in os.listdir(video_dir) if f.endswith(('.avi', '.mp4'))])

for vn in videos:
    vp = os.path.join(video_dir, vn)
    cap = cv2.VideoCapture(vp)
    fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    sw, sh = fw // 2, fh // 2

    results = []
    for qx, qy, qnum in [(0, 0, 1), (sw, 0, 2), (0, sh, 3), (sw, sh, 4)]:
        has = _quadrant_has_motion(vp, qx, qy, sw, sh)
        results.append(f"Q{qnum}:{'KEEP' if has else 'SKIP'}")
    print(f"{vn}: {', '.join(results)}")
