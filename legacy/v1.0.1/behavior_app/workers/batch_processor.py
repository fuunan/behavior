# -*- coding: utf-8 -*-
"""批量处理器 — 管理批量处理的队列和进度"""
from PySide6.QtCore import QObject, Signal


class BatchProcessor(QObject):
    progress = Signal(str, int, int)  # mouse_id, current, total
    step_done = Signal(str, bool)      # mouse_id, success
    all_done = Signal()

    def __init__(self, mice, experiment_name, project_dir):
        super().__init__()
        self.mice = mice           # [(mouse_id, mouse_dir), ...]
        self.experiment_name = experiment_name
        self.project_dir = project_dir
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run_split(self, raw_video_dir):
        """对选中的鼠从 raw_video_dir 中分割"""
        from behavior_app.workers.split_worker import SplitWorker
        import os

        exp_name = self.experiment_name
        for i, (mouse_id, mouse_dir) in enumerate(self.mice):
            if self._cancelled:
                break
            self.progress.emit(mouse_id, i + 1, len(self.mice))

            output_dir = os.path.join(mouse_dir, exp_name)
            os.makedirs(output_dir, exist_ok=True)

            # 同步调用 split_one_video（不在 Worker 线程中）
            from behavior_app.core.splitter import split_one_video
            videos = glob.glob(os.path.join(raw_video_dir, "*.avi")) + \
                     glob.glob(os.path.join(raw_video_dir, "*.mp4"))
            import glob
            all_ok = True
            for v in videos:
                ids, _, skip = split_one_video(v, output_dir)
                if not ids:
                    all_ok = False

            self.step_done.emit(mouse_id, all_ok)

        self.all_done.emit()

    def run_track(self):
        """逐鼠追踪"""
        import os

        for i, (mouse_id, mouse_dir) in enumerate(self.mice):
            if self._cancelled:
                break
            self.progress.emit(mouse_id, i + 1, len(self.mice))

            exp_dir = os.path.join(mouse_dir, self.experiment_name)
            video = os.path.join(exp_dir, 'video.mp4')
            if not os.path.exists(video):
                self.step_done.emit(mouse_id, False)
                continue

            from behavior_app.core.tracker import track_one_mouse
            track_one_mouse(video, exp_dir, exp_dir)
            self.step_done.emit(mouse_id, True)

        self.all_done.emit()

    def run_analyze(self, behavior_type, total_min=None):
        """逐鼠分析"""
        import os

        for i, (mouse_id, mouse_dir) in enumerate(self.mice):
            if self._cancelled:
                break
            self.progress.emit(mouse_id, i + 1, len(self.mice))

            exp_dir = os.path.join(mouse_dir, self.experiment_name)
            analyzed_dir = os.path.join(exp_dir, 'analyzed')
            os.makedirs(analyzed_dir, exist_ok=True)

            csv_file = os.path.join(exp_dir, 'tracking.csv')
            bg_file = os.path.join(exp_dir, 'background.png')
            calib_file = os.path.join(exp_dir, 'calibration.json')

            ok = False
            try:
                if behavior_type == 'OF':
                    from behavior_app.plugins.of_plugin import analyze_one_mouse
                    ok = analyze_one_mouse(csv_file, bg_file, analyzed_dir, total_min or 5)
                elif behavior_type == 'NOR':
                    from behavior_app.plugins.nor_plugin import analyze_one_mouse
                    ok = analyze_one_mouse(csv_file, bg_file, analyzed_dir, total_min or 5)
                elif behavior_type == 'EPM':
                    from behavior_app.plugins.epm_plugin import analyze_one_mouse
                    ok = analyze_one_mouse(csv_file, bg_file, analyzed_dir, total_min or 5)
                elif behavior_type == '3CT':
                    from behavior_app.plugins.three_chamber_plugin import analyze_one_mouse
                    ok = analyze_one_mouse(exp_dir, analyzed_dir)
            except Exception:
                ok = False

            self.step_done.emit(mouse_id, ok)

        self.all_done.emit()
