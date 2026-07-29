"""行为学范式能力注册表。

界面、REST、SDK 和 Agent 都从同一个注册表发现能力，避免各端分别硬编码范式。
"""

from backend.app.paradigms.registry import (
    PARADIGM_REGISTRY,
    get_paradigm_definition,
    list_paradigm_definitions,
)

__all__ = [
    "PARADIGM_REGISTRY",
    "get_paradigm_definition",
    "list_paradigm_definitions",
]
