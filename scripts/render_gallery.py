"""Ảnh minh họa nhiều scene: render `model.glb` có màu đỉnh (ray casting CPU), cắt phần trên cao để nhìn vào trong, ghép thành lưới có nhãn.

    python scripts/render_gallery.py --out <thư mục>      # ghi gallery_{arkit,replica,self}.jpg
    python scripts/render_gallery.py --out <thư mục> --views replica/room_0 self_collected/smi_a_4127   # bốn góc mỗi scene

Chỉ đọc đầu ra đã có, không chạy lại pipeline; ảnh để minh họa, không dùng tính chỉ số.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
import pipeline  # noqa: F401,E402  (torch trước open3d)

# isort: split
import numpy as np  # noqa: E402

W, H = 640, 480
# scene có mảng rời kéo dài ra xa làm phòng bị thu nhỏ: cắt mặt ngoài phân vị này theo mặt bằng (phải ghi trong chú thích hình)
TRIM = {"smi_a_4206": 8.0}
VIEWS = [("(1) từ trên xuống", 0.0, 88.0), ("(2) góc xiên 20°", 20.0, 45.0), ("(3) góc xiên 140°", 140.0, 45.0), ("(4) góc xiên 260°", 260.0, 45.0)]
GALLERIES = {
    "arkit": ("arkitscenes", 3, ["42445022", "42897566", "42897599", "42898849", "45662981", "43828368", "47332312", "47332795", "47331622"]),
    "replica": ("replica", 4, ["room_0", "room_1", "room_2", "office_0", "office_1", "office_2", "office_3", "office_4"]),
    "self": ("self_collected", 4, ["smi_a_4127", "smi_a_4153", "smi_a_4169", "smi_a_4196", "smi_a_4188", "smi_a_4201", "smi_a_4206", "smi_c_4205"]),
}


def vertex_color(colors: np.ndarray, faces: np.ndarray, ids: np.ndarray, uv: np.ndarray) -> np.ndarray:
    """Màu tại điểm trúng tia: nội suy barycentric (u, v của Open3D ứng với đỉnh 1 và 2) từ màu ba đỉnh."""
    c = colors[faces[ids]].astype(np.float64)
    u, v = uv[:, 0:1], uv[:, 1:2]
    return c[:, 0] * (1 - u - v) + c[:, 1] * u + c[:, 2] * v


def render(glb: Path, keep_height: float = 0.72, turn: float = 18.0, elev: float = 52.0, size: tuple[int, int] = (W, H), shade: float = 0.0, back: float = 1.12, trim: float = 0.0) -> np.ndarray:
    """Ảnh RGB (cao, rộng, 3) của `size`, camera xoay `turn`° quanh trục đứng, cao `elev`°; bỏ mặt có trọng tâm cao hơn `keep_height` × chiều cao
    (phân vị 1–99%) để thấy bên trong. `shade` > 0 làm tối mặt nhìn xiên (tối đa tỷ lệ đó) để thấy rõ hình khối."""
    import open3d as o3d
    import trimesh

    m = trimesh.load(glb, force="mesh")
    v = np.asarray(m.vertices, dtype=np.float32)
    f = np.asarray(m.faces, dtype=np.int64)
    col = np.asarray(m.visual.vertex_colors)[:, :3]
    lo, hi = np.percentile(v, 1, axis=0), np.percentile(v, 99, axis=0)
    f = f[v[f][:, :, 1].mean(axis=1) <= lo[1] + keep_height * (hi[1] - lo[1])]
    if trim:
        c = v[f].mean(axis=1)[:, [0, 2]]
        a, b = np.percentile(c, trim, axis=0), np.percentile(c, 100 - trim, axis=0)
        pad = 0.1 * (b - a)
        f = f[((c >= a - pad) & (c <= b + pad)).all(axis=1)]
    scene = o3d.t.geometry.RaycastingScene()
    scene.add_triangles(o3d.core.Tensor(v), o3d.core.Tensor(f.astype(np.uint32)))
    used = v[np.unique(f)]
    lo, hi = np.percentile(used, 1, axis=0), np.percentile(used, 99, axis=0)
    ctr = (lo + hi) / 2
    # góc gốc đặt camera sao cho cạnh dài của phòng nằm ngang; khoảng cách theo đường chéo mặt bằng
    az = 0.0 if (hi[0] - lo[0]) >= (hi[2] - lo[2]) else np.pi / 2
    az, el = az + np.deg2rad(turn), np.deg2rad(elev)
    dist = back * float(np.linalg.norm(hi - lo))
    eye = ctr + dist * np.array([np.cos(el) * np.sin(az), np.sin(el), np.cos(el) * np.cos(az)])
    rays = scene.create_rays_pinhole(fov_deg=46, center=o3d.core.Tensor(ctr.astype(np.float32)), eye=o3d.core.Tensor(eye.astype(np.float32)),
                                     up=o3d.core.Tensor([0.0, 1.0, 0.0], dtype=o3d.core.Dtype.Float32), width_px=size[0], height_px=size[1])
    ans = scene.cast_rays(rays)
    hit = np.isfinite(ans["t_hit"].numpy())
    img = np.full((size[1], size[0], 3), 255.0)
    img[hit] = vertex_color(col, f, ans["primitive_ids"].numpy()[hit], ans["primitive_uvs"].numpy()[hit])
    if shade:
        d = rays.numpy()[hit, 3:]
        facing = np.abs((ans["primitive_normals"].numpy()[hit] * d).sum(axis=1)) / np.linalg.norm(d, axis=1)
        img[hit] *= (1 - shade * (1 - facing))[:, None]
    return np.clip(img, 0, 255).astype(np.uint8)


def crop_to_content(img: np.ndarray, aspect: float = W / H, margin: int = 12, out: tuple[int, int] = (W, H)) -> np.ndarray:
    """Cắt viền trắng, giữ tỉ lệ khung để các ô lưới bằng nhau."""
    from PIL import Image

    ys, xs = np.nonzero((img < 250).any(axis=2))
    part = img[max(ys.min() - margin, 0):ys.max() + margin, max(xs.min() - margin, 0):xs.max() + margin]
    h, w = part.shape[:2]
    cw, ch = (w, int(round(w / aspect))) if w / h > aspect else (int(round(h * aspect)), h)
    canvas = np.full((ch, cw, 3), 255, np.uint8)
    canvas[(ch - h) // 2:(ch - h) // 2 + h, (cw - w) // 2:(cw - w) // 2 + w] = part
    return np.asarray(Image.fromarray(canvas).resize(out, Image.LANCZOS))


def views_sheet(glb: Path, font) -> "Image.Image":  # noqa: F821
    """Lưới 2×2 của một mô hình: từ trên xuống và ba góc xiên cách nhau 120° (render 2× rồi thu nhỏ để khử răng cưa)."""
    from PIL import Image, ImageDraw

    tw, th = 960, 720
    font = font.font_variant(size=44)  # nhãn đọc được khi hình in rộng 14,5 cm
    sheet = Image.new("RGB", (2 * tw + 16, 2 * th + 16), (255, 255, 255))
    for i, (label, turn, elev) in enumerate(VIEWS):
        img = render(glb, turn=turn, elev=elev, size=(2 * tw, 2 * th), shade=0.35, back=1.5, trim=TRIM.get(glb.parents[2].name, 0.0))  # back lớn để khung không cắt mất mép
        tile = Image.fromarray(crop_to_content(img, margin=24, out=(tw, th)))
        d = ImageDraw.Draw(tile)
        d.rectangle(d.textbbox((14, 10), label, font=font), fill=(255, 255, 255))
        d.text((14, 10), label, font=font, fill=(0, 0, 0))
        d.rectangle((0, 0, tw - 1, th - 1), outline=(200, 200, 200))
        sheet.paste(tile, ((i % 2) * (tw + 16), (i // 2) * (th + 16)))
    return sheet


def main(argv=None) -> int:
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont

    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--views", nargs="+", metavar="DATASET/SCENE", help="chỉ ghi views_<scene>.jpg (bốn góc) cho các scene này")
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype(font_manager.findfont("DejaVu Sans"), 30)
    for key in args.views or []:
        sheet = views_sheet(REPO / "data" / "scenes" / key / "proposed" / "export" / "model.glb", font)
        sheet.save(out / f"views_{key.split('/')[1]}.jpg", quality=90)
        print(key, flush=True)
    for name, (dataset, cols, scenes) in [] if args.views else GALLERIES.items():
        pair = name == "self"                           # video tự thu: ô gồm một keyframe giữa chuỗi và mô hình
        tw = 2 * W if pair else W
        cols = 2 if pair else cols
        rows = (len(scenes) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * tw + (cols - 1) * 24, rows * H + (rows - 1) * 8), (255, 255, 255))
        for i, sid in enumerate(scenes):
            root = REPO / "data" / "scenes" / dataset / sid
            tile = Image.fromarray(crop_to_content(render(root / "proposed" / "export" / "model.glb")))
            if pair:
                frames = sorted((root / "frames" / "keyframes").glob("*.jpg"))
                kf = Image.open(frames[len(frames) // 2]).convert("RGB")
                s = max(W / kf.width, H / kf.height)
                kf = kf.resize((int(kf.width * s) + 1, int(kf.height * s) + 1), Image.LANCZOS)
                x, y = (kf.width - W) // 2, (kf.height - H) // 2
                both = Image.new("RGB", (tw, H), (255, 255, 255))
                both.paste(kf.crop((x, y, x + W, y + H)), (0, 0))
                both.paste(tile, (W, 0))
                tile = both
            d = ImageDraw.Draw(tile)
            box = d.textbbox((10, 8), sid, font=font)
            d.rectangle((box[0] - 6, box[1] - 4, box[2] + 6, box[3] + 4), fill=(255, 255, 255))
            d.text((10, 8), sid, font=font, fill=(0, 0, 0))
            d.rectangle((0, 0, tw - 1, H - 1), outline=(200, 200, 200))
            sheet.paste(tile, ((i % cols) * (tw + 24), (i // cols) * (H + 8)))
            print(f"{dataset}/{sid}", flush=True)
        sheet.save(out / f"gallery_{name}.jpg", quality=90)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
