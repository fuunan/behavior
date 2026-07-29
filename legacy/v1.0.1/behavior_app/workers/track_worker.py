# -*- coding: utf-8 -*-
"""追踪小鼠 → CSV + 背景图"""
import os, glob
from PySide6.QtCore import QThread, Signal
from behavior_app.core.tracker import track_one_mouse


class TrackWorker(QThread):
    """追踪小鼠 → CSV + 背景图"""
    progress = Signal(int, int, str)
    finished = Signal()

    def __init__(self, video_dir, bg_dir, csv_dir, mask_dir=None):
        super().__init__()
        self.video_dir = video_dir
        self.bg_dir = bg_dir
        self.csv_dir = csv_dir
        self.mask_dir = mask_dir

    def run(self):
        os.makedirs(self.bg_dir, exist_ok=True)
        os.makedirs(self.csv_dir, exist_ok=True)
        videos = sorted(glob.glob(os.path.join(self.video_dir, "**", "*.avi"), recursive=True) +
                        glob.glob(os.path.join(self.video_dir, "**", "*.mp4"), recursive=True))
        total = len(videos)

        calib_frames_dir = os.path.join(os.path.dirname(self.bg_dir), "calib_frames")
        os.makedirs(calib_frames_dir, exist_ok=True)

        for i, v in enumerate(videos):
            name = os.path.basename(v).rsplit('.', 1)[0]

            # 子目录镜像：计算相对路径，在输出端创建对应子目录
            rel_dir = os.path.relpath(os.path.dirname(v), self.video_dir)
            if rel_dir == '.':
                csv_out_dir = self.csv_dir
                bg_out_dir = self.bg_dir
            else:
                csv_out_dir = os.path.join(self.csv_dir, rel_dir)
                bg_out_dir = os.path.join(self.bg_dir, rel_dir)
                os.makedirs(csv_out_dir, exist_ok=True)
                os.makedirs(bg_out_dir, exist_ok=True)

            mask_path = None
            # 优先从 mask_dir 查找
            if self.mask_dir:
                for ext in ['.png', '.jpg', '.bmp']:
                    mp = os.path.join(self.mask_dir, name + ext)
                    if os.path.exists(mp):
                        mask_path = mp
                        break
            # 回退：查找视频同目录下的 _mask.png（掩膜分割自动生成）
            if not mask_path:
                mp = os.path.join(os.path.dirname(v), name + '_mask.png')
                if os.path.exists(mp):
                    mask_path = mp
                    # 复制到 tracked/masks 目录供后续使用
                    if self.mask_dir:
                        os.makedirs(self.mask_dir, exist_ok=True)
                        import shutil
                        shutil.copy2(mp, os.path.join(self.mask_dir, name + '.png'))

            # 追踪：输出到子目录镜像路径
            track_name, ok = track_one_mouse(v, bg_out_dir, csv_out_dir, mask_path)

            # calib_frames 同步
            bg_src = os.path.join(bg_out_dir, track_name + '.png')
            if os.path.exists(bg_src):
                import shutil
                shutil.copy2(bg_src, os.path.join(calib_frames_dir, track_name + '.png'))

            self.progress.emit(i + 1, total, f"追踪: {track_name}")

        self.finished.emit()
