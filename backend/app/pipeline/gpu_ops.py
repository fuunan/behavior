"""CUDA 像素级前景分割；轮廓与连续性逻辑仍复用 CPU 实现。"""
from __future__ import annotations

import numpy as np


def torch_cuda_status() -> tuple[bool, dict]:
    torch_info = {}
    try:
        import torch

        available = bool(torch.cuda.is_available())
        torch_info = {
            "torch_version": torch.__version__,
            "torch_cuda_version": torch.version.cuda,
            "device_count": torch.cuda.device_count() if available else 0,
            "device_name": (
                torch.cuda.get_device_name(0) if available else None
            ),
        }
        if available:
            torch_info["backend"] = "torch"
            return True, torch_info
    except Exception as error:
        torch_error = str(error)
    try:
        import cupy as cp

        count = int(cp.cuda.runtime.getDeviceCount())
        if count:
            device = cp.cuda.Device(0)
            props = cp.cuda.runtime.getDeviceProperties(0)
            name = props["name"].decode(errors="replace")
            return True, {
                "backend": "cupy",
                "cupy_version": cp.__version__,
                "device_count": count,
                "device_name": name,
                "compute_capability": f"{device.compute_capability[0]}.{device.compute_capability[1]}",
            }
        return False, {
            "backend": "cupy",
            "device_count": 0,
            "torch_info": torch_info,
        }
    except Exception as cupy_error:
        return False, {
            "torch_info": torch_info,
            "cupy_error": str(cupy_error),
        }


class CudaForegroundProcessor:
    """在 CUDA 上执行差分、灰度转换和阈值化。"""

    def __init__(self, background: np.ndarray, method: str, threshold: int):
        import importlib.util

        self.backend = "torch"
        if importlib.util.find_spec("torch"):
            import torch
            if torch.cuda.is_available():
                self.xp = torch
                self.device = torch.device("cuda:0")
            else:
                self.backend = "cupy"
        else:
            self.backend = "cupy"
        if self.backend == "cupy":
            import cupy as cp
            if int(cp.cuda.runtime.getDeviceCount()) <= 0:
                raise RuntimeError("CUDA runtime 不可用")
            self.xp = cp
            self.device = cp.cuda.Device(0)
        self.method = method
        self.threshold = float(threshold)
        if self.backend == "torch":
            self.background = self.xp.as_tensor(
                np.ascontiguousarray(background),
                device=self.device,
                dtype=self.xp.float32,
            )
            self.weights = self.xp.tensor(
                [0.114, 0.587, 0.299],
                device=self.device,
                dtype=self.xp.float32,
            )
        else:
            self.background = self.xp.asarray(background, dtype=self.xp.float32)
            self.weights = self.xp.asarray([0.114, 0.587, 0.299], dtype=self.xp.float32)

    def foreground(self, frame: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        gray, binary = self.foreground_batch([frame])
        return gray[0], binary[0]

    def foreground_batch(
        self, frames: list[np.ndarray]
    ) -> tuple[np.ndarray, np.ndarray]:
        if not frames:
            return np.empty((0,)), np.empty((0,))
        if self.backend == "torch":
            current = self.xp.as_tensor(
                np.ascontiguousarray(np.stack(frames, axis=0)),
                device=self.device,
                dtype=self.xp.float32,
            )
        else:
            current = self.xp.asarray(
                np.ascontiguousarray(np.stack(frames, axis=0)),
                dtype=self.xp.float32,
            )
        if self.method == "bright_percentile":
            if self.backend == "torch":
                gray = self.xp.round((current * self.weights).sum(dim=3))
                difference = self.xp.clamp(self.background - gray, min=0, max=255)
            else:
                gray = self.xp.rint((current * self.weights).sum(axis=3))
                difference = self.xp.clip(self.background - gray, 0, 255)
        else:
            difference_color = self.xp.abs(self.background - current)
            if self.backend == "torch":
                difference = self.xp.round(
                    (difference_color * self.weights).sum(dim=3)
                ).clamp_(0, 255)
            else:
                difference = self.xp.clip(
                    self.xp.rint((difference_color * self.weights).sum(axis=3)),
                    0, 255,
                )
        binary = (difference > self.threshold).astype(self.xp.uint8) * 255
        # 轮廓合并仍依赖 OpenCV；一次性下载灰度差分图和二值图。
        if self.backend == "torch":
            return difference.to(self.xp.uint8).cpu().numpy(), binary.cpu().numpy()
        return self.xp.asnumpy(difference.astype(self.xp.uint8)), self.xp.asnumpy(binary)
