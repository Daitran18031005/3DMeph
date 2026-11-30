#!/usr/bin/env python3
"""
unidepth_depth.py — độ sâu mét của UniDepthV2 cho các keyframe (prior mét của baseline B2, ĐC §20 Hình 26).

CHẠY BẰNG ENV RIÊNG (UniDepth cần numpy ≥ 2, không cài vào `3d_metric`), không import `pipeline`:

    <b2>/env/python.exe scripts/unidepth_depth.py --repo <b2>/UniDepth --weights <b2>/weights/vitl14 --scene-dir data/scenes/arkitscenes/<id>

Vào: `frames/keyframes/NNNN.jpg`, `metadata/camera.json` (intrinsics ảnh đã xoay đứng, trung vị các keyframe; truyền cho mô hình).
Ra: `baselines/unidepth/depth.npz` (`views`, `depth` N×h×w float16, mét, z trong hệ camera) và `depth_result.json`.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import types
from pathlib import Path

import numpy as np


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="thư mục mã nguồn UniDepth")
    ap.add_argument("--weights", required=True, help="thư mục config.json + model.safetensors")
    ap.add_argument("--scene-dir", required=True, nargs="+")
    ap.add_argument("--no-intrinsics", action="store_true", help="để mô hình tự ước lượng camera (video tự thu: camera.json chỉ là f đoán từ 26 mm)")
    a = ap.parse_args(argv)
    sys.path.insert(0, a.repo)
    sys.modules["wandb"] = types.ModuleType("wandb")           # UniDepth import wandb chỉ để ghi log huấn luyện; không cài
    import torch
    from PIL import Image
    from unidepth.models import UniDepthV2
    from unidepth.utils.camera import Pinhole

    t0 = time.time()
    model = UniDepthV2.from_pretrained(a.weights).to("cuda").eval()
    print(f"[unidepth] nạp mô hình {time.time() - t0:.1f} s", flush=True)
    for scene in map(Path, a.scene_dir):
        cam = json.loads((scene / "metadata" / "camera.json").read_text(encoding="utf-8"))
        k = torch.tensor([[cam["fx"], 0.0, cam["cx"]], [0.0, cam["fy"], cam["cy"]], [0.0, 0.0, 1.0]], dtype=torch.float32)
        files = sorted((scene / "frames" / "keyframes").glob("*.jpg"))
        assert files, f"không có keyframe ở {scene}"
        torch.cuda.reset_peak_memory_stats()
        ts, depths, focals = time.time(), [], []
        for f in files:
            img = np.array(Image.open(f).convert("RGB"))
            assert img.shape[:2] == (cam["h"], cam["w"]), f"{f.name}: {img.shape[:2]} khác camera.json {(cam['h'], cam['w'])}"
            with torch.no_grad():
                pred = model.infer(torch.from_numpy(img).permute(2, 0, 1), None if a.no_intrinsics else Pinhole(K=k[None].clone()))
            d = pred["depth"][0, 0].float().cpu().numpy()
            assert d.shape == img.shape[:2], d.shape
            depths.append(d.astype(np.float16))
            focals.append(float(pred["intrinsics"].reshape(-1, 3, 3)[0, 0, 0]))
        out = scene / "baselines" / "unidepth"
        out.mkdir(parents=True, exist_ok=True)
        depth = np.stack(depths)
        np.savez_compressed(out / "depth.npz", views=np.array([int(f.stem) for f in files]), depth=depth)
        stats = {"n_views": len(files), "seconds": round(time.time() - ts, 1), "peak_vram_mib": round(torch.cuda.max_memory_allocated() / 2**20, 1),
                 "depth_median_m": float(np.median(depth.astype(np.float32))), "weights": Path(a.weights).name,
                 "intrinsics": "mô hình tự ước lượng" if a.no_intrinsics else "camera.json", "fx_median": round(float(np.median(focals)), 1)}
        (out / "depth_result.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
        print(f"[unidepth] {scene.name}: {stats}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
