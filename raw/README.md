# BehaviorApp Raw 素材区

此目录随整个 BehaviorApp 项目一起移动，用于保存不可变的原始录像。

```text
raw/
├── originals/
│   ├── legacy-import/          # 从旧 E 盘 raw 迁移的原目录结构
│   └── YYYY/MM/<batch-id>/     # 此后通过界面上传的批次与原相对路径
└── trash/                      # 没有任何派生或实验引用的可恢复删除素材
```

数据库在 `raw_recordings.storage_key` 中只保存相对此目录的路径。原片与实验之间的
关系固定为：

`RawRecording → PreprocessOutput → AssetAssignment/ObservationUnit → 小鼠实验记录`

不要在资源管理器中重命名、覆盖或删除 `originals/` 下的视频。显示名称、标签、
采集说明和自动分配规则应在 BehaviorApp 的 Raw 素材库界面中维护。
