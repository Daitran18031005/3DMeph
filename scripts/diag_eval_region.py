"""Chẩn đoán vùng đánh giá `visible_gt` (chỉ đọc): vì sao điểm mô hình đúng vẫn bị tính xa ground truth, và chỉ số đổi thế nào nếu bỏ giới hạn xa.

    python scripts/diag_eval_region.py replica/room_0 arkitscenes/45662981 ...

KHÔNG đổi `configs/default.yaml`, không ghi vào thư mục scene, không thay số đã công bố. Phương án so sánh chỉ đổi cận xa của
`eval.region.z_range_m` (4,5 m → 1000 m) trong bộ nhớ. Scene held-out: chỉ đếm độ phủ, không tính chỉ số theo phương án khác.
Ra: `outputs/eval_results/diag_region_coverage.csv`, `diag_region_metrics.csv`.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import pipeline  # noqa: E402,F401  (torch trước open3d/pycolmap)

# isort: split
import numpy as np  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from pipeline.alignment.stage import load_colmap_cameras  # noqa: E402
from pipeline.common import config as cfgmod  # noqa: E402
from pipeline.common import splits as sp  # noqa: E402
from pipeline.common.io import SceneLayout  # noqa: E402
from pipeline.common.visibility import point_visibility  # noqa: E402
from pipeline.eval import geometry as geo  # noqa: E402
from pipeline.eval import region as rg  # noqa: E402
from pipeline.eval.stage import gt_camera_centers  # noqa: E402
from pipeline.eval.variants import cloud_path  # noqa: E402

FAR = 1000.0
VARIANTS = ["B0", "B1", "B3", "proposed", "abl_gate", "refined_struct", "refined_all"]
KEYS = ("acc_cm", "comp_cm", "chamfer_cm", "precision", "recall", "f_score")


def reasons(vis_far: np.ndarray, vis_far_nomargin: np.ndarray) -> dict[str, int]:
    """Điểm GT bị vùng hiện tại loại: thấy được khi bỏ cận xa → 'quá xa'; chỉ thấy khi bỏ thêm lề ảnh → 'mép ảnh'; còn lại → 'bị che hoặc ngoài ảnh'."""
    far = int(vis_far.sum())
    edge = int((~vis_far & vis_far_nomargin).sum())
    return {"too_far": far, "image_edge": edge, "occluded_or_outside": int(len(vis_far)) - far - edge}


def full_gt(lay: SceneLayout) -> np.ndarray:
    p = lay.ground_truth / "gt_points.ply"
    return geo.load_points(p if p.is_file() else lay.faro / "faro_scene_frame.ply")


def aligned(lay: SceneLayout, variant: str) -> np.ndarray | None:
    log = lay.logs / f"align_{variant}.json"
    if variant in ("abl_gate", "refined_struct", "refined_all") and not cloud_path(lay, variant).is_file():
        return None
    if not log.is_file() or not cloud_path(lay, variant).is_file():
        return None
    info = json.loads(log.read_text(encoding="utf-8"))
    return (geo.load_points(cloud_path(lay, variant)) - np.array(info["t_gt_to_model"])) @ np.array(info["R_gt_to_model"])


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenes", nargs="+", metavar="DATASET/SCENE")
    a = ap.parse_args(argv)
    cfg = cfgmod.load_config(REPO / "configs" / "default.yaml")
    cfg_far = copy.deepcopy(cfg)
    cfg_far["eval"]["region"]["z_range_m"] = [float(cfgmod.require(cfg, "eval.region.z_range_m")[0]), FAR]
    splits = sp.load_splits(REPO / "data" / "splits.csv")
    cover, metrics = [], []
    rng = np.random.default_rng(0)
    for key in a.scenes:
        dataset, sid = key.split("/")
        lay = SceneLayout(REPO / "data" / "scenes" / dataset / sid)
        heldout = dataset == "arkitscenes" and splits.get(sid) == sp.SPLIT_HELDOUT
        gt = full_gt(lay)
        cams = gt_camera_centers(lay)
        now = rg.build_region(lay, cfg, cams, gt, load_colmap_cameras)
        far = rg.build_region(lay, cfg_far, cams, gt, load_colmap_cameras)

        # điểm đề xuất bị phạt oan: cách GT trong vùng > 10 cm nhưng cách toàn bộ GT ≤ 5 cm
        q = aligned(lay, "proposed")
        q = q[rng.choice(len(q), min(len(q), 100_000), replace=False)]
        d_now = cKDTree(now.faro).query(q)[0]
        d_full, nn = cKDTree(gt).query(q)
        bad = (d_now > 0.10) & (d_full <= 0.05)
        row = {"scene": key, "gt_kept_now": now.gt_kept_frac, "gt_kept_no_far": far.gt_kept_frac, "model_gt10_now": float((d_now > 0.10).mean()),
               "model_gt10_full": float((d_full > 0.10).mean()), "model_gt10_no_far": float((cKDTree(far.faro).query(q)[0] > 0.10).mean()),
               "penalized_frac": float(bad.mean())}
        if bad.any():
            pts = gt[np.unique(nn[bad])]
            # che khuất phải tính trên TOÀN BỘ GT, nên gọi trên cả đám rồi lấy chỉ số cần xét
            idx = np.unique(nn[bad])
            v_far = point_visibility(gt, now.cams, now.size, now.margin, (now.z_range[0], FAR), occl=now.occl, with_spread=False)[0][idx] > 0
            v_edge = point_visibility(gt, now.cams, now.size, 0, (now.z_range[0], FAR), occl=now.occl, with_spread=False)[0][idx] > 0
            r = reasons(v_far, v_edge)
            row.update({f"why_{k}": v / len(pts) for k, v in r.items()})
        cover.append(row)
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()}, flush=True)
        if heldout:
            continue
        for v in VARIANTS:
            m = aligned(lay, v)
            if m is None:
                continue
            for name, region in (("hien_tai", now), ("bo_can_xa", far)):
                g = geo.evaluate_geometry(m, region.faro, region.box, float(cfgmod.require(cfg, "eval.voxel_m")), float(cfgmod.require(cfg, "eval.delta_m")),
                                          float(cfgmod.require(cfg, "eval.icp_max_dist_m")))["icp"]
                metrics.append({"scene": key, "variant": v, "region": name, **{k: g[k] for k in KEYS}})
            saved = next((x for x in csv.DictReader((lay.evaluation / "metrics.csv").open(encoding="utf-8")) if x["variant"] == v), None)
            cur = metrics[-2]
            if saved and abs(float(saved["acc_cm"]) - cur["acc_cm"]) > 0.05:
                print(f"  CẢNH BÁO {key} {v}: vùng hiện tại cho Acc {cur['acc_cm']:.3f}, metrics.csv {float(saved['acc_cm']):.3f}", flush=True)
            cur_far = metrics[-1]
            print(f"  {v}: Acc {cur['acc_cm']:.2f}→{cur_far['acc_cm']:.2f}  Chamfer {cur['chamfer_cm']:.2f}→{cur_far['chamfer_cm']:.2f}  "
                  f"F {cur['f_score']:.3f}→{cur_far['f_score']:.3f}", flush=True)
    for name, rows in (("diag_region_coverage.csv", cover), ("diag_region_metrics.csv", metrics)):
        if rows:
            cols = list(dict.fromkeys(k for r in rows for k in r))
            with open(REPO / "outputs" / "eval_results" / name, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                w.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
