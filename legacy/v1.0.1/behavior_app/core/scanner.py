# -*- coding: utf-8 -*-
"""项目扫描器 v1.0.0 — 扫描鼠文件夹 + colony/ + raw/，构建完整 Project 数据"""
import os, json, glob, re

from behavior_app.models import (
    Mouse, MouseParents, LifeEvent, Experiment,
    Project, Strain, Cage, BreedingPair, Litter,
)


class ProjectScanner:
    """扫描项目目录，重建所有数据结构（文件系统是唯一真相源）"""

    @staticmethod
    def scan(project_dir):
        """完整扫描项目目录，返回 Project 实例"""
        if not os.path.isdir(project_dir):
            return Project(project_dir=project_dir)

        project = Project(project_dir=project_dir)
        project.raw_dir = os.path.join(project_dir, "raw")
        project.results_dir = os.path.join(project_dir, "results")

        # 扫描 colony/ 目录
        colony_dir = os.path.join(project_dir, "colony")
        if os.path.isdir(colony_dir):
            project.strains = ProjectScanner._read_strains(colony_dir)
            project.cages = ProjectScanner._read_cages(colony_dir)
            project.breeding_pairs = ProjectScanner._read_breeding(colony_dir)

        # 扫描每只鼠的文件夹
        expt_types = set()
        expt_names = set()
        for entry in sorted(os.listdir(project_dir)):
            mouse_dir = os.path.join(project_dir, entry)
            if not os.path.isdir(mouse_dir) or entry.startswith('.'):
                continue
            # 跳过系统目录
            if entry in ("raw", "colony", "results", "__pycache__"):
                continue

            mouse = ProjectScanner._scan_mouse(mouse_dir, entry)
            if mouse:
                project.mice[mouse.mouse_id] = mouse
                for exp_name, exp in mouse.experiments.items():
                    expt_types.add(exp.type)
                    expt_names.add(exp_name)

        project.experiment_types = sorted(expt_types)
        project.experiment_names = sorted(expt_names)
        return project

    # ==================== 鼠扫描 ====================

    @staticmethod
    def _scan_mouse(mouse_dir, folder_name):
        """扫描单只鼠的文件夹"""
        json_data = ProjectScanner.read_mouse_json(mouse_dir)

        # 从 JSON 提取基础字段
        mouse = Mouse(
            mouse_id=json_data.get("mouse_id", folder_name),
            ear_tag=json_data.get("ear_tag", ""),
            strain=json_data.get("strain", ""),
            sex=json_data.get("sex", ""),
            genotype=json_data.get("genotype", ""),
            birth_date=json_data.get("birth_date", ""),
            wean_date=json_data.get("wean_date", ""),
            cage_id=json_data.get("cage_id", ""),
            status=json_data.get("status", "active"),
            metadata=json_data.get("metadata", {}),
            path=folder_name,
        )

        # 父母信息
        parents_raw = json_data.get("parents", {})
        if parents_raw:
            mouse.parents = MouseParents(
                sire=parents_raw.get("sire", ""),
                dam=parents_raw.get("dam", ""),
                litter_id=parents_raw.get("litter_id", ""),
            )

        # 生命周期事件
        for evt in json_data.get("life_events", []):
            mouse.life_events.append(LifeEvent(
                date=evt.get("date", ""),
                event=evt.get("event", ""),
                detail=evt.get("detail", ""),
            ))

        # 扫描实验子目录
        experiments = {}
        for sub in sorted(os.listdir(mouse_dir)):
            sub_path = os.path.join(mouse_dir, sub)
            if not os.path.isdir(sub_path) or sub == "mouse.json":
                continue
            m = re.match(r'^([A-Za-z]+)_(\d{8})$', sub)
            if m:
                etype = m.group(1).upper()
                edate = m.group(2)
                type_map = {'OF': 'OF', 'NOR': 'NOR', 'EPM': 'EPM', '3CT': '3CT'}
                etype = type_map.get(etype, etype)

                exp = Experiment(
                    name=sub,
                    type=etype,
                    date=edate,
                    files=ProjectScanner._scan_exp_files(sub_path),
                    status=ProjectScanner._check_exp_status(sub_path),
                )
                # 3CT 子阶段
                if etype == '3CT':
                    exp.phases = [p for p in sorted(os.listdir(sub_path))
                                  if os.path.isdir(os.path.join(sub_path, p)) and p.startswith('phase')]
                experiments[sub] = exp

        mouse.experiments = experiments
        return mouse

    @staticmethod
    def _scan_exp_files(exp_dir):
        """扫描实验目录中已知文件"""
        files = {}
        for f in os.listdir(exp_dir):
            full = os.path.join(exp_dir, f)
            if os.path.isfile(full):
                if f == 'video.mp4' or f.endswith('.mp4'):
                    files['video'] = os.path.join(os.path.basename(exp_dir), f)
                elif f.endswith('.csv') and 'tracking' in f.lower():
                    files['tracking'] = os.path.join(os.path.basename(exp_dir), f)
                elif f == 'background.png':
                    files['background'] = os.path.join(os.path.basename(exp_dir), f)
                elif f == 'calibration.json':
                    files['calibration'] = os.path.join(os.path.basename(exp_dir), f)
            elif os.path.isdir(full) and f == 'analyzed':
                files['analysis'] = {}
                for af in os.listdir(full):
                    key = af.replace('.csv', '').replace('.png', '')
                    files['analysis'][key] = os.path.join(os.path.basename(exp_dir), 'analyzed', af)
        return files

    @staticmethod
    def _check_exp_status(exp_dir):
        """检测实验处理状态"""
        status = {"split": False, "tracked": False, "calibrated": False, "analyzed": False}
        if os.path.exists(os.path.join(exp_dir, 'video.mp4')):
            status["split"] = True
        for f in os.listdir(exp_dir):
            if f.endswith('.csv'):
                status["tracked"] = True
                break
        if os.path.exists(os.path.join(exp_dir, 'calibration.json')):
            status["calibrated"] = True
        if os.path.isdir(os.path.join(exp_dir, 'analyzed')):
            status["analyzed"] = True
        return status

    # ==================== colony/ 扫描 ====================

    @staticmethod
    def _read_strains(colony_dir):
        path = os.path.join(colony_dir, "strains.json")
        if not os.path.exists(path):
            return []
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return [Strain(**s) for s in data.get("strains", [])]
        except Exception:
            return []

    @staticmethod
    def _read_cages(colony_dir):
        path = os.path.join(colony_dir, "cages.json")
        if not os.path.exists(path):
            return []
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return [Cage(**c) for c in data.get("cages", [])]
        except Exception:
            return []

    @staticmethod
    def _read_breeding(colony_dir):
        path = os.path.join(colony_dir, "breeding.json")
        if not os.path.exists(path):
            return []
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            pairs = []
            for p in data.get("pairs", []):
                litters = [Litter(**l) for l in p.pop("litters", [])]
                pair = BreedingPair(**p, litters=litters)
                pairs.append(pair)
            return pairs
        except Exception:
            return []

    @staticmethod
    def write_colony_json(colony_dir, filename, data_dict):
        """写入 colony/ 下的 JSON 文件"""
        os.makedirs(colony_dir, exist_ok=True)
        path = os.path.join(colony_dir, filename)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data_dict, f, ensure_ascii=False, indent=2)

    # ==================== mouse.json 读写 ====================

    @staticmethod
    def read_mouse_json(mouse_dir):
        """读取 mouse.json，不存在则返回默认结构（v1.0.0 字段）"""
        json_path = os.path.join(mouse_dir, 'mouse.json')
        if os.path.exists(json_path):
            try:
                with open(json_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                # 兼容旧版：确保顶层字段存在
                data.setdefault("mouse_id", os.path.basename(mouse_dir))
                data.setdefault("ear_tag", "")
                data.setdefault("strain", "")
                data.setdefault("sex", data.get("metadata", {}).get("sex", ""))
                data.setdefault("genotype", data.get("metadata", {}).get("genotype", ""))
                data.setdefault("birth_date", "")
                data.setdefault("wean_date", "")
                data.setdefault("cage_id", data.get("metadata", {}).get("cage", ""))
                data.setdefault("parents", {})
                data.setdefault("status", "active")
                data.setdefault("life_events", [])
                data.setdefault("metadata", data.get("metadata", {}))
                data.setdefault("experiments", {})
                return data
            except (json.JSONDecodeError, IOError):
                pass
        return ProjectScanner._default_mouse_json(mouse_dir)

    @staticmethod
    def _default_mouse_json(mouse_dir):
        """v1.0.0 默认 mouse.json 结构"""
        return {
            "mouse_id": os.path.basename(mouse_dir),
            "ear_tag": "",
            "strain": "",
            "sex": "",
            "genotype": "",
            "birth_date": "",
            "wean_date": "",
            "cage_id": "",
            "parents": {},
            "status": "active",
            "life_events": [],
            "metadata": {"treatment": "", "notes": ""},
            "experiments": {},
        }

    @staticmethod
    def write_mouse_json(mouse_dir, data):
        """写入 mouse.json"""
        json_path = os.path.join(mouse_dir, 'mouse.json')
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @staticmethod
    def add_experiment(mouse_dir, exp_name, exp_type):
        """为小鼠新增实验子文件夹 + 更新 mouse.json"""
        exp_dir = os.path.join(mouse_dir, exp_name)
        os.makedirs(exp_dir, exist_ok=True)
        data = ProjectScanner.read_mouse_json(mouse_dir)
        data.setdefault('experiments', {})
        if exp_name not in data['experiments']:
            data['experiments'][exp_name] = {
                "type": exp_type,
                "date": exp_name.split('_')[-1] if '_' in exp_name else "",
                "status": {"split": False, "tracked": False, "analyzed": False},
            }
        ProjectScanner.write_mouse_json(mouse_dir, data)

    # ==================== 兼容旧版 scan() 返回格式 ====================

    @staticmethod
    def scan_dict(project_dir):
        """兼容旧版：返回 dict 格式（供 MouseTableWidget.set_data() 使用）"""
        import re as _re
        mice = {}
        expt_types = set()
        expt_names = set()

        if not os.path.isdir(project_dir):
            return {"mice": {}, "experiment_types": [], "experiment_names": [], "_project_dir": project_dir}

        for entry in sorted(os.listdir(project_dir)):
            mouse_dir = os.path.join(project_dir, entry)
            if not os.path.isdir(mouse_dir) or entry.startswith('.'):
                continue
            if entry in ("raw", "colony", "results", "__pycache__"):
                continue

            mouse_json = ProjectScanner.read_mouse_json(mouse_dir)
            experiments = {}
            for sub in sorted(os.listdir(mouse_dir)):
                sub_path = os.path.join(mouse_dir, sub)
                if not os.path.isdir(sub_path) or sub == 'mouse.json':
                    continue
                m = _re.match(r'^([A-Za-z]+)_(\d{8})$', sub)
                if m:
                    etype = m.group(1).upper()
                    edate = m.group(2)
                    type_map = {'OF': 'OF', 'NOR': 'NOR', 'EPM': 'EPM', '3CT': '3CT'}
                    etype = type_map.get(etype, etype)
                    exp_info = {
                        "name": sub,
                        "type": etype,
                        "date": edate,
                        "files": ProjectScanner._scan_exp_files(sub_path),
                        "status": ProjectScanner._check_exp_status(sub_path),
                    }
                    if etype == '3CT':
                        phases = [p for p in sorted(os.listdir(sub_path))
                                  if os.path.isdir(os.path.join(sub_path, p)) and p.startswith('phase')]
                        if phases:
                            exp_info["phases"] = phases
                    experiments[sub] = exp_info
                    expt_types.add(etype)
                    expt_names.add(sub)

            mice[entry] = {
                "path": entry,
                "mouse_json": mouse_json,
                "experiments": experiments,
            }

        return {
            "_project_dir": project_dir,
            "mice": mice,
            "experiment_types": sorted(expt_types),
            "experiment_names": sorted(expt_names),
        }
