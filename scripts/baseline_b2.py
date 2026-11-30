#!/usr/bin/env python3
"""
baseline_b2.py — dựng và chấm baseline B2 (VGGT + prior mét UniDepthV2) trên các scene đã chạy `eval`, KHÔNG ghi đè `evaluation/metrics.csv`.

Cần cho mỗi scene: kết quả B1 (`eval`) và `baselines/unidepth/depth.npz` (`scripts/unidepth_depth.py`, env riêng). Chấm B2 bằng đúng hàm của
`eval` (`_eval_variant`, cùng vùng đánh giá), thêm F@10 cm, sai số chiều dài bán tự động (Kabsch, bán kính 5 cm như `length_error.py`) và sai số
tỷ lệ so với quỹ đạo ARKit (|1/s − 1|, s = hệ số Umeyama bền mô hình → ARKit; chỉ để đánh giá). Tính cả B1 cho cột sai số tỷ lệ.
Held-out: chạy bổ sung sau lượt `eval` chính, không tham số nào được chỉnh theo kết quả (cần `--allow-heldout`).

    python scripts/baseline_b2.py --scenes 42445022 ... --out outputs/eval_results/b2_per_scene.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import pipeline  # noqa: E402,F401  (import torch trước cv2/open3d/pycolmap)

# isort: split
import length_error as le  # noqa: E402
import numpy as np  # noqa: E402

from pipeline.alignment.ar_metric import robust_trajectory_scale  # noqa: E402
from pipeline.alignment.stage import load_colmap_cameras  # noqa: E402
from pipeline.common import config as cfgmod  # noqa: E402
from pipeline.common import splits as sp  # noqa: E402
from pipeline.common.io import SceneLayout  # noqa: E402
from pipeline.eval import geometry as geo  # noqa: E402
from pipeline.eval import lengths as ln  # noqa: E402
from pipeline.eval import region as rg  # noqa: E402
from pipeline.eval import stage as ev  # noqa: E402
from pipeline.eval.b2 import build_b2  # noqa: E402
from pipeline.eval.variants import camera_centers, cloud_path  # noqa: E402

COLS = ["scene", "split", "acc_cm", "comp_cm", "chamfer_cm", "precision", "recall", "f_score", "f_10cm", "ate_rigid_cm", "ate_rigid_all_cm", "ate_sim3_cm",
        "len_n_test", "len_n_valid", "len_median_cm", "len_mae_cm", "len_pct_lt5cm", "scale_err_b2_pct", "scale_err_b1_pct", "s_b2", "s_b1", "n_views_prior"]


def scale_error_pct(layout: SceneLayout, variant: str, gt_cams) -> float:
    c = camera_centers(layout, variant, load_colmap_cameras)
    views = sorted(set(c) & set(gt_cams))
    s = robust_trajectory_scale(np.array([c[v] for v in views]), np.array([gt_cams[v] for v in views]))[0]
    return abs(1.0 / s - 1.0) * 100.0


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenes", nargs="+", required=True)
    ap.add_argument("--allow-heldout", action="store_true", help="lượt chạy bổ sung B2 trên held-out (người dùng duyệt)")
    ap.add_argument("--out", default=str(REPO / "outputs" / "eval_results" / "b2_per_scene.csv"))
    a = ap.parse_args(argv)
    cfg = cfgmod.load_config(REPO / "configs" / "default.yaml")
    splits = sp.load_splits(REPO / "data" / "splits.csv")
    allowed = (sp.SPLIT_TRAIN, sp.SPLIT_VAL) + ((sp.SPLIT_HELDOUT,) if a.allow_heldout else ())
    bad = [s for s in a.scenes if splits.get(s) not in allowed]
    if bad:
        print(f"[LỖI] scene bị chặn (held-out cần --allow-heldout): {bad}")
        return 1
    out = Path(a.out)
    rows = {}
    if out.is_file():
        with open(out, encoding="utf-8") as f:
            rows = {r["scene"]: r for r in csv.DictReader(f)}
    for s in a.scenes:
        base = SceneLayout(REPO / "data" / "scenes" / "arkitscenes" / s)
        st = build_b2(base, cfg, print)
        segs = ln.read_measurements(base.ground_truth / "measurements.csv")
        gt_cams = ev.gt_camera_centers(base)
        faro = geo.load_points(base.faro / "faro_scene_frame.ply")
        region = rg.build_region(base, cfg, gt_cams, faro, load_colmap_cameras)
        r = ev._eval_variant("B2", base, cfg, ln.test_segments(segs), gt_cams, faro, load_colmap_cameras, print, region, None)
        info = json.loads((base.logs / "align_B2.json").read_text(encoding="utf-8"))
        rot, t = np.array(info["R_gt_to_model"]), np.array(info["t_gt_to_model"])
        model = region.filter_model((geo.load_points(cloud_path(base, "B2")) - t) @ rot)[0]
        f10 = geo.evaluate_geometry(model, region.faro, region.box, float(cfg["eval"]["voxel_m"]), 0.10, float(cfg["eval"]["icp_max_dist_m"]))["icp"]["f_score"]
        len_rows = le.variant_rows(base, cfg, "B2", segs, gt_cams, 0.05, "kabsch", faro, "points")[0]
        by_id = {x["id"]: x for x in segs}
        test = [x for x in len_rows if not by_id[x["id"]]["anchor"]]
        m = ln.length_metrics(test)
        rows[s] = {"scene": s, "split": splits[s], **{k: r[k] for k in ("acc_cm", "comp_cm", "chamfer_cm", "precision", "recall", "f_score", "ate_rigid_cm", "ate_rigid_all_cm", "ate_sim3_cm")},
                   "f_10cm": f10, "len_n_test": len(test), "len_n_valid": m["n_valid"], "len_median_cm": m["median_cm"], "len_mae_cm": m["mae_cm"], "len_pct_lt5cm": m["pct_lt5cm"],
                   "scale_err_b2_pct": scale_error_pct(base, "B2", gt_cams), "scale_err_b1_pct": scale_error_pct(base, "B1", gt_cams),
                   "s_b2": st["s_b2_m_per_vggt_unit"], "s_b1": st["s_b1_m_per_vggt_unit"], "n_views_prior": st["n_views"]}
        with open(out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            w.writerows(rows.values())
        x = rows[s]
        print(f"{s}: F5 {x['f_score']:.3f}, F10 {f10:.3f}, Chamfer {x['chamfer_cm']:.1f}, sai số tỷ lệ B2 {x['scale_err_b2_pct']:.1f}% (B1 {x['scale_err_b1_pct']:.1f}%), "
              f"đoạn {x['len_n_valid']}/{x['len_n_test']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
