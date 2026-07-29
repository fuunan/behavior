# Checklist: v2.0.2 Pipeline 端到端实测

## 输出文件验证
- [x] `data/files/experiments/{id}/` 目录存在
- [x] 分割后生成 4 个 `.mp4` 子视频文件
- [x] 追踪后生成 4 个 tracking CSV 文件
- [x] 追踪后生成 4 个 `background.png` 文件
- [x] `data/files/experiments/{id}/analyzed/indicator.csv` 存在
- [x] indicator.csv 含 `total_dist` 列
- [x] indicator.csv 含 `center_time` 列
- [x] indicator.csv 含 `velocity` 列
- [x] 至少 1 行分析结果数据 (4行)
- [x] 脚本输出所有步骤的状态日志
