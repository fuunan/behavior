# -*- coding: utf-8 -*-
"""模式二：手绘掩膜截取视频 → 按形状裁剪，区域外填黑"""
import os, glob, tempfile
from PySide6.QtCore import QThread, Signal
from behavior_app.core.file_utils import trim_video, crop_region_video, imread_cn, imwrite_cn


class MaskSplitWorker(QThread):
    """模式二：手绘掩膜截取视频 → 按形状裁剪，区域外填黑"""
    progress = Signal(int, int, str)
    finished = Signal(list)

    def __init__(self, raw_dir, output_dir, mask_rect, mask_shape="矩形",
                 mask_data=None, trim_start=0, trim_end=0):
        """
        mask_rect: (x1, y1, x2, y2) bounding box
        mask_shape: "矩形" | "圆形" | "多边形"
        mask_data: 圆形→(cx,cy,r) | 多边形→[(x,y),...] | 矩形→None
        """
        super().__init__()
        self.raw_dir = raw_dir
        self.output_dir = output_dir
        self.mask_rect = mask_rect
        self.mask_shape = mask_shape
        self.mask_data = mask_data
        self.trim_start = trim_start
        self.trim_end = trim_end

    def run(self):
        try:
            self._do_run()
        except Exception as e:
            import traceback
            self.progress.emit(0, 1, f"错误: {e}")
            self.finished.emit([])

    def _do_run(self):
        os.makedirs(self.output_dir, exist_ok=True)
        videos = sorted(glob.glob(os.path.join(self.raw_dir, "*.avi")) +
                        glob.glob(os.path.join(self.raw_dir, "*.mp4")))
        total = len(videos)
        all_ids = []

        if total == 0:
            self.progress.emit(0, 1, "错误: Raw目录下没有视频文件")
            self.finished.emit([])
            return

        for i, v in enumerate(videos):
            orig_name = os.path.basename(v).rsplit('.', 1)[0]  # 原始文件名
            # 先裁剪时间
            work_path = v
            tmp_cleanup = False
            if self.trim_start > 0 or self.trim_end > 0:
                fd, tmp_path = tempfile.mkstemp(suffix='.mp4')
                os.close(fd)
                tmp_cleanup = True
                ok, dur, fps = trim_video(v, tmp_path, self.trim_start, self.trim_end)
                if ok:
                    work_path = tmp_path
                else:
                    self.progress.emit(i + 1, total,
                        f"裁剪失败: {os.path.basename(v)}")
                    try: os.unlink(tmp_path)
                    except OSError: pass
                    tmp_cleanup = False
                    continue

            # 区域裁剪（传入形状参数 + 原始文件名确保输出名正确）
            out_path, name = crop_region_video(work_path, self.output_dir,
                                                self.mask_rect[0], self.mask_rect[1],
                                                self.mask_rect[2], self.mask_rect[3],
                                                self.mask_shape, self.mask_data,
                                                out_name=orig_name)
            if out_path:
                all_ids.append(name)
                self.progress.emit(i + 1, total,
                    f"掩膜截取: {os.path.basename(v)}")
            else:
                self.progress.emit(i + 1, total,
                    f"截取失败: {os.path.basename(v)}")

            # 清理临时文件
            if tmp_cleanup:
                try: os.unlink(work_path)
                except OSError: pass

        self.finished.emit(sorted(set(all_ids)))
