"""Sai số theo lớp ngữ nghĩa (tường, sàn, trần, cửa/cột, vật thể) trên Replica, đọc lại đầu ra đã có (không chạy pipeline).

    python scripts/replica_class_errors.py            # 8 scene test, ghi outputs/eval_results/replica_class_errors.csv

Giao thức: docs/evidence/m6_report_v2/PLAN.md mục A.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import pipeline  # noqa: E402,F401

# isort: split
import numpy as np  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from pipeline.alignment.stage import load_colmap_cameras  # noqa: E402
from pipeline.common import config as cfgmod  # noqa: E402
from pipeline.common.io import SceneLayout, read_json  # noqa: E402
from pipeline.eval import geometry as geo  # noqa: E402
from pipeline.eval import region as rg  # noqa: E402
from pipeline.eval import stage as ev  # noqa: E402
from pipeline.eval.plane_gt import load_plane_gt, root_ids  # noqa: E402
from pipeline.eval.variants import cloud_path  # noqa: E402

SCENES = ["room_0", "room_1", "room_2", "office_0", "office_1", "office_2", "office_3", "office_4"]
VARIANTS = ["B3", "proposed", "refined_struct", "refined_all", "abl_gate"]
GROUPS = ["wall", "floor", "ceiling", "opening_column", "object"]
OPENING = {"door", "window", "blinds", "pillar", "beam"}
N_SAMPLES = 2_000_000          # cùng số mẫu và seed với load_plane_gt


def group_of(name: str) -> int:
    """Lớp Replica → chỉ số nhóm; -1 = bỏ (không nhãn)."""
    if name in ("undefined", "", None):
        return -1
    if name in ("wall", "floor", "ceiling"):
        return GROUPS.index(name)
    return GROUPS.index("opening_column" if name in OPENING else "object")


def triangle_groups(raw: Path, n_tri: int) -> np.ndarray:
    """Nhóm của từng tam giác từ semantic.bin/json (cùng quy ước xếp mặt như preseg; semantic có thể không phủ hết mặt)."""
    meta = json.loads((raw / "semantic.json").read_text(encoding="utf-8"))["segmentation"]
    ids = np.fromfile(raw / "semantic.bin", dtype=np.uint64).astype(np.int64)
    nq = n_tri // 2
    if sum(s["numPrimitives"] for s in meta) != len(ids) or ids.max() >= nq:
        raise ValueError(f"{raw}: semantic không khớp mesh")
    roots = root_ids(meta)
    by_id = {s["id"]: s for s in meta}
    quad = np.full(nq, -1, dtype=np.int64)
    off = 0
    for s in meta:
        quad[ids[off:off + s["numPrimitives"]]] = group_of(by_id[roots[s["id"]]]["class"])
        off += s["numPrimitives"]
    return np.r_[quad, quad]


def sample_labels(raw: Path):
    """Mẫu điểm trên mesh GT (cùng seed với load_plane_gt) kèm nhóm lớp; tự kiểm pháp tuyến sàn/tường theo trọng lực."""
    import trimesh
    mesh = trimesh.load(raw / "mesh.ply", process=False)
    tri = triangle_groups(raw, len(mesh.faces))
    pts, face = trimesh.sample.sample_surface(mesh, N_SAMPLES, seed=0)
    g = json.loads((raw / "semantic.json").read_text(encoding="utf-8"))["gravityDirection"]
    g = np.array([g[k] for k in "xyz"] if isinstance(g, dict) else g, dtype=float)
    g /= np.linalg.norm(g)
    cos = np.abs(mesh.face_normals[face] @ g)
    lab = tri[face]
    for name, ok in (("floor", lambda m: m > 0.9), ("wall", lambda m: m < 0.3)):
        sel = lab == GROUPS.index(name)
        if sel.any() and not ok(np.median(cos[sel])):
            raise ValueError(f"{raw.name}: nhãn {name} không khớp hình học (|cos| trung vị {np.median(cos[sel]):.2f})")
    return np.asarray(pts), lab


def class_metrics(model: np.ndarray, gt: np.ndarray, gt_lab: np.ndarray, delta: float):
    """Acc, Comp (cm), F@delta theo nhóm; điểm mô hình nhận nhóm của điểm GT gần nhất."""
    d_mg, j = cKDTree(gt).query(model)
    d_gm, _ = cKDTree(model).query(gt)
    out = {}
    for k, name in enumerate(GROUPS):
        m, g = d_mg[gt_lab[j] == k], d_gm[gt_lab == k]
        if len(g) < 200:
            continue
        p = float((m < delta).mean()) if len(m) else 0.0
        r = float((g < delta).mean())
        out[name] = {"acc_cm": float(m.mean() * 100) if len(m) else None, "comp_cm": float(g.mean() * 100),
                     "f5": 2 * p * r / (p + r) if p + r else 0.0, "n_model": int(len(m)), "n_gt": int(len(g))}
    return out


def plane_by_group(model: np.ndarray, plane_gt: dict, sample_lab: np.ndarray, cfg_plane: dict):
    """P2Plane (cm) theo nhóm của mặt GT (nhóm đa số tam giác), cùng quy tắc gán và số điểm tối thiểu như plane_metrics."""
    dist, j = cKDTree(plane_gt["points"]).query(model, distance_upper_bound=float(cfg_plane["assign_m"]))
    lab = np.full(len(model), -1)
    ok = np.isfinite(dist)
    lab[ok] = plane_gt["label"][j[ok]]
    out: dict = {}
    for k, p in enumerate(plane_gt["planes"]):
        own = sample_lab[plane_gt["label"] == k]
        own = own[own >= 0]
        q = model[lab == k]
        if len(own) == 0 or len(q) < int(cfg_plane["min_points"]):
            continue
        name = GROUPS[int(np.bincount(own).argmax())]
        out.setdefault(name, []).append(float(np.mean(np.abs(q @ p["n"] + p["d"])) * 100))
    return {n: (float(np.mean(v)), len(v)) for n, v in out.items()}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = cfgmod.load_config(REPO / "configs" / "default.yaml")
    voxel, delta = float(cfgmod.require(cfg, "eval.voxel_m")), float(cfgmod.require(cfg, "eval.delta_m"))
    icp_d = float(cfgmod.require(cfg, "eval.icp_max_dist_m"))
    rows = []
    for sc in SCENES:
        raw = REPO / "data" / "raw" / "replica" / sc
        lay = SceneLayout(REPO / "data" / "scenes" / "replica" / sc)
        pts, lab = sample_labels(raw)
        plane_gt = load_plane_gt(raw, cfgmod.require(cfg, "eval.plane"))
        if not np.allclose(plane_gt["points"][:1000], pts[:1000]):
            raise ValueError(f"{sc}: mẫu mặt phẳng và mẫu nhãn không trùng")
        region = rg.build_region(lay, cfg, ev.gt_camera_centers(lay), geo.load_points(lay.ground_truth / "gt_points.ply"), load_colmap_cameras)
        gt = geo.voxel_downsample(region.faro, voxel)           # vùng đánh giá giống eval (visible_gt)
        gt_lab = lab[cKDTree(pts).query(gt)[1]]
        for v in VARIANTS:
            info = read_json(lay.evaluation / "logs" / f"align_{v}.json")
            r, t = np.array(info["R_gt_to_model"]), np.array(info["t_gt_to_model"])
            scene_pts = (geo.load_points(cloud_path(lay, v)) - t) @ r
            m = geo.voxel_downsample(scene_pts, voxel)
            tf, _ = geo.icp_rigid(m, gt, icp_d)
            m = m @ tf[:3, :3].T + tf[:3, 3]
            whole = geo.geometry_metrics(m, gt, delta)
            got = info["geometry"]["icp"]
            if abs(whole["chamfer_cm"] - got["chamfer_cm"]) > 0.05:
                raise ValueError(f"{sc} {v}: Chamfer dựng lại {whole['chamfer_cm']:.3f} khác eval {got['chamfer_cm']:.3f}")
            cm = class_metrics(m, gt, gt_lab, delta)
            pg = plane_by_group(scene_pts, plane_gt, lab, cfgmod.require(cfg, "eval.plane"))
            for name in GROUPS:
                if name in cm or name in pg:
                    row = {"scene": sc, "variant": v, "group": name, **cm.get(name, {})}
                    if name in pg:
                        row["p2plane_cm"], row["n_planes"] = pg[name]
                    rows.append(row)
        print(f"{sc}: xong", flush=True)
    out = REPO / "outputs" / "eval_results" / "replica_class_errors.csv"
    cols = ["scene", "variant", "group", "acc_cm", "comp_cm", "f5", "n_model", "n_gt", "p2plane_cm", "n_planes"]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    for subset, name in ((SCENES, "8 scene"), (["room_0", "room_1", "office_0", "office_3"], "4 scene")):
        print(f"== trung bình {name}")
        for g in GROUPS:
            for v in VARIANTS:
                x = [r for r in rows if r["scene"] in subset and r["variant"] == v and r["group"] == g]
                av = lambda k: np.mean([r[k] for r in x if r.get(k) is not None]) if any(r.get(k) is not None for r in x) else float("nan")  # noqa: E731
                print(f"{g:15s} {v:15s} scene {len(x)} | P2P {av('p2plane_cm'):.3f} ({sum(1 for r in x if r.get('p2plane_cm') is not None)} sc) | "
                      f"Acc {av('acc_cm'):.3f} Comp {av('comp_cm'):.3f} F5 {av('f5'):.4f}")
    print("ghi", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
