# -*- coding: utf-8 -*-
"""CommandExecutor v1.0.0 — 统一命令层 API

UI 面板和未来的 Agent 入口共用此层。
所有操作通过此 API 执行，确保数据一致性和文件系统同步。
"""

import os, shutil, glob
import json

from behavior_app.core.scanner import ProjectScanner
from behavior_app.core.splitter import split_one_video
from behavior_app.core.tracker import track_one_mouse
from behavior_app.core.aggregator import IndicatorAggregator
from behavior_app.models import BatchAssignment


class CommandExecutor:
    """所有操作的统一入口"""

    def __init__(self, project_dir):
        self.project_dir = project_dir

    # ==================== 项目 ====================

    def init_project(self):
        """初始化项目目录结构"""
        os.makedirs(self.project_dir, exist_ok=True)
        for sub in ["raw", "colony", "results"]:
            os.makedirs(os.path.join(self.project_dir, sub), exist_ok=True)
        # 初始化空的 colony JSON
        colony_dir = os.path.join(self.project_dir, "colony")
        for fname, default in [
            ("strains.json", {"strains": []}),
            ("cages.json", {"cages": []}),
            ("breeding.json", {"pairs": []}),
        ]:
            path = os.path.join(colony_dir, fname)
            if not os.path.exists(path):
                ProjectScanner.write_colony_json(colony_dir, fname, default)

    def refresh(self):
        """重新扫描项目"""
        return ProjectScanner.scan(self.project_dir)

    # ==================== 鼠管理 ====================

    def add_mouse(self, mouse_id, **kwargs):
        """添加一只新鼠"""
        mouse_dir = os.path.join(self.project_dir, mouse_id)
        if os.path.exists(mouse_dir):
            raise FileExistsError(f"鼠 {mouse_id} 已存在")
        os.makedirs(mouse_dir, exist_ok=True)
        data = ProjectScanner._default_mouse_json(mouse_dir)
        data["mouse_id"] = mouse_id
        for key in ("ear_tag", "strain", "sex", "genotype", "birth_date",
                     "wean_date", "cage_id", "status"):
            if key in kwargs:
                data[key] = kwargs[key]
        ProjectScanner.write_mouse_json(mouse_dir, data)
        return data

    def update_mouse(self, mouse_id, updates):
        """更新鼠的字段（字典格式）"""
        mouse_dir = os.path.join(self.project_dir, mouse_id)
        data = ProjectScanner.read_mouse_json(mouse_dir)
        data.update(updates)
        ProjectScanner.write_mouse_json(mouse_dir, data)

    def add_life_event(self, mouse_id, date, event, detail=""):
        """添加生命周期事件"""
        mouse_dir = os.path.join(self.project_dir, mouse_id)
        data = ProjectScanner.read_mouse_json(mouse_dir)
        data.setdefault("life_events", []).append({
            "date": date, "event": event, "detail": detail
        })
        ProjectScanner.write_mouse_json(mouse_dir, data)

    def batch_update_mice(self, updates_by_mouse):
        """批量更新多只鼠。updates_by_mouse: {mouse_id: {field: value}}
        支持特殊键 "__add_life_event": {"date":..., "event":...}
        支持特殊键 "__status": "new_status"
        """
        for mouse_id, updates in updates_by_mouse.items():
            mouse_dir = os.path.join(self.project_dir, mouse_id)
            data = ProjectScanner.read_mouse_json(mouse_dir)

            # 处理特殊键
            life_event = updates.pop("__add_life_event", None)
            new_status = updates.pop("__status", None)
            new_cage = updates.pop("__cage_id", None)

            data.update(updates)
            if life_event:
                data.setdefault("life_events", []).append(life_event)
            if new_status:
                data["status"] = new_status
            if new_cage:
                data["cage_id"] = new_cage

            ProjectScanner.write_mouse_json(mouse_dir, data)

    # ==================== 实验批次 ====================

    def create_batch(self, mouse_ids, experiment_name, paradigm):
        """创建实验批次：给 N 只鼠创建 {exp_name}/ 子目录 + 更新 mouse.json"""
        for mid in mouse_ids:
            mouse_dir = os.path.join(self.project_dir, mid)
            ProjectScanner.add_experiment(mouse_dir, experiment_name, paradigm)

    def split_and_assign(self, assignments, experiment_name):
        """分割 raw 视频并分配到各鼠文件夹

        assignments: list of BatchAssignment
        """
        # 按 raw_video 分组
        by_video = {}
        for a in assignments:
            by_video.setdefault(a.raw_video, []).append(a)

        results = []
        for raw_video, assigns in by_video.items():
            # 为每个象限构建输出映射: {象限号: (输出路径, mouse_id)}
            quad_outputs = {}
            for a in assigns:
                mouse_dir = os.path.join(self.project_dir, a.mouse_id, a.experiment_name)
                os.makedirs(mouse_dir, exist_ok=True)
                quad_outputs[a.quadrant] = (mouse_dir, a.mouse_id)

            # 调用分割（当前 split_one_video 输出到单目录）
            # v1.0.0 改造：输出到各鼠文件夹
            self._split_to_mice(raw_video, quad_outputs)

            # 标记每只鼠的 split 状态
            for _, mid in quad_outputs.values():
                mouse_dir = os.path.join(self.project_dir, mid)
                self._set_exp_status(mid, experiment_name, "split", True)

            results.append({
                "video": raw_video,
                "mice": list(set(m for _, m in quad_outputs.values())),
            })

        return results

    def _split_to_mice(self, video_path, quad_outputs):
        """分割视频，输出到各鼠的文件夹

        quad_outputs: {象限号: (输出目录, mouse_id)}
        1=左上, 2=右上, 3=左下, 4=右下
        """
        import cv2
        cap = cv2.VideoCapture(video_path)
        fw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        fh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        cap.release()

        sw, sh = fw // 2, fh // 2
        quad_rects = {1: (0, 0), 2: (sw, 0), 3: (0, sh), 4: (sw, sh)}

        writers = {}
        for qnum, (out_dir, _) in quad_outputs.items():
            if qnum not in quad_rects:
                continue
            out_path = os.path.join(out_dir, "video.mp4")
            w = cv2.VideoWriter(out_path, cv2.VideoWriter_fourcc(*'mp4v'), fps, (sw, sh))
            writers[qnum] = w

        cap2 = cv2.VideoCapture(video_path)
        while True:
            ret, frame = cap2.read()
            if not ret:
                break
            for qnum, w in writers.items():
                qx, qy = quad_rects[qnum]
                w.write(frame[qy:qy + sh, qx:qx + sw])

        for w in writers.values():
            w.release()
        cap2.release()

    def run_tracking(self, mouse_ids, experiment_name):
        """对指定鼠的指定实验执行追踪"""
        results = []
        for mid in mouse_ids:
            exp_dir = os.path.join(self.project_dir, mid, experiment_name)
            video_path = os.path.join(exp_dir, "video.mp4")
            if not os.path.exists(video_path):
                results.append({"mouse_id": mid, "ok": False, "error": "视频不存在"})
                continue

            # 查找掩膜
            mask_path = None
            masks_dir = os.path.join(self.project_dir, "tracked", "masks")
            for ext in ['.png', '.jpg', '.bmp']:
                mp = os.path.join(masks_dir, mid + ext) if os.path.isdir(masks_dir) else ""
                if mp and os.path.exists(mp):
                    mask_path = mp
                    break
            # 回退：同目录下 _mask.png
            if not mask_path:
                mp = os.path.join(exp_dir, f"{mid}_mask.png")
                if os.path.exists(mp):
                    mask_path = mp

            name, ok = track_one_mouse(video_path, exp_dir, exp_dir, mask_path)
            if ok:
                self._set_exp_status(mid, experiment_name, "tracked", True)
            results.append({"mouse_id": mid, "ok": ok})

        return results

    def run_analysis(self, mouse_ids, experiment_name, paradigm, params=None):
        """对指定鼠的指定实验执行分析

        paradigm: "OF" / "NOR" / "EPM" / "3CT"
        params: {"total_min": 5, "arena_width_cm": 40} 等
        """
        params = params or {}
        results = []

        for mid in mouse_ids:
            exp_dir = os.path.join(self.project_dir, mid, experiment_name)
            analyzed_dir = os.path.join(exp_dir, "analyzed")
            os.makedirs(analyzed_dir, exist_ok=True)

            csv_path = os.path.join(exp_dir, "tracking.csv")
            if not os.path.exists(csv_path):
                # 尝试查找任意 csv
                csvs = glob.glob(os.path.join(exp_dir, "*.csv"))
                csv_path = csvs[0] if csvs else ""

            bg_path = os.path.join(exp_dir, "background.png")
            calib_path = os.path.join(exp_dir, "calibration.json")

            try:
                if paradigm == "OF":
                    from behavior_app.plugins.of_plugin import analyze_one_mouse_of
                    roi = self._load_calib(calib_path)
                    r = analyze_one_mouse_of(
                        csv_path, bg_path, analyzed_dir,
                        params.get("total_min", 10),
                        params.get("arena_width_cm", 40.0),
                        roi
                    )
                    results.append(r)

                elif paradigm == "NOR":
                    from behavior_app.plugins.nor_plugin import analyze_one_mouse_nor
                    roi = self._load_calib(calib_path)
                    r = analyze_one_mouse_nor(
                        csv_path, bg_path, roi, analyzed_dir,
                        params.get("total_min", 5)
                    )
                    results.append(r)

                elif paradigm == "EPM":
                    from behavior_app.plugins.epm_plugin import analyze_one_mouse_epm
                    roi = self._load_calib(calib_path)
                    r = analyze_one_mouse_epm(
                        csv_path, bg_path, analyzed_dir,
                        params.get("total_min", 5), roi
                    )
                    results.append(r)

                elif paradigm == "3CT":
                    from behavior_app.plugins.three_chamber_plugin import analyze_one_mouse_3ct
                    roi = self._load_calib(calib_path)
                    # 3CT 需要三阶段 CSV
                    phase_csvs = {}
                    for pn in ['phase1', 'phase2', 'phase3']:
                        cp = os.path.join(exp_dir, pn, f'{mid}_{pn}.csv')
                        if not os.path.exists(cp):
                            cp = os.path.join(exp_dir, pn, 'tracking.csv')
                        if os.path.exists(cp):
                            phase_csvs[pn] = cp
                    r = analyze_one_mouse_3ct(
                        phase_csvs, bg_path, roi, analyzed_dir,
                        params.get("total_min", 10)
                    )
                    results.append(r)

                else:
                    results.append({"mouse_id": mid, "error": f"未知范式: {paradigm}"})
                    continue

                self._set_exp_status(mid, experiment_name, "analyzed", True)

            except Exception as e:
                results.append({"mouse_id": mid, "error": str(e)})

        return results

    def _load_calib(self, calib_path):
        """加载标定 JSON"""
        if os.path.exists(calib_path):
            try:
                with open(calib_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _set_exp_status(self, mouse_id, exp_name, step, value):
        """更新实验处理状态"""
        mouse_dir = os.path.join(self.project_dir, mouse_id)
        data = ProjectScanner.read_mouse_json(mouse_dir)
        data.setdefault("experiments", {}).setdefault(exp_name, {}).setdefault("status", {})
        data["experiments"][exp_name]["status"][step] = value
        ProjectScanner.write_mouse_json(mouse_dir, data)

    # ==================== 结果聚合 ====================

    def aggregate(self, experiment_names, filters=None):
        """跨批次聚合结果

        experiment_names: ["3CT_0722", "3CT_0805"]
        filters: {"genotype": ["WT"], "sex": ["M"]}
        """
        filters = filters or {}
        results_dir = os.path.join(self.project_dir, "results")
        os.makedirs(results_dir, exist_ok=True)

        # 遍历每只鼠，按实验名收集 all.csv
        rows = []
        for mouse_id in sorted(os.listdir(self.project_dir)):
            mouse_dir = os.path.join(self.project_dir, mouse_id)
            if not os.path.isdir(mouse_dir) or mouse_id.startswith('.'):
                continue
            if mouse_id in ("raw", "colony", "results", "__pycache__"):
                continue

            # 加载鼠的元数据
            mouse_json = ProjectScanner.read_mouse_json(mouse_dir)

            # 应用筛选
            if filters:
                gt = mouse_json.get("genotype", "")
                sx = mouse_json.get("sex", "")
                if "genotype" in filters and gt not in filters["genotype"]:
                    continue
                if "sex" in filters and sx not in filters["sex"]:
                    continue

            for exp_name in experiment_names:
                all_csv = os.path.join(mouse_dir, exp_name, "analyzed", "all.csv")
                if not os.path.exists(all_csv):
                    # 尝试 *_all.csv
                    analyzed_dir = os.path.join(mouse_dir, exp_name, "analyzed")
                    if os.path.isdir(analyzed_dir):
                        csvs = glob.glob(os.path.join(analyzed_dir, "*_all.csv"))
                        all_csv = csvs[0] if csvs else ""
                if all_csv and os.path.exists(all_csv):
                    import pandas as pd
                    try:
                        df = pd.read_csv(all_csv)
                        if len(df) > 0:
                            row = df.iloc[0].to_dict()
                            row['mouse_id'] = mouse_id
                            row['experiment'] = exp_name
                            row['genotype'] = mouse_json.get("genotype", "")
                            row['sex'] = mouse_json.get("sex", "")
                            row['strain'] = mouse_json.get("strain", "")
                            rows.append(row)
                    except Exception:
                        pass

        if not rows:
            return None

        import pandas as pd
        combined = pd.DataFrame(rows)
        # mouse_id 放第一列
        meta_cols = ['mouse_id', 'experiment', 'genotype', 'sex', 'strain']
        indicator_cols = [c for c in combined.columns if c not in meta_cols]
        combined = combined[meta_cols + indicator_cols]

        # 保存
        out_name = "_vs_".join(experiment_names)
        out_path = os.path.join(results_dir, f"combined_{out_name}.csv")
        combined.to_csv(out_path, index=False)
        return combined

    def export(self, experiment_names, export_path, export_format='prism'):
        """导出为统计分析格式

        export_format:
          - 'prism': GraphPad Prism 长格式（列=组别, 每列=一个指标的所有观测值）
          - 'wide': 宽格式（一行一只鼠）
          - 'tidy': R/tidyverse 长格式（行=观测值）
        """
        combined = self.aggregate(experiment_names)
        if combined is None:
            return None

        if export_format == 'prism':
            # GraphPad: 每个指标一列，按基因型分组
            # 简化版：导出 genotype 分组后的核心指标列
            combined.to_csv(export_path, index=False)
        elif export_format == 'tidy':
            # 长格式：每个观测值一行
            id_vars = ['mouse_id', 'experiment', 'genotype', 'sex', 'strain']
            import pandas as pd
            tidy = pd.melt(combined, id_vars=id_vars,
                           var_name='indicator', value_name='value')
            tidy.to_csv(export_path, index=False)
        else:
            combined.to_csv(export_path, index=False)

        return export_path
