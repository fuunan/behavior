"""验证 BehaviorApp GPU 运行时和核心差分结果。"""
import cv2
import numpy as np

from backend.app.pipeline.gpu_ops import CudaForegroundProcessor, torch_cuda_status


available, info = torch_cuda_status()
print({"cuda_available": available, **info})
if not available:
    raise SystemExit(2)

rng = np.random.default_rng(20260726)
background = rng.integers(0, 256, size=(480, 640, 3), dtype=np.uint8)
frame = rng.integers(0, 256, size=(480, 640, 3), dtype=np.uint8)
processor = CudaForegroundProcessor(background, "mean", 50)
gpu_gray, gpu_binary = processor.foreground(frame)

cpu_gray = cv2.cvtColor(cv2.absdiff(background, frame), cv2.COLOR_BGR2GRAY)
_, cpu_binary = cv2.threshold(cpu_gray, 50, 255, cv2.THRESH_BINARY)

gray_error = np.abs(gpu_gray.astype(np.int16) - cpu_gray.astype(np.int16))
binary_match = float(np.mean(gpu_binary == cpu_binary))
print({
    "max_gray_error": int(gray_error.max()),
    "p99_gray_error": float(np.percentile(gray_error, 99)),
    "binary_match_ratio": binary_match,
})
if np.percentile(gray_error, 99) > 1 or binary_match < 0.995:
    raise SystemExit("CPU/GPU foreground results differ beyond tolerance")

