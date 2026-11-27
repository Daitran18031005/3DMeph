#!/usr/bin/env python3
"""
aggregate_eval.py — gộp `evaluation/metrics.csv` của từng scene thành bảng chéo scene ở `outputs/eval_results/` (chỉ đọc, M4).

Bảng Validation và scene dev (train) tách riêng; scene held-out bị bỏ qua, trừ khi `--heldout` (sau lượt chạy duy nhất): khi đó chỉ gộp
held-out, ghi `heldout_per_scene.csv`/`heldout_summary.csv`, không đụng bảng Validation.
Kèm sai số chiều dài bán tự động (bán kính 5 cm, Kabsch, đủ mẫu số) từ `--length-csv` (`scripts/length_error.py`, per_scene.csv) nếu có.

    python scripts/aggregate_eval.py --length-csv docs/evidence/m4_improve/length_error_doimoc/kabsch/per_scene.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from pipeline.common import splits as sp  # noqa: E402

GEOM = ["acc_cm", "comp_cm", "chamfer_cm", "precision", "recall", "f_score", "ate_rigid_cm", "ate_sim3_cm"]
LEN = ["n_test", "n_valid", "median_cm", "mae_cm", "pct_lt5cm"]


def read(p: Path):
    return list(csv.DictReader(open(p, encoding="utf-8")))


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("nan")


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenes-root", default=str(REPO / "data" / "scenes" / "arkitscenes"))
    ap.add_argument("--length-csv")
    ap.add_argument("--exclude", nargs="*", default=["47204552"], help="scene loại khỏi bảng (mặc định 47204552: SfM vỡ, người dùng đồng ý loại)")
    ap.add_argument("--out", default=str(REPO / "outputs" / "eval_results"))
    ap.add_argument("--heldout", action="store_true", help="chỉ gộp scene held-out (sau lượt chạy duy nhất), ghi heldout_*.csv")
    a = ap.parse_args(argv)
    wanted = (sp.SPLIT_HELDOUT,) if a.heldout else (sp.SPLIT_VAL, sp.SPLIT_TRAIN)
    prefix = "heldout_" if a.heldout else ""
    splits = sp.load_splits(REPO / "data" / "splits.csv")
    length = {(r["scene"], r["variant"]): r for r in read(Path(a.length_csv))} if a.length_csv else {}
    rows = []
    for m in sorted(Path(a.scenes_root).glob("*/evaluation/metrics.csv")):
        sc = m.parts[-3]
        split = splits.get(sc)
        if split not in wanted or sc in a.exclude:
            continue
        for r in read(m):
            lr = length.get((sc, r["variant"]), {})
            rows.append({"split": split, "scene": sc, "variant": r["variant"], **{k: r.get(k, "") for k in GEOM}, **{f"len5_{k}": lr.get(k, "") for k in LEN}})
    assert rows, "không thấy metrics.csv nào"
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    keys = list(rows[0])
    with open(out / f"{prefix}per_scene.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    summ = []
    for split in wanted:
        for v in dict.fromkeys(r["variant"] for r in rows):
            g = [r for r in rows if r["split"] == split and r["variant"] == v]
            if not g:
                continue
            s = {"split": split, "variant": v, "n_scenes": len(g), **{k: round(float(np.nanmean([num(r[k]) for r in g])), 4) for k in GEOM}}
            nt, nv = np.nansum([num(r["len5_n_test"]) for r in g]), np.nansum([num(r["len5_n_valid"]) for r in g])
            s.update(len5_valid=f"{nv:.0f}/{nt:.0f}" if nt > 0 else "")
            summ.append(s)
    with open(out / f"{prefix}summary.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summ[0]))
        w.writeheader()
        w.writerows(summ)
    for s in summ:
        print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
