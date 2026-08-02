"""PipelineRunner — 按步骤列表调度工具执行"""
import logging
import time
from dataclasses import dataclass, field
from backend.app.tools import PipelineContext, get_tool

logger = logging.getLogger(__name__)


@dataclass
class StepResult:
    order: int
    step_type: str
    tool_name: str
    status: str  # "pending" | "running" | "done" | "error" | "waiting_input"
    duration_sec: float = 0
    error: str = ""
    output: dict = field(default_factory=dict)


class PipelineRunner:
    def __init__(self, steps: list[dict], db, store, experiment_id: int, project_id: int = 0):
        self.steps = sorted(steps, key=lambda s: s.get("order", 0))
        self.db = db
        self.store = store
        self.ctx = PipelineContext(experiment_id=experiment_id, project_id=project_id)
        self.results: list[StepResult] = []
        self._current_step_idx = 0
        self._paused = False

    @property
    def current_step(self):
        if self._current_step_idx < len(self.steps):
            return self.steps[self._current_step_idx]
        return None

    @property
    def is_done(self):
        return self._current_step_idx >= len(self.steps)

    @property
    def is_paused(self):
        return self._paused

    def progress(self):
        return {
            "current": self._current_step_idx,
            "total": len(self.steps),
            "current_step": self.current_step,
            "results": [
                {"order": r.order, "type": r.step_type, "tool": r.tool_name,
                 "status": r.status, "duration_sec": r.duration_sec, "error": r.error}
                for r in self.results
            ],
        }

    async def run_next(self, user_input: dict = None):
        """执行下一个步骤。如果步骤需要用户输入且未提供，暂停。"""
        if self.is_done:
            return None

        step = self.steps[self._current_step_idx]
        step_type = step["type"]
        tool_name = step["tool"]
        params = step.get("params", {})

        # 合并用户输入
        if user_input:
            params.update(user_input)

        result = StepResult(order=step["order"], step_type=step_type, tool_name=tool_name, status="running")
        self.results.append(result)
        t0 = time.time()

        try:
            try:
                tool_cls = get_tool(step_type, tool_name)
            except KeyError:
                result.status = "error"
                result.error = f"UNKNOWN_TOOL:{step_type}/{tool_name}"
                self._paused = True
                return result
            tool = tool_cls(self.db, self.store)

            # Check if tool needs user input
            needs_input = getattr(tool, "needs_user_input", False)
            if needs_input and not user_input:
                result.status = "waiting_input"
                self._paused = True
                return result

            self.ctx = await tool.execute(self.ctx, params)
            result.status = "done"
        except Exception:
            result.status = "error"
            result.error = "TOOL_EXECUTION_FAILED"
            logger.exception("pipeline tool failed: type=%s tool=%s", step_type, tool_name)
            self._paused = True
            return result

        result.duration_sec = time.time() - t0
        self._current_step_idx += 1
        self._paused = False
        return result

    async def run_all(self):
        """一键运行全部步骤（跳过需要用户输入的步骤）"""
        while not self.is_done:
            await self.run_next()
            if self.is_paused:
                break
        return self.results

    def get_context(self):
        return self.ctx._data

    def resume(self, user_input: dict = None):
        """用户提供输入后继续"""
        self._paused = False
        if user_input:
            self.ctx.set("_user_mouse_map", user_input.get("mouse_map"))
        return self.run_next()
