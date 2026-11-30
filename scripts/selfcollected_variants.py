"""So B0, B3, đề xuất (và B1, B2 khi dựng được) trên video tự thu bằng cách truyền đầu mút đã chọn trên `proposed_clean`.

    python scripts/selfcollected_variants.py [--build-b1]

Không ghi đè `metrics.csv`; ra `outputs/eval_results/selfcollected_variants.csv`. Giao thức: docs/evidence/m6_report_v2/PLAN.md mục B.
"""

from __future__ import annotations

import argparse
import csv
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
from pipeline.common.errors import StageError  # noqa: E402
from pipeline.common.io import SceneLayout, read_json  # noqa: E402
from pipeline.eval import geometry as geo  # noqa: E402
from pipeline.eval import lengths as ln  # noqa: E402
from pipeline.eval.b1 import build_b1  # noqa: E402
from pipeline.eval.variants import camera_centers, cloud_path  # noqa: E402

VIDEOS = ["smi_a_4127", "smi_a_4153", "smi_a_4169", "smi_a_4196", "smi_a_4188", "smi_a_4201", "smi_a_4206", "smi_c_4205"]
RADII_CM = (2.0, 5.0)


def segments(path: Path):
    """Đoạn test (bỏ mốc) từ measurements.csv của video tự thu (không có toạ độ tham chiếu)."""
    with open(path, newline="", encoding="utf-8") as f:
        return [{"id": r["id"], "type": r["type"], "gt_m": float(r["ground_truth_m"]), "anchor": False}
                for r in csv.DictReader(f) if r["used_as_anchor"].strip() != "1"]


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-b1", action="store_true", help="dựng B1 cho mọi video (ghi baselines/vggt/metric)")
    args = ap.parse_args(argv)
    cfg = cfgmod.load_config(REPO / "configs" / "default.yaml")
    trim_k, trim_it = float(cfgmod.require(cfg, "eval.align.trim_k")), int(cfgmod.require(cfg, "eval.align.trim_max_iters"))
    rows, notes = [], []
    for vid in VIDEOS:
        lay = SceneLayout(REPO / "data" / "scenes" / "self_collected" / vid)
        segs = segments(lay.ground_truth / "measurements.csv")
        frame = read_json(lay.export / "measurements.json")["frame"]
        ep_path = lay.logs / "endpoints_proposed_clean.json"
        eps = ln.read_endpoints_json(ep_path, None, frame)
        # đầu mút phải nằm trên đám mây đề xuất hiện tại, nếu không hệ model đã đổi sau lúc chấm
        prop = geo.load_points(cloud_path(lay, "proposed"))
        tree = cKDTree(prop)
        d = np.array([tree.query(p)[0] for s in segs if s["id"] in eps for p in eps[s["id"]]])
        if np.median(d) > 0.005:
            raise ValueError(f"{vid}: đầu mút lệch đám mây đề xuất (trung vị {np.median(d) * 100:.1f} cm): hệ model đã đổi")
        if args.build_b1:
            try:
                build_b1(lay, cfg, lambda m: None)
                notes.append(f"{vid}: B1 dựng được")
            except StageError as e:
                notes.append(f"{vid}: B1 lỗi {e.code}: {e.message}")
        cams_p = camera_centers(lay, "proposed", load_colmap_cameras)
        for variant in ("B0", "B1", "B2", "B3", "proposed"):
            path = cloud_path(lay, variant)
            if not path.is_file():
                continue
            cloud = geo.load_points(path)
            r, t = np.eye(3), np.zeros(3)
            if variant in ("B1", "B2"):          # hệ chuỗi VGGT: phép cứng scale 1 theo tâm camera chung (như eval)
                cams_v = camera_centers(lay, variant, load_colmap_cameras)
                common = sorted(set(cams_p) & set(cams_v))
                r, t, _, _ = ln.kabsch_rigid_trimmed(np.array([cams_p[v] for v in common]), np.array([cams_v[v] for v in common]), trim_k, trim_it)
            for radius in RADII_CM:
                for row in ln.measure_transfer(segs, eps, r, t, cloud, radius / 100.0):
                    ok = row["valid"]
                    rows.append({"video": vid, "variant": variant, "radius_cm": radius, "id": row["id"], "gt_m": row["gt_m"], "picked": int(row["id"] in eps),
                                 "valid": int(ok), "pred_m": row["pred_m"] if ok else "", "err_cm": (row["pred_m"] - row["gt_m"]) * 100 if ok else ""})
        print(vid, "xong", flush=True)
    out = REPO / "outputs" / "eval_results" / "selfcollected_variants.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("\n".join(notes))
    summarize(rows)
    print("ghi", out)
    return 0


def summarize(rows):
    """In MAE, median, %<5 cm: riêng từng biến thể và trên tập đoạn chung."""
    def line(name, sel, n_total):
        e = np.array([abs(r["err_cm"]) for r in sel])
        if len(e) == 0:
            print(f"   {name:9s} 0/{n_total}")
            return
        print(f"   {name:9s} {len(e):2d}/{n_total}  MAE {e.mean():.2f}  median {np.median(e):.2f}  <5cm {(e < 5).sum()}/{len(e)}")

    n_total = len({(r["video"], r["id"]) for r in rows})
    for radius in RADII_CM:
        x = [r for r in rows if r["radius_cm"] == radius]
        variants = sorted({r["variant"] for r in x})
        print(f"== bán kính {radius} cm (tổng {n_total} đoạn test)")
        for v in variants:
            line(v, [r for r in x if r["variant"] == v and r["valid"]], len({(r["video"], r["id"]) for r in x if r["variant"] == v}))
        for group in (("B0", "B3", "proposed"), ("B0", "B1", "B2", "B3", "proposed")):
            if not set(group) <= set(variants):
                continue
            keys = set.intersection(*[{(r["video"], r["id"]) for r in x if r["variant"] == v and r["valid"]} for v in group])
            print(f" đoạn chung {group}: {len(keys)} đoạn, video {sorted({k[0] for k in keys})}")
            for v in group:
                line(v, [r for r in x if r["variant"] == v and (r["video"], r["id"]) in keys], len(keys))
        for vid in sorted({r["video"] for r in x}):
            keys = set.intersection(*[{r["id"] for r in x if r["video"] == vid and r["variant"] == v and r["valid"]} for v in ("B0", "B3", "proposed")])
            stat = []
            for v in ("B0", "B3", "proposed"):
                e = [abs(r["err_cm"]) for r in x if r["video"] == vid and r["variant"] == v and r["id"] in keys]
                stat.append(f"{v} {np.mean(e):.2f}/{np.median(e):.2f}" if e else f"{v} -")
            print(f"   {vid} chung {len(keys)}: " + " | ".join(stat))


if __name__ == "__main__":
    raise SystemExit(main())
