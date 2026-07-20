# 验证 _quadrant_has_motion 修复 + split 全流程
import sys, os, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import cv2
from common_utils import _quadrant_has_motion, split_one_video

video_dir = r"e:\数据\animal behave\BehaviorApp\test_data\三箱"
videos = sorted([f for f in os.listdir(video_dir) if f.endswith(('.avi', '.mp4'))])

print("=== _quadrant_has_motion 验证 ===")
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
    print(f"  {vn}: {', '.join(results)}")

print("\n=== split_one_video 全流程验证 ===")
tmpdir = tempfile.mkdtemp()
try:
    for vn in videos:
        vp = os.path.join(video_dir, vn)
        ids, outputs, skip_info = split_one_video(vp, tmpdir)
        print(f"  {vn}: {len(outputs)} outputs, skip={skip_info}")
        for o in outputs:
            sz_mb = os.path.getsize(o) / 1024 / 1024
            print(f"    {os.path.basename(o)}: {sz_mb:.1f} MB")
finally:
    shutil.rmtree(tmpdir, ignore_errors=True)
