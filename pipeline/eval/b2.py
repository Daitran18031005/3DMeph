"""Baseline B2: VGGT + prior mét UniDepthV2 (ĐC §20 Hình 26). Không COLMAP, không fusion, KHÔNG dùng mốc để đổi mét.

Hình học lấy đúng của B1 (chuỗi chunk VGGT); chỉ đổi hệ số đổi mét: `s_B2 = trung vị theo view của trung vị pixel D_uni / (S_k · d_VGGT)`, với
`S_k` = tích scale nối chunk của B1 (hệ chunk k → chunk 0), chỉ pixel có `c_model ≥ eval.b1.c_min`, mỗi view lấy từ chunk "nhà" như B1.
ĐC không nêu công thức áp prior [Suy luận, người dùng duyệt 26/11]. Đám mây B2 = đám mây B1 × (s_B2 / s_B1) nên mốc scale triệt tiêu.
Cần B1 đã dựng và `baselines/unidepth/depth.npz` (`scripts/unidepth_depth.py`). Ra: `baselines/vggt/metric_prior/`.
"""

from __future__ import annotations

from typing import Callable, Dict, Iterable, Tuple

import numpy as np

from ..common import config as cfgmod
from ..common.errors import E_MISSING_INPUT, StageError
from ..common.io import SceneLayout, ensure_dir, read_json, write_json
from ..common.ply import read_ply, write_ply
from ..vggt.infer import read_chunk
from .b1 import _grid, _home_chunk


def prior_scale(views: Iterable[Tuple[np.ndarray, np.ndarray, np.ndarray]], c_min: float) -> Tuple[float, np.ndarray]:
    """views: (D_prior mét, độ sâu chuỗi VGGT, c_model) cùng lưới pixel. Trả về (scale, trung vị từng view)."""
    med = []
    for d_prior, d_chain, conf in views:
        ok = (conf >= c_min) & np.isfinite(d_prior) & np.isfinite(d_chain) & (d_prior > 0) & (d_chain > 0)
        if ok.sum() >= 100:
            med.append(float(np.median(d_prior[ok] / d_chain[ok])))
    if not med:
        raise StageError(E_MISSING_INPUT, "B2: không view nào đủ 100 pixel tin cậy để so độ sâu")
    return float(np.median(med)), np.asarray(med)


DIST_EDGES_M = (0.0, 1.0, 2.0, 3.0, np.inf)


def ratio_by_distance(views: Iterable[Tuple[np.ndarray, np.ndarray, np.ndarray]], scale: float, c_min: float) -> list:
    """Nhất quán của tỷ số theo khoảng cách tới camera: trung vị (D_prior / d_VGGT) / `scale` trong từng khoảng của `DIST_EDGES_M`.

    Khoảng cách = trung bình nhân √(D_prior · d_VGGT · scale) (mét): chia khoảng theo riêng một trong hai độ sâu sẽ làm tỷ số lệch do chính
    sai số của độ sâu đó."""
    ratio, dist = [], []
    for d_prior, d_chain, conf in views:
        ok = (conf >= c_min) & np.isfinite(d_prior) & np.isfinite(d_chain) & (d_prior > 0) & (d_chain > 0)
        ratio.append(d_prior[ok] / d_chain[ok] / scale)
        dist.append(np.sqrt(d_prior[ok] * d_chain[ok] * scale))
    ratio, dist = np.concatenate(ratio), np.concatenate(dist)
    out = []
    for lo, hi in zip(DIST_EDGES_M[:-1], DIST_EDGES_M[1:]):
        m = (dist >= lo) & (dist < hi)
        out.append({"from_m": lo, "to_m": None if np.isinf(hi) else hi, "n_pixels": int(m.sum()), "median_ratio": float(np.median(ratio[m])) if m.sum() >= 100 else None})
    return out


def b2_dir(layout: SceneLayout):
    return layout.vggt_metric.parent / "metric_prior"


def build_b2(layout: SceneLayout, cfg: Dict, log: Callable[[str], None] = print) -> Dict:
    stride, c_min = int(cfgmod.require(cfg, "eval.b1.stride")), float(cfgmod.require(cfg, "eval.b1.c_min"))
    depth_path, b1_path = layout.root / "baselines" / "unidepth" / "depth.npz", layout.vggt_metric / "b1_result.json"
    for p in (depth_path, b1_path):
        if not p.is_file():
            raise StageError(E_MISSING_INPUT, f"B2 thiếu {p}: chạy B1 (eval) và scripts/unidepth_depth.py trước")
    from PIL import Image

    b1 = read_json(b1_path)
    with np.load(depth_path) as z:
        uni = dict(zip(z["views"].tolist(), z["depth"].astype(np.float32)))
    cks = sorted(p for p in layout.vggt.glob("chunk_*") if (p / "vggt_raw.npz").is_file())
    metas = [read_json(p / "chunk_meta.json") for p in cks]
    views_by_chunk = [[int(v) for v in m["views"]] for m in metas]
    home = _home_chunk(views_by_chunk)
    geo = metas[0]["pad_geometry"]
    rows, cols = _grid(geo, stride)
    chain = np.cumprod([1.0] + [link["s"] for link in b1["links"]])           # links theo thứ tự chunk 1..n-1

    def samples():
        for k in range(len(cks)):
            raw, out, _ = read_chunk(layout, k)
            for i, v in enumerate(views_by_chunk[k]):
                if home[v] != k:
                    continue
                d = np.asarray(raw["depth"][i]).squeeze()[rows][:, cols] * chain[k]
                full = Image.fromarray(uni[v]).resize((geo["new_w"], geo["new_h"]), Image.NEAREST)
                yield np.asarray(full)[rows - geo["pad_top"]][:, cols - geo["pad_left"]], d, out["c_model"][i][rows][:, cols]

    pairs = list(samples())
    s_b2, per_view = prior_scale(pairs, c_min)
    factor = s_b2 / float(b1["s_b1_m_per_vggt_unit"])
    ply = read_ply(layout.vggt_metric / "points_metric.ply")
    for ax in ("x", "y", "z"):
        ply[ax] = (ply[ax] * factor).astype(np.float32)
    out_dir = ensure_dir(b2_dir(layout))
    write_ply(out_dir / "points_metric.ply", ply)
    cams = read_json(layout.vggt_metric / "cameras_metric.json")
    write_json(out_dir / "cameras_metric.json", {"unit": "m", "frame": "chunk 0 × s_b2", "centers": {v: [x * factor for x in c] for v, c in cams["centers"].items()}})
    stats = {"s_b2_m_per_vggt_unit": s_b2, "s_b1_m_per_vggt_unit": b1["s_b1_m_per_vggt_unit"], "b2_over_b1": factor, "n_views": int(len(per_view)),
             "per_view_p10": float(np.percentile(per_view, 10)), "per_view_p90": float(np.percentile(per_view, 90)), "c_min": c_min, "stride": stride,
             "by_distance": ratio_by_distance(pairs, s_b2, c_min)}
    write_json(out_dir / "b2_result.json", stats)
    log(f"[b2] s_B2 = {s_b2:.4f} m/đv (B1 theo mốc {b1['s_b1_m_per_vggt_unit']:.4f}; tỉ số {factor:.3f}); {len(per_view)} view, p10–p90 {stats['per_view_p10']:.4f}–{stats['per_view_p90']:.4f}")
    return stats
