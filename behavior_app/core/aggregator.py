# -*- coding: utf-8 -*-
"""结果聚合器 — 从所有小鼠的 analyzed/ 结果聚合 indicator.csv"""
import os, glob
import pandas as pd


class IndicatorAggregator:
    @staticmethod
    def aggregate(project_dir, experiment_name):
        """聚合指定实验的所有小鼠分析结果"""
        rows = []
        for mouse_dir in sorted(os.listdir(project_dir)):
            full = os.path.join(project_dir, mouse_dir)
            if not os.path.isdir(full) or mouse_dir.startswith('.'):
                continue
            
            all_csv = os.path.join(full, experiment_name, 'analyzed', 'all.csv')
            if os.path.exists(all_csv):
                try:
                    df = pd.read_csv(all_csv)
                    if len(df) > 0:
                        row = df.iloc[0].to_dict()
                        row['mouse_id'] = mouse_dir
                        rows.append(row)
                except Exception:
                    pass
            else:
                # 尝试查找任意 *_all.csv
                analyzed_dir = os.path.join(full, experiment_name, 'analyzed')
                if os.path.isdir(analyzed_dir):
                    for f in glob.glob(os.path.join(analyzed_dir, '*_all.csv')):
                        try:
                            df = pd.read_csv(f)
                            if len(df) > 0:
                                row = df.iloc[0].to_dict()
                                row['mouse_id'] = mouse_dir
                                rows.append(row)
                        except Exception:
                            pass
        
        if not rows:
            return None
        
        combined = pd.DataFrame(rows)
        if 'mouse_id' in combined.columns:
            cols = ['mouse_id'] + [c for c in combined.columns if c != 'mouse_id']
            combined = combined[cols]
        
        out_path = os.path.join(project_dir, f"indicator_{experiment_name}.csv")
        combined.to_csv(out_path, index=False)
        return combined
