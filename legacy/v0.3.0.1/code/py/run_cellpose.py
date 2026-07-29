import os
import gc
import torch
import numpy as np
from cellpose import models
from skimage import io
from tqdm import tqdm
import glob

print(f"PyTorch CUDA: {torch.cuda.is_available()}")
print(f"GPU device: {torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'None'}")

files_s = glob.glob("/dssg/home/acct-bpna753/swang1020/cellpose/labeling2/*channel2.tif")
save_path = "/dssg/home/acct-bpna753/swang1020/cellpose/output"
os.makedirs(save_path, exist_ok=True)

print("找到的文件数:", len(files_s))

model = models.CellposeModel(
    gpu=True,
    pretrained_model="/dssg/home/acct-bpna753/swang1020/models/PV_model"
)

for file_tmp in tqdm(files_s):
    print(f"\n处理文件: {file_tmp}")
    img = io.imread(file_tmp)
    print("图像 shape:", img.shape, "dtype:", img.dtype)

    print("准备调用 model.eval ...")

    img = io.imread(file_tmp)
    masks, flows, styles = model.eval(  
        img,
        diameter=15,
        channels=[0, 0],
        flow_threshold=0.6,
        cellprob_threshold=0.2,
        # tile=True,
        batch_size=1
        # min_size=30
    )

    print("生成的 masks shape:", masks.shape, "dtype:", masks.dtype)

    mask_save_path = os.path.join(
        save_path,
        os.path.basename(file_tmp).replace('.tif', '_mask_train.tif')
    )
    io.imsave(mask_save_path, masks.astype(np.uint16))

    del img, masks, flows, styles
    gc.collect()
    torch.cuda.empty_cache()

print("处理完成！")
