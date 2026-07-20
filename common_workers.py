# -*- coding: utf-8 -*-
"""共用工作线程 — 视频分割（模式一/二）、小鼠追踪"""
import os, glob, tempfile
from PySide6.QtCore import QThread, Signal
from common_utils import split_one_video, track_one_mouse, trim_video, crop_region_video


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
