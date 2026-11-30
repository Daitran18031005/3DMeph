"""Hình phân tích một scene cho báo cáo (kiểu Hình 4.1, 4.2 và hình so cấu hình), từ đầu ra ĐÃ CÓ, không chạy lại pipeline.

    python scripts/report_scene_figures.py --out <thư mục> arkitscenes/45662981 replica/room_0 self_collected/smi_a_4169

Mỗi scene ghi `pipeline_<scene>.jpg` (a–h) và `compare_<scene>.jpg` (bốn cấu hình), số kèm theo vào `outputs/eval_results/report_scene_figures.csv`.
Mọi đám điểm đưa về hệ mô hình GLB (+Y lên, `proposed/export/measurements.json`). Có ground truth (Faro hoặc mesh Replica) thì tô theo khoảng cách
tới ground truth trong đúng vùng và phép căn của `eval`. Video tự thu không có ground truth 3D và không dựng được B1: hình thay bằng B3 và độ lệch
so với đám mây MVS (B0), KHÔNG phải sai số.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "docs" / "slides"):
    sys.path.insert(0, str(p))

import pipeline  # noqa: E402,F401  (torch trước open3d/pycolmap)

# isort: split
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pycolmap  # noqa: E402
import render_gallery as rg  # noqa: E402
from PIL import Image, ImageChops, ImageDraw, ImageFont  # noqa: E402
from render_results import read_ply  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402

from pipeline.alignment.stage import load_colmap_cameras  # noqa: E402
from pipeline.common import config as cfgmod  # noqa: E402
from pipeline.common.io import SceneLayout  # noqa: E402
from pipeline.eval import geometry as geo  # noqa: E402
from pipeline.eval import region as reg  # noqa: E402
from pipeline.eval.stage import gt_camera_centers  # noqa: E402
from pipeline.eval.variants import cloud_path  # noqa: E402

TW, TH = 1100, 820
RNG = np.random.default_rng(0)


def to_model(x_cm: np.ndarray, frame: dict) -> np.ndarray:
    """Hệ COLMAP × s_m → hệ mô hình GLB: x_model = R·x + t (measurements.json['frame'])."""
    return x_cm @ np.asarray(frame["rotation_from_colmap_metric"]).T + np.asarray(frame["translation"])


def crop_mask(p: np.ndarray, box: tuple[np.ndarray, np.ndarray], keep_height: float = 1.0) -> np.ndarray:
    """Điểm trong hộp phòng; `keep_height` < 1 bỏ phần trên cao (trục y lên) để nhìn vào trong."""
    lo, hi = box
    top = lo[1] + keep_height * (hi[1] - lo[1])
    return np.all((p >= lo - 0.3) & (p <= hi + 0.3), axis=1) & (p[:, 1] <= top + (0.3 if keep_height >= 1 else 0.0))


def load_cloud(path: Path) -> tuple[np.ndarray, np.ndarray]:
    d = read_ply(path)
    xyz = np.c_[d["x"], d["y"], d["z"]].astype(np.float64)
    rgb = np.c_[d["red"], d["green"], d["blue"]] / 255.0 if "red" in d else np.full((len(xyz), 3), 0.5)
    return xyz, rgb


def pick(n: int, k: int) -> np.ndarray:
    return RNG.choice(n, min(n, k), replace=False)


def save(fig, path: Path) -> Path:
    fig.savefig(path, dpi=200, facecolor="white", bbox_inches="tight", pad_inches=0.05)
    plt.close(fig)
    return path


def scatter3d(p, color, path, **kw) -> Path:
    q = np.c_[p[:, 0], -p[:, 2], p[:, 1]]            # y lên → z lên của matplotlib, giữ hệ tay phải
    fig = plt.figure(figsize=(6.4, 4.8))
    ax = fig.add_subplot(111, projection="3d")
    sc = ax.scatter(q[:, 0], q[:, 1], q[:, 2], c=color, s=1.1, depthshade=False, linewidths=0, rasterized=True, **kw)
    ext = np.ptp(q, axis=0)
    ax.set_box_aspect(ext / ext.max(), zoom=1.25)
    ax.view_init(elev=48, azim=-62)
    ax.axis("off")
    if "cmap" in kw:
        fig.colorbar(sc, ax=ax, shrink=0.6, pad=0.0)
    return save(fig, path)


def top(ax, p, color, s=0.4, **kw):
    o = np.argsort(p[:, 1])                          # điểm cao vẽ sau
    sc = ax.scatter(p[o, 0], -p[o, 2], c=color[o] if isinstance(color, np.ndarray) else color, s=s, linewidths=0, rasterized=True, **kw)
    ax.set_aspect("equal")
    ax.axis("off")
    return sc


def kf_grid(kf_dir: Path) -> Image.Image:
    kfs = sorted(kf_dir.glob("*.jpg"))
    ims = [Image.open(kfs[i]).convert("RGB") for i in np.linspace(0, len(kfs) - 1, 6).astype(int)]
    ims = [im.resize((int(im.width * 400 / im.height), 400)) for im in ims]
    sheet = Image.new("RGB", (3 * ims[0].width + 16, 808), "white")
    for k, im in enumerate(ims):
        sheet.paste(im, ((k % 3) * (ims[0].width + 8), (k // 3) * 408))
    return sheet


def compose(panels: list[tuple[str, Image.Image]], out: Path) -> None:
    """Lưới 2 cột; mỗi ô: nhãn ở dải trên, ảnh cắt viền trắng và thu vừa ô."""
    font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 40)
    rows = (len(panels) + 1) // 2
    sheet = Image.new("RGB", (2 * TW + 24, rows * TH + (rows - 1) * 12), "white")
    for i, (label, im) in enumerate(panels):
        im = im.convert("RGB")
        box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).point(lambda v: 255 if v > 8 else 0).getbbox()
        im = im.crop(box) if box else im
        k = min(TW / im.width, (TH - 60) / im.height)
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
        x, y = (i % 2) * (TW + 24), (i // 2) * (TH + 12)
        sheet.paste(im, (x + (TW - im.width) // 2, y + 60 + (TH - 60 - im.height) // 2))
        ImageDraw.Draw(sheet).text((x + 8, y + 6), label, font=font, fill="black")
    sheet.save(out, quality=90)


def run(key: str, out: Path, tmp: Path, cfg: dict) -> dict:
    dataset, sid = key.split("/")
    lay = SceneLayout(REPO / "data" / "scenes" / dataset / sid)
    frame = json.loads((lay.proposed / "export" / "measurements.json").read_text(encoding="utf-8"))["frame"]
    s_m = float(json.loads((lay.alignment / "scale.json").read_text(encoding="utf-8"))["s_m"])
    has_gt = dataset != "self_collected"

    b0, b0c = load_cloud(cloud_path(lay, "B0"))
    b0 = to_model(b0, frame)
    b3, b3c = load_cloud(cloud_path(lay, "B3"))
    b3 = to_model(b3, frame)
    r = read_ply(cloud_path(lay, "proposed"))
    pr_raw = np.c_[r["x"], r["y"], r["z"]].astype(np.float64)
    pr = to_model(pr_raw, frame)
    # đám sau fusion không lưu màu: chỉ để hiển thị, lấy màu điểm MVS gần nhất (như stage export tô mesh)
    mvs_tree = cKDTree(b0)
    if "red" not in read_ply(cloud_path(lay, "B3")):
        b3c = b0c[mvs_tree.query(b3)[1]]
    prc = np.c_[r["red"], r["green"], r["blue"]] / 255.0 if "red" in r else b0c[mvs_tree.query(pr)[1]]
    box = tuple(np.percentile(pr, [1, 99], axis=0))
    stats = {"scene": key}

    # (b) SfM thưa + quỹ đạo camera
    rec = pycolmap.Reconstruction(str(lay.root / "baselines" / "colmap" / "sfm" / "sparse" / "0"))
    sp = to_model(np.array([p.xyz for p in rec.points3D.values()]) * s_m, frame)
    spc = np.array([p.color for p in rec.points3D.values()]) / 255.0
    cams = load_colmap_cameras(lay)
    cen = to_model(np.array([cams[v]["center"] for v in sorted(cams)]) * s_m, frame)
    m = crop_mask(sp, box)
    fig, ax = plt.subplots(figsize=(6.4, 5))
    top(ax, sp[m], spc[m], s=1.4)
    ax.plot(cen[:, 0], -cen[:, 2], "-o", c="#d62728", lw=1, ms=2.5)
    p_b = save(fig, tmp / f"{sid}_b.png")
    stats.update(sfm_images=len(cams), sfm_points=len(sp), mvs_points=len(b0))

    def cloud3d(p, c, name):
        m = crop_mask(p, box, 0.72)
        p, c = p[m], c[m]
        sel = pick(len(p), 70000)
        return scatter3d(p[sel], c[sel], tmp / f"{sid}_{name}.png")

    p_c = cloud3d(b0, b0c, "c")

    gt_region = None
    if has_gt:
        gt_path = lay.ground_truth / "gt_points.ply"
        gt_path = gt_path if gt_path.is_file() else lay.faro / "faro_scene_frame.ply"
        gt_pts = geo.load_points(gt_path)
        gt_region = reg.build_region(lay, cfg, gt_camera_centers(lay), gt_pts, load_colmap_cameras)
        # Replica: tô theo TOÀN BỘ mesh GT. Vùng visible_gt của eval loại mất GT của một số tường nên tô theo vùng đó đỏ giả
        # (xem docs/evidence/m6_report_v2/replica_region_check.log). ARKit: theo vùng Faro của eval (hai cách gần như trùng).
        tree = cKDTree(gt_pts if dataset == "replica" else gt_region.faro)

        def align(v):
            info = json.loads((lay.logs / f"align_{v}.json").read_text(encoding="utf-8"))
            return np.array(info["R_gt_to_model"]), np.array(info["t_gt_to_model"])

        def in_gt(v):
            rot, t = align(v)
            return gt_region.filter_model((geo.load_points(cloud_path(lay, v)) - t) @ rot)[0]

        # B1 (hệ chuỗi VGGT) → hệ GT → hệ COLMAP mét (phép căn của B0) → hệ mô hình
        b1, b1c = load_cloud(cloud_path(lay, "B1"))
        (r1, t1), (r0, t0) = align("B1"), align("B0")
        b1m = to_model(((b1 - t1) @ r1) @ r0.T + t0, frame)
        p_d = cloud3d(b1m, b1c, "d")
        d_label = "(d) VGGT nối chunk (B1)"
        stats["b1_points"] = len(b1)
    else:
        p_d = cloud3d(b3, b3c, "d")
        d_label = "(d) sau fusion (B3, màu MVS); B1 không dựng được"

    # (e) trọng số fusion, (f) mặt phẳng và cổng
    wk, g, pid = r["w_k"], r["g"], r["plane_id"]
    m = crop_mask(pr, box, 0.72)
    sel = np.flatnonzero(m)[pick(int(m.sum()), 70000)]
    p_e = scatter3d(pr[sel], wk[sel], tmp / f"{sid}_e.png", cmap="viridis", vmin=0, vmax=0.8)
    m = crop_mask(pr, box)
    cols = plt.get_cmap("tab10")(np.where(pid >= 0, pid % 10, 9))
    cols[pid < 0] = (0.8, 0.8, 0.8, 1)
    ok = g > 0
    fig, axs = plt.subplots(1, 2, figsize=(8.4, 4.6))
    sel = np.flatnonzero(m)[pick(int(m.sum()), 150000)]
    top(axs[0], pr[sel], cols[sel], s=0.3)
    axs[0].set_title("mặt phẳng", fontsize=13)
    top(axs[1], pr[sel], np.where(ok[sel][:, None], [[0.84, 0.15, 0.16]], [[0.75, 0.75, 0.75]]), s=0.3)
    top(axs[1], pr[m & ok], "#d62728", s=0.8)
    axs[1].set_title(f"qua cổng (đỏ): {100 * ok.mean():.{1 if ok.mean() >= 0.001 else 2}f}%".replace(".", ","), fontsize=13)
    p_f = save(fig, tmp / f"{sid}_f.png")
    stats["gate_pct"] = round(100 * float(ok.mean()), 2)

    # (g) mesh
    mesh = rg.render(lay.proposed / "export" / "model.glb", turn=20.0, elev=45.0, size=(1800, 1360), shade=0.35, back=1.5)
    p_g = Image.fromarray(rg.crop_to_content(mesh, out=(960, 720)))

    # (h) khoảng cách tới ground truth, hoặc độ lệch so với MVS khi không có GT
    if has_gt:
        q = in_gt("proposed")
        q = q[pick(len(q), 150000)]
        d = tree.query(q)[0] * 100
        rot, t = align("proposed")
        qm = to_model(q @ rot.T + t, frame)
        h_label = "(h) khoảng cách tới ground truth (cm)"
        stats.update(dist_to="ground_truth")
    else:
        m = crop_mask(pr, box)
        sel = np.flatnonzero(m)[pick(int(m.sum()), 150000)]
        qm = pr[sel]
        d = cKDTree(b0).query(qm)[0] * 100
        h_label = "(h) độ lệch so với MVS (cm), không phải sai số"
        stats.update(dist_to="MVS_B0")
    stats.update(dist_median_cm=round(float(np.median(d)), 2), dist_p90_cm=round(float(np.percentile(d, 90)), 2))
    fig, ax = plt.subplots(figsize=(6.4, 5))
    sc = top(ax, qm, np.minimum(d, 10), s=0.3, cmap="turbo", vmin=0, vmax=10)
    fig.colorbar(sc, ax=ax, shrink=0.7, pad=0.01).set_label("cm (cắt ở 10)", fontsize=11)
    p_h = save(fig, tmp / f"{sid}_h.png")

    opened = [kf_grid(lay.keyframes), Image.open(p_b), Image.open(p_c), Image.open(p_d), Image.open(p_e), Image.open(p_f), p_g, Image.open(p_h)]
    labels = ["(a) keyframe", "(b) SfM thưa, quỹ đạo camera", "(c) MVS đổi mét (B0)", d_label, "(e) trọng số fusion", "(f) mặt phẳng và cổng",
              "(g) mesh GLB", h_label]
    compose(list(zip(labels, opened)), out / f"pipeline_{sid}.jpg")

    # so bốn cấu hình, nhìn từ trên
    fig, axes = plt.subplots(2, 2, figsize=(9, 8.2), sharex=True, sharey=True)
    if has_gt:
        names = {"B0": "B0 – COLMAP", "B1": "B1 – VGGT", "B3": "B3 – Fusion theo luật", "proposed": "Đề xuất (B3 + plane gate)"}
        for ax, (v, title) in zip(axes.ravel(), names.items()):
            q = in_gt(v)
            q = q[pick(len(q), 90000)]
            d = tree.query(q)[0] * 100
            rot, t = align("proposed")
            sc = top(ax, to_model(q @ rot.T + t, frame), np.minimum(d, 20), s=0.15, cmap="turbo", vmin=0, vmax=20)
            ax.set_title(title, fontsize=11)
            stats[f"{v}_median_cm"] = round(float(np.median(d)), 2)
        # khung nhìn theo phạm vi phòng của cấu hình đề xuất (điểm lạc xa hơn 0,6 m không hiện)
        axes[0, 0].set_xlim(box[0][0] - 0.6, box[1][0] + 0.6)
        axes[0, 0].set_ylim(-box[1][2] - 0.6, -box[0][2] + 0.6)
        fig.colorbar(sc, ax=axes, shrink=0.75, extend="max").set_label("Khoảng cách tới ground truth gần nhất (cm)")
    else:
        for ax, (p, c, title) in zip(axes.ravel(), [(b0, b0c, "B0 – COLMAP"), (b3, b3c, "B3 – Fusion theo luật"), (pr, prc, "Đề xuất (B3 + plane gate)")]):
            m = crop_mask(p, box, 0.72)
            sel = np.flatnonzero(m)[pick(int(m.sum()), 90000)]
            top(ax, p[sel], c[sel], s=0.2)
            ax.set_title(title, fontsize=11)
        m = crop_mask(pr, box, 0.72)
        sel = np.flatnonzero(m)[pick(int(m.sum()), 90000)]
        sc = top(axes.ravel()[3], pr[sel], np.minimum(cKDTree(b0).query(pr[sel])[0] * 100, 10), s=0.2, cmap="turbo", vmin=0, vmax=10)
        axes.ravel()[3].set_title("Đề xuất: độ lệch so với B0", fontsize=11)
        fig.colorbar(sc, ax=axes, shrink=0.75, extend="max").set_label("Độ lệch so với MVS (cm), không phải sai số")
    fig.savefig(out / f"compare_{sid}.jpg", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return stats


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenes", nargs="+", metavar="DATASET/SCENE")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cfg = cfgmod.load_config(REPO / "configs" / "default.yaml")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for key in a.scenes:
            rows.append(run(key, out, Path(tmp), cfg))
            print(rows[-1], flush=True)
    cols = list(dict.fromkeys(k for row in rows for k in row))
    with open(REPO / "outputs" / "eval_results" / "report_scene_figures.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
