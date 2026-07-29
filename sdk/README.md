# BehaviorApp Python SDK v2.0.0

## 快速开始

```python
from sdk import BehaviorAppClient

# 连接服务
client = BehaviorAppClient("http://localhost:8000")

# 注册新组织
client.register("admin@lab.org", "password123", "管理员")

# 创建项目
project = client.projects.create("旷场实验-2026Q3")

# 添加小鼠
mouse = client.projects.mice.create(
    project_id=project["id"],
    mouse_id="001",
    genotype="WT",
    sex="M",
)

# 列出小鼠
mice = client.projects.mice.list_all(project["id"], genotype="WT")
```
