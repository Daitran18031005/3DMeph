"""Bù hai ô trống của báo cáo bằng cách đo lại chiều dài bán tự động trên đám mây ĐÃ LƯU (không chạy lại pipeline, không chỉnh tham số).

    python scripts/report_length_fill.py      # ghi outputs/eval_results/report_length_fill.csv

(1) B2 held-out: `baseline_b2.py` chỉ lưu số tổng theo scene, thiếu sai số từng đoạn nên Bảng 4.12 trống MAE/trung vị. Đo lại bằng đúng hàm
    `length_error.variant_rows` (Kabsch, 5 cm) và dừng nếu số theo scene không khớp `b2_per_scene.csv`.
(2) Ablation 1 (`abl_quality`) trên 5 scene validation: trung vị chiều dài cho Bảng 4.9; kiểm chéo bằng cấu hình đề xuất.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import pipeline  # noqa: E402,F401  (torch trước open3d/pycolmap)

# isort: split
import length_error as le  # noqa: E402
import numpy as np  # noqa: E402

from pipeline.common import config as cfgmod  # noqa: E402
from pipeline.common.io import SceneLayout  # noqa: E402
from pipeline.eval import geometry as geo  # noqa: E402
from pipeline.eval import lengths as ln  # noqa: E402
from pipeline.eval import stage as ev  # noqa: E402

HELDOUT = ["43828368", "47331622", "47332312", "47332795"]
VAL = ["42445022", "42897566", "42897599", "42898849", "45662981"]


def summarize(rows: list[dict]) -> dict:
    """Gộp mọi đoạn test: số đoạn hợp lệ, MAE, trung vị, số đoạn dưới 5 cm, số đoạn hỏng vì một hay hai đầu mút cách mô hình > 5 cm."""
    err = np.array([r["err_m"] * 100 for r in rows if r["valid"]])
    far = [int(r["nn_a_m"] > 0.05) + int(r["nn_b_m"] > 0.05) for r in rows if not r["valid"]]
    return {"n_test": len(rows), "n_valid": len(err), "mae_cm": float(err.mean()) if len(err) else None, "median_cm": float(np.median(err)) if len(err) else None,
            "n_lt5": int((err < 5).sum()), "one_end": far.count(1), "both_ends": far.count(2), "other": far.count(0)}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = cfgmod.load_config(REPO / "configs" / "default.yaml")
    with open(REPO / "outputs" / "eval_results" / "b2_per_scene.csv", encoding="utf-8") as f:
        saved = {r["scene"]: r for r in csv.DictReader(f)}
    out_rows, pooled, per_scene = [], {}, {}
    for variant, scenes in (("B2", HELDOUT), ("abl_quality", VAL), ("proposed", VAL)):
        for sid in scenes:
            lay = SceneLayout(REPO / "data" / "scenes" / "arkitscenes" / sid)
            segs = ln.read_measurements(lay.ground_truth / "measurements.csv")
            faro = geo.load_points(lay.faro / "faro_scene_frame.ply")
            rows = le.variant_rows(lay, cfg, variant, segs, ev.gt_camera_centers(lay), 0.05, "kabsch", faro, "points")[0]
            anchors = {s["id"] for s in segs if s["anchor"]}
            test = [r for r in rows if r["id"] not in anchors]
            m = ln.length_metrics(test)
            if variant == "B2":
                s = saved[sid]
                assert m["n_valid"] == int(s["len_n_valid"]), (sid, m["n_valid"], s["len_n_valid"])
                for key, col in (("mae_cm", "len_mae_cm"), ("median_cm", "len_median_cm")):
                    assert (m["n_valid"] == 0) or abs(m[key] - float(s[col])) < 0.01, (sid, key, m[key], s[col])
            pooled.setdefault(variant, []).extend(test)
            per_scene.setdefault(variant, []).append(m)
            out_rows += [{"variant": variant, "scene": sid, "segment": r["id"], "valid": r["valid"], "err_cm": None if r["err_m"] is None else r["err_m"] * 100,
                          "nn_a_cm": r["nn_a_m"] * 100, "nn_b_cm": r["nn_b_m"] * 100} for r in test]
            print(f"{variant} {sid}: {m['n_valid']}/{len(test)}", flush=True)
    for v, rows in pooled.items():
        ms = [m for m in per_scene[v] if m["n_valid"]]
        print(f"\n{v} gộp: {summarize(rows)}")
        print(f"{v} trung bình theo scene ({len(ms)} scene có đoạn hợp lệ): MAE {np.mean([m['mae_cm'] for m in ms]):.2f}, trung vị {np.mean([m['median_cm'] for m in ms]):.2f} cm")
    with open(REPO / "outputs" / "eval_results" / "report_length_fill.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
        w.writeheader()
        w.writerows(out_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
