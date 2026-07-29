# BehaviorApp GPU 部署策略 v0.1

## 结论

GPU 不是当前单机版的强制依赖。默认部署应保持 CPU 可运行，GPU 作为可选计算后端。这样没有 NVIDIA 显卡、驱动不匹配或视频编码器不支持时，软件仍能完成预处理、追踪和人工复核。

当前项目使用的 `opencv-python` 是 CPU 发行包，`cv2.cuda.getCudaEnabledDeviceCount()` 在没有 CUDA-enabled OpenCV 时会返回 0。仅安装 CUDA Toolkit 不会自动让这个 Python 包获得 CUDA 能力。

## 三种部署档位

### CPU 单机版（默认）

- 不需要安装 CUDA Toolkit；
- 使用 `compute_backend=auto`；
- 自动选择 `cpu_opencv`；
- 适用于研究人员本地独立使用和标准验收环境。

### GPU 本机版

需要同时满足：

1. 安装与显卡匹配的 NVIDIA 驱动；
2. 安装经过 CUDA 编译的追踪运行时；
3. 设置 `GPU_WORKER_ENABLED=true`；
4. 设置 `COMPUTE_BACKEND=auto` 或 `cuda_opencv`；
5. 通过 `/api/v1/analysis-batches/capabilities` 验证 `cuda_available=true`。

`cuda_opencv` 是严格模式：探测不到 GPU Worker 时任务会失败并给出明确原因，不会静默回退。`auto` 才允许回退 CPU。

### 服务器 GPU Worker

API、数据库和 GPU Worker 应拆分部署。API 不直接依赖 CUDA，GPU Worker 使用独立镜像和 NVIDIA Container Toolkit：

下面是目标部署形态示意，`Dockerfile.gpu-worker` 需在选定 CUDA 追踪运行时后单独固化，当前仓库尚未把它作为默认镜像：

```yaml
services:
  gpu-worker:
    build:
      context: ../..
      dockerfile: deploy/server/Dockerfile.gpu-worker
    environment:
      COMPUTE_BACKEND: cuda_opencv
      GPU_WORKER_ENABLED: "true"
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
```

正式 GPU 镜像必须固定 NVIDIA 驱动、CUDA runtime、追踪库和算法版本，并在发布前保存 CPU/GPU 一致性基准结果。不能让普通 API 镜像因为缺少 CUDA 而无法启动。

## 可观测性要求

每条 `AnalysisJob` 保存：

- requested backend；
- actual backend；
- GPU/设备信息；
- fallback reason；
- 算法版本与参数快照。

部署后应先调用能力探测接口，再允许用户选择 GPU 模式。当前本机探测结果为 OpenCV CUDA 设备数 `0`，因此暂时不应启用 `cuda_opencv`。
## GPU runtime update

The current Windows GPU path uses `cupy-cuda12x` for CUDA pixel operations. The
standard `opencv-python` wheel remains CPU-only; contour extraction and tracking
continuity intentionally stay on the CPU to preserve the validated algorithm.
On the current RTX 4060 Ti, CuPy detects one CUDA device and the CPU/GPU
foreground comparison passes the configured tolerance.
