# -*- coding: utf-8 -*-
"""项目扫描器 — 扫描项目文件夹，构建/重建 mouse.json"""
import os, json, glob


class ProjectScanner:
    @staticmethod
    def scan(project_dir):
        """扫描项目目录，返回数据字典"""
        import re
        
        mice = {}
        expt_types = set()
        expt_names = set()
        
        if not os.path.isdir(project_dir):
            return {"mice": {}, "experiment_types": [], "experiment_names": []}
        
        for entry in sorted(os.listdir(project_dir)):
            mouse_dir = os.path.join(project_dir, entry)
            if not os.path.isdir(mouse_dir) or entry.startswith('.'):
                continue
            
            mouse_json = ProjectScanner.read_mouse_json(mouse_dir)
            mouse_id = entry
            
            # 从文件系统检测实验
            experiments = {}
            for sub in sorted(os.listdir(mouse_dir)):
                sub_path = os.path.join(mouse_dir, sub)
                if not os.path.isdir(sub_path) or sub == 'mouse.json':
                    continue
                # 解析实验名: OF_20260701
                m = re.match(r'^([A-Za-z]+)_(\d{8})$', sub)
                if m:
                    etype = m.group(1).upper()
                    edate = m.group(2)
                    # 规范化类型名
                    type_map = {'OF': 'OF', 'NOR': 'NOR', 'EPM': 'EPM', '3CT': '3CT'}
                    etype = type_map.get(etype, etype)
                    
                    exp_info = {
                        "name": sub,
                        "type": etype,
                        "date": edate,
                        "files": ProjectScanner._scan_exp_files(sub_path),
                        "status": ProjectScanner._check_exp_status(sub_path),
                    }
                    # 检测 3CT 子阶段
                    if etype == '3CT':
                        phases = [p for p in sorted(os.listdir(sub_path))
                                  if os.path.isdir(os.path.join(sub_path, p)) and p.startswith('phase')]
                        if phases:
                            exp_info["phases"] = phases
                    
                    experiments[sub] = exp_info
                    expt_types.add(etype)
                    expt_names.add(sub)
            
            mouse_data = {
                "path": entry,
                "mouse_json": mouse_json,
                "experiments": experiments,
            }
            mice[mouse_id] = mouse_data
        
        return {
            "mice": mice,
            "experiment_types": sorted(expt_types),
            "experiment_names": sorted(expt_names),
        }
    
    @staticmethod
    def _scan_exp_files(exp_dir):
        """扫描实验目录中的文件"""
        files = {}
        for f in os.listdir(exp_dir):
            full = os.path.join(exp_dir, f)
            if os.path.isfile(full):
                if f == 'video.mp4' or f.endswith('.mp4'):
                    files['video'] = os.path.join(os.path.basename(exp_dir), f)
                elif f == 'tracking.csv' or f.endswith('.csv'):
                    files['tracking'] = os.path.join(os.path.basename(exp_dir), f)
                elif f == 'background.png':
                    files['background'] = os.path.join(os.path.basename(exp_dir), f)
                elif f == 'calibration.json':
                    files['calibration'] = os.path.join(os.path.basename(exp_dir), f)
            elif os.path.isdir(full) and f == 'analyzed':
                files['analysis'] = {}
                for af in os.listdir(full):
                    files['analysis'][af.replace('.csv', '').replace('.png', '')] = \
                        os.path.join(os.path.basename(exp_dir), 'analyzed', af)
        return files
    
    @staticmethod
    def _check_exp_status(exp_dir):
        """检测实验处理状态"""
        status = {"split": False, "tracked": False, "calibrated": False, "analyzed": False}
        # split: 有 video.mp4 就认为已分割
        if os.path.exists(os.path.join(exp_dir, 'video.mp4')):
            status["split"] = True
        # tracked: 有 tracking.csv
        for f in os.listdir(exp_dir):
            if f.endswith('.csv'):
                status["tracked"] = True
                break
        # calibrated: 有 calibration.json
        if os.path.exists(os.path.join(exp_dir, 'calibration.json')):
            status["calibrated"] = True
        # analyzed: 有 analyzed/ 子目录
        if os.path.isdir(os.path.join(exp_dir, 'analyzed')):
            status["analyzed"] = True
        return status
    
    @staticmethod
    def read_mouse_json(mouse_dir):
        """读取 mouse.json，不存在则返回默认结构"""
        json_path = os.path.join(mouse_dir, 'mouse.json')
        if os.path.exists(json_path):
            try:
                with open(json_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
        return {
            "mouse_id": os.path.basename(mouse_dir),
            "metadata": {"cage": "", "sex": "", "genotype": "", "treatment": ""},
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
        if 'experiments' not in data:
            data['experiments'] = {}
        if exp_name not in data['experiments']:
            data['experiments'][exp_name] = {
                "type": exp_type,
                "date": exp_name.split('_')[-1] if '_' in exp_name else "",
                "status": {"split": False, "tracked": False, "analyzed": False},
            }
        ProjectScanner.write_mouse_json(mouse_dir, data)
