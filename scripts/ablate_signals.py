#!/usr/bin/env python3
"""
ablate_signals.py — Ablation 1 mở rộng: bỏ LẦN LƯỢT từng tín hiệu trong sáu tín hiệu của (19) (đặt thừa số đó bằng 1), giữ nguyên mọi tham số khác.

Mỗi lượt chạy `fuse` → `gate` vào thư mục biến thể tạm `proposed/variants/ablsig_tmp/` (xoá sau khi chấm), chấm bằng `_eval_variant` cùng vùng
đánh giá với `eval`. Không ghi đè `proposed/`. Chỉ chạy trên scene Validation (không so sánh nội bộ trên held-out). Chạy tiếp được: bỏ qua dòng đã có.
Dòng `none` (không bỏ gì) dùng để kiểm: phải trùng hàng `proposed` trong `evaluation/metrics.csv` của scene.

    python scripts/ablate_signals.py --out outputs/eval_results/ablation_signals.csv
"""

from __future__ import annotations

import argparse
import copy
import csv
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import pipeline  # noqa: E402,F401  (import torch trước cv2/open3d/pycolmap)

# isort: split
import numpy as np  # noqa: E402

from pipeline.alignment.stage import load_colmap_cameras  # noqa: E402
from pipeline.common import config as cfgmod  # noqa: E402
from pipeline.common import splits as sp  # noqa: E402
from pipeline.common.io import SceneLayout  # noqa: E402
from pipeline.eval import geometry as geo  # noqa: E402
from pipeline.eval import lengths as ln  # noqa: E402
from pipeline.eval import region as rg  # noqa: E402
from pipeline.eval import stage as ev  # noqa: E402
from pipeline.eval.variants import VariantLayout  # noqa: E402
from pipeline.fusion import stage as fs  # noqa: E402
from pipeline.plane_gate.stage import run_gate  # noqa: E402

SCENES = ["42445022", "42897566", "42897599", "42898849", "45662981"]
SIGNALS = ["c_model", "e_reproj", "sigma_depth", "q_blur", "q_texture", "q_exposure"]     # đúng thứ tự tham số của weights_from_signals
NEUTRAL = {"e_reproj": 0.0, "sigma_depth": 0.0}                                            # f(0) = 1; các tín hiệu còn lại: 1
METRICS = ["acc_cm", "comp_cm", "chamfer_cm", "precision", "recall", "f_score"]
ORIGINAL = fs.weights_from_signals


def drop_signal(name: str):
    """Bản `weights_from_signals` với một thừa số bị đặt bằng 1 (giữ nguyên NaN và tập cặp (i, k) hợp lệ)."""
    def wrapped(*args, **kw):
        args = list(args)
        if name != "none":
            i = SIGNALS.index(name)
            x = np.asarray(args[i], dtype=np.float64)
            args[i] = np.where(np.isfinite(x), NEUTRAL.get(name, 1.0), x)
        return ORIGINAL(*args, **kw)
    return wrapped


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenes", nargs="+", default=SCENES)
    ap.add_argument("--signals", nargs="+", default=SIGNALS, choices=["none", *SIGNALS])
    ap.add_argument("--out", default=str(REPO / "outputs" / "eval_results" / "ablation_signals.csv"))
    a = ap.parse_args(argv)
    splits = sp.load_splits(REPO / "data" / "splits.csv")
    bad = [s for s in a.scenes if splits.get(s) != sp.SPLIT_VAL]
    if bad:
        print(f"[LỖI] chỉ chạy trên Validation: {bad}")
        return 1
    cfg = cfgmod.load_config(REPO / "configs" / "default.yaml")
    out = Path(a.out)
    done = set()
    if out.is_file():
        with open(out, encoding="utf-8") as f:
            done = {(r["scene"], r["dropped"]) for r in csv.DictReader(f)}
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=["scene", "dropped", *METRICS]).writeheader()
    for s in a.scenes:
        todo = [x for x in a.signals if (s, x) not in done]
        if not todo:
            continue
        base = SceneLayout(REPO / "data" / "scenes" / "arkitscenes" / s)
        segs = ln.test_segments(ln.read_measurements(base.ground_truth / "measurements.csv"))
        gt_cams = ev.gt_camera_centers(base)
        faro = geo.load_points(base.faro / "faro_scene_frame.ply")
        region = rg.build_region(base, cfg, gt_cams, faro, load_colmap_cameras)
        for name in todo:
            lay = VariantLayout(base.root, "ablsig_tmp")
            fs.weights_from_signals = drop_signal(name)
            try:
                fs.run_fuse(lay, copy.deepcopy(cfg), lambda m: None)
                run_gate(lay, cfg, lambda m: None)
                ev.cloud_path = lambda layout, n, _p=lay.plane_refinement / "refined_points.ply": _p     # chấm đúng đám điểm của lượt này
                r = ev._eval_variant("sweep", lay, cfg, segs, gt_cams, faro, load_colmap_cameras, lambda m: None, region, None)
            finally:
                fs.weights_from_signals = ORIGINAL
            with open(out, "a", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=["scene", "dropped", *METRICS]).writerow({"scene": s, "dropped": name, **{k: r[k] for k in METRICS}})
            shutil.rmtree(base.proposed / "variants" / "ablsig_tmp", ignore_errors=True)
            shutil.rmtree(base.evaluation / "variants" / "ablsig_tmp", ignore_errors=True)
            print(f"{s} bỏ {name}: Acc {r['acc_cm']:.3f}, Comp {r['comp_cm']:.3f}, Chamfer {r['chamfer_cm']:.3f}, F {r['f_score']:.4f}", flush=True)
    print(f"xong: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
