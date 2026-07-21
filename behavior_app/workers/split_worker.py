# -*- coding: utf-8 -*-
"""四分分割视频 → 单只小鼠，支持裁剪开头/结尾（v0.3.2 移除 meta_map）"""
import os, glob, tempfile
from PySide6.QtCore import QThread, Signal
from behavior_app.core.splitter import split_one_video
from behavior_app.core.file_utils import trim_video


class SplitWorker(QThread):
    """四分分割视频 → 单只小鼠，支持裁剪开头/结尾（v0.3.2 移除 meta_map）"""
    progress = Signal(int, int, str)
    finished = Signal(list)

    def __init__(self, raw_dir, output_dir, trim_start=0, trim_end=0):
        super().__init__()
        self.raw_dir = raw_dir
        self.output_dir = output_dir
        self.trim_start = trim_start
        self.trim_end = trim_end

    def run(self):
        try:
            self._do_run()
        except Exception as e:
            self.progress.emit(0, 1, f"错误: {e}")
            self.finished.emit([])

    def _do_run(self):
        os.makedirs(self.output_dir, exist_ok=True)
        videos = glob.glob(os.path.join(self.raw_dir, "*.avi"))
        videos += glob.glob(os.path.join(self.raw_dir, "*.mp4"))
        total = len(videos)
        all_ids = []

        for i, v in enumerate(videos):
            if self.trim_start > 0 or self.trim_end > 0:
                # 先裁剪到临时文件，再分割
                fd, tmp_path = tempfile.mkstemp(suffix='.mp4')
                os.close(fd)
                ok, dur, fps = trim_video(v, tmp_path, self.trim_start, self.trim_end)
                if ok:
                    ids, _, skip_info = split_one_video(tmp_path, self.output_dir)
                    all_ids.extend(ids)
                    msg = f"裁剪+分割: {os.path.basename(v)}"
                    if skip_info:
                        msg += f" [{skip_info}]"
                    self.progress.emit(i + 1, total, msg)
                else:
                    self.progress.emit(i + 1, total,
                        f"裁剪失败: {os.path.basename(v)}")
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            else:
                ids, _, skip_info = split_one_video(v, self.output_dir)
                all_ids.extend(ids)
                msg = f"分割: {os.path.basename(v)}"
                if skip_info:
                    msg += f" [{skip_info}]"
                self.progress.emit(i + 1, total, msg)

        self.finished.emit(sorted(set(all_ids)))
