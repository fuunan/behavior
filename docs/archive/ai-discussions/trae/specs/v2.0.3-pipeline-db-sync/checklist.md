# Checklist: v2.0.3

## 数据库同步
- [x] Split 后 OF 项目 mice 表有 4 条记录
- [x] Split 后 NOR 项目 mice 表有 4 条记录
- [x] Split 后 EPM 项目 mice 表有 4 条记录
- [x] Split 后 3CT 项目 mice 表有 9 条记录

## OF 旷场
- [x] 分割成功 → 4 象限 (147s)
- [x] 追踪成功 → 4 CSV (187s)
- [x] 分析成功 → total_dist/center_time 有值

## NOR 新物体识别
- [x] 分割成功 (100s)
- [x] 追踪成功 (164s)
- [x] 分析成功 → indicator.csv 存在
- [⚠️] DI/PI=0 — 需要标定 roi_config（old_object/new_object 圈）

## EPM 十字高架
- [x] 分割成功 (100s)
- [x] 追踪成功 (159s)
- [x] 分析成功 → indicator.csv 存在
- [⚠️] open/close=0 — 需要标定 roi_config（开臂/闭臂矩形）

## 3CT 三箱社交
- [x] 3 个视频分割成功 (289s)
- [x] 追踪成功 → 9 mice (373s)
- [x] 分析成功 → indicator.csv 存在
- [⚠️] phase指标=0 — 需要标定 roi_config（腔室矩形）

## 前端可见
- [x] 浏览器中能看到小鼠列表 (21只: OF×4, NOR×4, EPM×4, 3CT×9)
- [x] 浏览器中能看到分析结果 (各范式 experiment 有 indicator.csv)
