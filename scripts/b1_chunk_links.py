"""Số cặp điểm VGGT tin cậy trên ảnh gối ở mỗi mối nối chunk (điều kiện dựng B1, B2 của `pipeline/eval/b1.py`), chỉ đọc đầu ra đã có.

    python scripts/b1_chunk_links.py     # video tự thu đã chấm, ghi outputs/eval_results/b1_chunk_links.csv
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import pipeline  # noqa: E402,F401

# isort: split
import numpy as np  # noqa: E402
from selfcollected_variants import VIDEOS  # noqa: E402

from pipeline.common import config as cfgmod  # noqa: E402
from pipeline.common.io import SceneLayout, read_json  # noqa: E402
from pipeline.common.schema import read_keyframes_csv  # noqa: E402
from pipeline.eval.b1 import _grid  # noqa: E402
from pipeline.vggt.infer import pad_geometry, read_chunk  # noqa: E402

MIN_PAIRS = 100                 # ngưỡng cố định trong build_b1


def link_pairs(views_a, pts_a, conf_a, views_b, pts_b, conf_b, c_min: float) -> int:
    """Số cặp điểm cùng pixel trên ảnh gối mà cả hai chunk có c_model ≥ c_min và toạ độ hữu hạn."""
    n = 0
    for v in (v for v in views_b if v in views_a):
        i, j = views_b.index(v), views_a.index(v)
        n += int(((conf_b[i] >= c_min) & (conf_a[j] >= c_min) & np.isfinite(pts_b[i]).all(-1) & np.isfinite(pts_a[j]).all(-1)).sum())
    return n


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = cfgmod.load_config(REPO / "configs" / "default.yaml")
    stride, c_min = int(cfgmod.require(cfg, "eval.b1.stride")), float(cfgmod.require(cfg, "eval.b1.c_min"))
    rows = []
    for vid in VIDEOS:
        lay = SceneLayout(REPO / "data" / "scenes" / "self_collected" / vid)
        kf = read_keyframes_csv(lay.metadata / "keyframes.csv")
        r, c = _grid(pad_geometry(int(kf[0]["w"]), int(kf[0]["h"])), stride)
        prev = None
        for k, ck in enumerate(sorted(lay.vggt.glob("chunk_*"))):
            _, out, _ = read_chunk(lay, k)
            cur = ([int(v) for v in read_json(ck / "chunk_meta.json")["views"]], out["points"][:, r][:, :, c], out["c_model"][:, r][:, :, c])
            if prev:
                n = link_pairs(*prev, *cur, c_min)
                rows.append({"video": vid, "link": f"{k - 1}->{k}", "n_pairs": n, "ok": int(n >= MIN_PAIRS)})
            prev = cur
        mine = [x for x in rows if x["video"] == vid]
        print(f"{vid}: dưới {MIN_PAIRS}: {sum(not x['ok'] for x in mine)}/{len(mine)}, ít nhất {min(x['n_pairs'] for x in mine)}")
    out_path = REPO / "outputs" / "eval_results" / "b1_chunk_links.csv"
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("ghi", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
