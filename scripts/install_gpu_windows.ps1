$ErrorActionPreference = "Stop"

Write-Host "BehaviorApp GPU runtime installer"

if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
    throw "NVIDIA driver was not detected. Install the NVIDIA driver first."
}

nvidia-smi

python -m pip install --upgrade --force-reinstall "cupy-cuda12x"

python -c "import cupy as cp; assert cp.cuda.runtime.getDeviceCount() > 0, 'CUDA runtime unavailable'; print(cp.__version__, cp.cuda.runtime.getDeviceProperties(0)['name'])"

Write-Host "GPU runtime is ready. Start BehaviorApp and inspect /api/v1/analysis-batches/capabilities."
