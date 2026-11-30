"""Vẽ lại các sơ đồ Chương 3 của báo cáo (Hình 3.1, 3.2, 3.4, 3.5) bằng SVG kèm ảnh thật của dữ liệu và đầu ra, kết xuất bằng Edge/Chrome không giao diện.

    python scripts/report_diagrams.py --assets <thư mục ảnh> --out <thư mục> [--app <ảnh app xem mô hình> --tape <ảnh thước dây>] [--skip-assets]

Chỉ đọc đầu ra pipeline đã có và dữ liệu mẫu; không chạy lại pipeline. Mọi con số trong sơ đồ đọc từ tệp của scene 42444738 hoặc ghi cố định theo
báo cáo (chia dữ liệu, số bảng).
"""

from __future__ import annotations

import argparse
import base64
import csv
import html
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for p in (REPO, REPO / "scripts", REPO / "docs" / "slides"):
    sys.path.insert(0, str(p))

from PIL import Image, ImageChops, ImageDraw, ImageFont  # noqa: E402

DEV = REPO / "data" / "scenes" / "arkitscenes" / "42444738"
SCENES = REPO / "data" / "scenes"
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"]

INK, GREY, LINE = "#1f2328", "#5f6773", "#3d444d"
BLUE, ORANGE, GREEN, PURPLE = "#1f5c99", "#b35309", "#3f6f2a", "#6b3fa0"


# ------------------------------------------------------------------ ảnh dùng trong sơ đồ
def make_assets(out: Path) -> None:
    import pipeline  # noqa: F401  (torch trước open3d)

    # isort: split
    import matplotlib.pyplot as plt
    import numpy as np
    import render_gallery as rg
    import report_scene_figures as sf
    import trimesh
    from render_results import read_ply

    from pipeline.common import config as cfgmod
    from pipeline.common.io import SceneLayout
    from pipeline.eval.variants import cloud_path

    out.mkdir(parents=True, exist_ok=True)
    cfg = cfgmod.load_config(REPO / "configs" / "default.yaml")
    sf.run("arkitscenes/42444738", out, out, cfg)                            # 42444738_{b,c,d,e,f,h}.png
    mesh = rg.render(DEV / "proposed" / "export" / "model.glb", turn=20.0, elev=45.0, size=(1600, 1200), shade=0.35, back=1.5)
    Image.fromarray(rg.crop_to_content(mesh, out=(960, 720))).save(out / "dev_mesh.png")

    lay = SceneLayout(DEV)
    frame = json.loads((lay.proposed / "export" / "measurements.json").read_text(encoding="utf-8"))["frame"]
    r = read_ply(cloud_path(lay, "proposed"))
    p = sf.to_model(np.c_[r["x"], r["y"], r["z"]].astype(np.float64), frame)
    g, pid = r["g"], r["plane_id"]
    m = sf.crop_mask(p, tuple(np.percentile(p, [1, 99], axis=0)))
    sel = np.flatnonzero(m)[sf.pick(int(m.sum()), 200000)]
    cols = plt.get_cmap("tab10")(np.where(pid >= 0, pid % 10, 9))
    cols[pid < 0] = (0.82, 0.82, 0.82, 1)
    for name in ("planes", "gate"):
        fig, ax = plt.subplots(figsize=(6, 4.6))
        if name == "planes":
            sf.top(ax, p[sel], cols[sel], s=0.35)
        else:
            sf.top(ax, p[sel], "#c4c4c4", s=0.35)
            sf.top(ax, p[m & (g > 0)], "#d62728", s=1.6)
        sf.save(fig, out / f"dev_{name}.png")

    # Replica: mesh GT có màu (đọc raw, chỉ để minh họa); Replica z lên → y lên
    raw = trimesh.load(REPO / "data" / "raw" / "replica" / "room_0" / "mesh.ply", process=False)
    v = np.asarray(raw.vertices)
    trimesh.Trimesh(np.c_[v[:, 0], v[:, 2], -v[:, 1]], raw.faces, vertex_colors=raw.visual.vertex_colors, process=False).export(out / "replica_gt.glb")
    gt = rg.render(out / "replica_gt.glb", turn=20.0, elev=50.0, size=(1600, 1200), shade=0.25, back=1.5)
    Image.fromarray(rg.crop_to_content(gt, out=(960, 720))).save(out / "replica_gt.png")
    (out / "replica_gt.glb").unlink()

    # ARKitScenes: đám mây laser Faro của một scene validation, nhìn từ trên (cắt theo quỹ đạo camera)
    from pipeline.eval.stage import gt_camera_centers

    a = SceneLayout(SCENES / "arkitscenes" / "45662981")
    f = read_ply(a.faro / "faro_scene_frame.ply")
    xyz = np.c_[f["x"], f["y"], f["z"]]
    cams = np.array(list(gt_camera_centers(a).values()))
    lo, hi = np.percentile(cams, 1, axis=0) - 2.0, np.percentile(cams, 99, axis=0) + 2.0
    keep = np.all((xyz >= lo) & (xyz <= hi), axis=1) & (xyz[:, 2] < np.median(cams[:, 2]) + 0.4)     # hệ scene ARKit: z lên
    q = xyz[keep]
    q = q[sf.pick(len(q), 250000)]
    fig, ax = plt.subplots(figsize=(6, 4.6))
    c = np.c_[f["red"], f["green"], f["blue"]][keep] / 255.0 if "red" in f else None
    o = np.argsort(q[:, 2])
    ax.scatter(q[o, 0], q[o, 1], c=q[o, 2], cmap="viridis", s=0.12, linewidths=0, rasterized=True) if c is None else None
    ax.set_aspect("equal")
    ax.axis("off")
    sf.save(fig, out / "faro_45662981.png")

    # đoạn mốc thật của scene phát triển: hai đầu mút người chấm trên keyframe (observations_2d)
    anchor = json.loads((DEV / "ground_truth" / "scale_anchor.json").read_text(encoding="utf-8"))
    pair = Image.new("RGB", (968, 640), "white")
    font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 56)
    for k, (end, view) in enumerate((("a", 64), ("b", 43))):
        obs = next(o for o in anchor["observations_2d"] if o["view"] == view and o["endpoint"] == end)
        im = Image.open(DEV / "frames" / "keyframes" / f"{view:04d}.jpg").convert("RGB")
        d = ImageDraw.Draw(im)
        u, v = obs["uv"]
        d.ellipse((u - 17, v - 17, u + 17, v + 17), fill="#ffd400", outline="black", width=4)
        d.text((u + 26, v - 34), end.upper(), font=font, fill="#ffd400", stroke_width=4, stroke_fill="black")
        pair.paste(im, (k * 488, 0))
    pair.save(out / "anchor.png")

    # keyframe mẫu
    def copy(src: Path, name: str) -> None:
        im = Image.open(src).convert("RGB")
        im.thumbnail((900, 900))
        im.save(out / name, quality=90)

    rows = list(csv.DictReader((DEV / "metadata" / "keyframes.csv").open(encoding="utf-8")))
    order = sorted(rows, key=lambda x: float(x["q_blur"]))
    copy(DEV / "frames" / "keyframes" / f"{int(order[0]['view_id']):04d}.jpg", "kf_blur.jpg")
    copy(DEV / "frames" / "keyframes" / f"{int(order[-1]['view_id']):04d}.jpg", "kf_sharp.jpg")
    for k, i in enumerate((4, 22, 40, 58, 74)):
        copy(DEV / "frames" / "keyframes" / f"{i:04d}.jpg", f"kf_dev{k}.jpg")
    picks = {"arkit_a.jpg": ("arkitscenes/45662981", 0.35), "arkit_b.jpg": ("arkitscenes/42897566", 0.5), "self_a.jpg": ("self_collected/smi_a_4127", 0.5),
             "self_b.jpg": ("self_collected/smi_a_4169", 0.55), "self_c.jpg": ("self_collected/smi_a_4206", 0.5)}
    for name, (sid, frac) in picks.items():
        kfs = sorted((SCENES / sid / "frames" / "keyframes").glob("*.jpg"))
        copy(kfs[int(frac * (len(kfs) - 1))], name)
    for name, (sid, i) in {"replica_a.jpg": ("room_0", 10), "replica_b.jpg": ("office_0", 150)}.items():
        copy(SCENES / "replica" / sid / "raw" / "capture" / "frames" / f"{i:06d}.jpg", name)


# ------------------------------------------------------------------ SVG
def data_uri(path: Path, w: float, h: float, fit: str, bg: str = "white") -> str:
    """Ảnh → data URI đúng tỉ lệ ô (w, h): `cover` cắt giữa cho đầy ô, `contain` bỏ viền trắng rồi đệm màu `bg`."""
    im = Image.open(path).convert("RGB")
    if fit == "contain":
        box = ImageChops.difference(im, Image.new("RGB", im.size, "white")).point(lambda v: 255 if v > 8 else 0).getbbox()
        im = im.crop(box) if box else im
    tw, th = int(w * 3), int(h * 3)
    k = (max if fit == "cover" else min)(tw / im.width, th / im.height)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    canvas = Image.new("RGB", (tw, th), bg)
    canvas.paste(im, ((tw - im.width) // 2, (th - im.height) // 2))
    buf = io.BytesIO()
    canvas.save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


class Svg:
    def __init__(self, w: int, h: int):
        self.w, self.h, self.items = w, h, []

    def rect(self, x, y, w, h, stroke=LINE, fill="white", sw=1.6, rx=3, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.items.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def text(self, x, y, s, size=22, color=INK, anchor="start", bold=False, italic=False):
        size += 2 if size <= 19 else 0                    # hình in rộng 16 cm: nâng các cỡ chữ nhỏ cho đọc được
        st = (' font-weight="700"' if bold else "") + (' font-style="italic"' if italic else "")
        self.items.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}"{st}>{html.escape(s)}</text>')

    def image(self, x, y, w, h, path: Path, fit="cover", border=True, bg="white"):
        self.items.append(f'<image x="{x}" y="{y}" width="{w}" height="{h}" href="{data_uri(path, w, h, fit, bg)}"/>')
        if border:
            self.rect(x, y, w, h, stroke="#9aa1aa", fill="none", sw=1, rx=0)

    def arrow(self, pts, color=LINE, sw=2.2, dash=None):
        d = "M " + " L ".join(f"{x} {y}" for x, y in pts)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.items.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" marker-end="url(#a{color[1:]})"{da}/>')

    def line(self, x1, y1, x2, y2, color=LINE, sw=2, dash=None):
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.items.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{da}/>')

    def circle(self, x, y, r, fill=INK, stroke="none", sw=1.5):
        self.items.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def raw(self, s):
        self.items.append(s)

    def render(self, out: Path, scale: float = 2.2) -> None:
        marks = "".join(f'<marker id="a{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto">'
                        f'<path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker>' for c in (LINE, BLUE, ORANGE, GREEN, PURPLE, GREY))
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
               f'font-family="Arial, Helvetica, sans-serif"><defs>{marks}</defs><rect width="100%" height="100%" fill="white"/>{"".join(self.items)}</svg>')
        browser = next(b for b in BROWSERS if Path(b).is_file())
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            page = Path(tmp) / "f.html"
            page.write_text(f'<!doctype html><meta charset="utf-8"><body style="margin:0;overflow:hidden">{svg}</body>', encoding="utf-8")
            shot = Path(tmp) / "f.png"
            subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={Path(tmp) / 'profile'}",
                            f"--force-device-scale-factor={scale}", f"--window-size={self.w},{self.h}", f"--screenshot={shot}", page.as_uri()],
                           check=True, timeout=120, capture_output=True)
            shutil.copy(shot, out)


def card(s: Svg, x, y, w, h, num, title, color, img: Path, note: str, tag: str = "", fit="contain"):
    """Thẻ một stage: dải tiêu đề có số, ảnh đầu ra thật, tên tệp ra."""
    s.rect(x, y, w, h, stroke=color, sw=1.8)
    s.circle(x + 24, y + 25, 15, fill=color)
    s.text(x + 24, y + 32, str(num), 20, "white", "middle", bold=True)
    s.text(x + 48, y + 33, title, 22, color, bold=True)
    if tag:
        s.rect(x + w - 62, y + 12, 50, 26, stroke=color, fill=color if tag == "GPU" else "white", sw=1.2, rx=4)
        s.text(x + w - 37, y + 31, tag, 16, "white" if tag == "GPU" else color, "middle", bold=True)
    s.image(x + 10, y + 50, w - 20, h - 86, img, fit=fit, border=False)
    s.text(x + w / 2, y + h - 13, note, 18, GREY, "middle")


# ------------------------------------------------------------------ Hình 3.1
def fig_architecture(a: Path, app: Path, out: Path) -> None:
    s = Svg(1400, 1212)
    # triển khai
    s.text(20, 32, "(a) Triển khai", 25, bold=True)
    s.rect(20, 48, 380, 232, stroke=LINE)
    s.text(36, 78, "Điện thoại Android (Unity, ARCore)", 20, bold=True)
    for k in range(3):
        s.image(36 + k * 118, 92, 108, 144, a / f"kf_dev{k}.jpg")
    s.text(210, 265, "quay video, lấy pose AR; tỷ lệ: ar | tape", 17, GREY, "middle")
    s.rect(560, 74, 300, 180, stroke=PURPLE, fill="#f6f2fb")
    s.text(710, 110, "Máy chủ FastAPI", 23, PURPLE, "middle", bold=True)
    for k, t in enumerate(("POST /jobs", "GET /jobs/{id}", "GET /jobs/{id}/result", "hàng đợi 1 việc (GPU 8 GB)")):
        s.text(710, 145 + k * 29, t, 18, INK, "middle")
    s.rect(1010, 48, 370, 232, stroke=LINE)
    s.text(1026, 78, "Xem mô hình, đo hai điểm", 20, bold=True)
    s.image(1026, 90, 338, 156, app, fit="contain", bg="#2e2e33")
    s.text(1195, 267, "khoảng cách tính theo mét", 17, GREY, "middle")
    s.arrow([(400, 140), (558, 140)], PURPLE)
    s.text(479, 128, "capture.zip", 18, PURPLE, "middle")
    s.arrow([(860, 140), (1008, 140)], PURPLE)
    s.text(934, 128, "model.glb", 18, PURPLE, "middle")
    s.arrow([(710, 254), (710, 318)], PURPLE)
    s.text(722, 297, "chạy pipeline", 18, PURPLE)
    # pipeline
    s.text(20, 322, "(b) Pipeline chín stage trên máy GPU", 25, bold=True)
    s.text(1380, 322, "python -m pipeline.run  ·  các stage giao tiếp qua tệp", 18, GREY, "end")
    s.rect(10, 336, 1380, 812, stroke=GREY, fill="none", sw=1.4, dash="7 6")
    W, H = 290, 240
    xs = [28, 376, 724, 1082]
    y1, y2, y3 = 356, 616, 892
    card(s, xs[0], 486, W, H, 1, "keyframe", LINE, a / "42444738_kf.png", "40–80 ảnh chọn từ video", "CPU")
    card(s, xs[1], y1, W, H, 2, "SfM (COLMAP)", BLUE, a / "42444738_b.png", "pose camera, điểm thưa", "GPU")
    card(s, xs[2], y1, W, H, 3, "MVS (COLMAP)", BLUE, a / "42444738_c.png", "đám mây dày, σ_depth", "GPU")
    card(s, 550, y2, W, H, 4, "VGGT", ORANGE, a / "42444738_d.png", "point map, độ tin cậy", "GPU")
    card(s, xs[3], 486, 292, H, 5, "align", LINE, a / "anchor.png", "Sim(3); mốc A–B → mét", "CPU")
    card(s, xs[3], y3, 292, H, 6, "fuse", GREEN, a / "42444738_e.png", "trọng số từ sáu tín hiệu", "CPU")
    card(s, xs[2], y3, W, H, 7, "gate", GREEN, a / "dev_planes.png", "làm phẳng có điều kiện", "CPU")
    card(s, xs[1], y3, W, H, 8, "export", GREEN, a / "dev_mesh.png", "model.glb theo mét", "CPU")
    # nối
    s.arrow([(173, 486), (173, 476), (173, 458), (374, 458)], BLUE)
    s.arrow([(666, 476), (722, 476)], BLUE)
    s.arrow([(173, 726), (173, 760), (548, 760)], ORANGE)
    s.arrow([(1014, 476), (1048, 476), (1048, 560), (1080, 560)], BLUE)
    s.arrow([(840, 736), (1048, 736), (1048, 660), (1080, 660)], ORANGE)
    s.arrow([(1228, 726), (1228, 890)], LINE)
    s.arrow([(1082, 1012), (1016, 1012)], GREEN)
    s.arrow([(724, 1012), (668, 1012)], GREEN)
    s.text(190, 448, "nhánh hình học", 18, BLUE)
    s.text(190, 786, "nhánh học sâu", 18, ORANGE)
    s.rect(28, 922, 290, 180, stroke=GREY, fill="#f5f5f5", dash="6 5")
    s.circle(52, 947, 15, fill=GREY)
    s.text(52, 954, "9", 20, "white", "middle", bold=True)
    s.text(76, 955, "eval", 22, GREY, bold=True)
    for k, t in enumerate(("chỉ khi có ground truth", "(laser Faro, mesh Replica):", "Acc, Comp, Chamfer, F-score,", "sai số chiều dài")):
        s.text(173, 996 + k * 28, t, 18, GREY, "middle")
    s.arrow([(374, 1012), (320, 1012)], GREY, dash="6 5")
    for k, t in enumerate(("Ảnh từ scene ARKitScenes 42444738, quay bằng iPad (dùng thay gói quay điện thoại khi kiểm chức năng); ô xem mô hình là bản Windows.",
                           "Nhãn GPU / CPU cho biết nơi khối tính chính chạy; mốc A–B của scene này dài 2,4105 m (lấy từ laser Faro).")):
        s.text(20, 1174 + k * 24, t, 17, GREY)
    s.render(out)


# ------------------------------------------------------------------ Hình 3.2
def fig_datasets(a: Path, tape: Path, out: Path) -> None:
    s = Svg(1400, 940)
    s.text(215, 34, "Dữ liệu mẫu", 22, GREY, "middle", bold=True)
    s.text(1070, 34, "Chia tập và nơi sử dụng trong báo cáo", 22, GREY, "middle", bold=True)
    bands = [
        ("ARKitScenes", "40 scene có laser Faro, chia theo venue (seed 42)", BLUE,
         [("arkit_a.jpg", "ảnh RGB iPad", "cover"), ("arkit_b.jpg", "ảnh RGB iPad", "cover"), ("faro_45662981.png", "laser Faro (tham chiếu)", "contain")],
         [("Train: 29 scene (scene phát triển 42444738)", "minh họa pipeline, Mục 4.2"),
          ("Validation: 6 scene, khóa ngưỡng; 5 dùng được", "Bảng 4.5, 4.6, 4.9, 4.10"),
          ("Held-out: 5 + 1 bổ sung; đánh giá 4, chạy một lần", "Bảng 4.3, 4.4, 4.12")]),
        ("Replica", "10 scene đã chạy; ảnh render từ mesh quét của phòng thật", PURPLE,
         [("replica_a.jpg", "ảnh render room_0", "cover"), ("replica_b.jpg", "ảnh render office_0", "cover"), ("replica_gt.png", "mesh chuẩn (tham chiếu)", "contain")],
         [("Dev: hotel_0, frl_apartment_0", "chọn cấu hình bộ dò mặt phẳng mở rộng"),
          ("Test: 8 scene (room_0–2, office_0–4)", "Bảng 4.11, 4.14–4.16")]),
        ("SMI-3D (tự thu)", "10 video điện thoại ở 5 không gian, hai đợt quay", GREEN,
         [("self_a.jpg", "phòng ngủ", "cover"), ("self_b.jpg", "bếp", "cover"), (str(tape), "thước dây tham chiếu", "cover")],
         [("8 video đo được (4152 bị từ chối, 4207 SfM sai)", "Bảng 4.7, 4.8, 4.13"),
          ("Mỗi video: 1 đoạn mốc đổi mét, còn lại để chấm", "53 / 72 đoạn kiểm tra đo được")]),
    ]
    y = 52
    for name, sub, color, imgs, uses in bands:
        s.rect(12, y, 1376, 282, stroke=color, fill="white", sw=1.6)
        s.rect(12, y, 9, 282, stroke=color, fill=color, rx=0)
        s.text(38, y + 34, name, 26, color, bold=True)
        s.text(38, y + 62, sub, 18, GREY)
        for k, (f, cap, fit) in enumerate(imgs):
            x = 38 + k * 214
            s.image(x, y + 80, 200, 160, Path(f) if Path(f).is_absolute() else a / f, fit=fit)
            s.text(x + 100, y + 265, cap, 17, INK, "middle")
        n = len(uses)
        bh = 70 if n == 3 else 84
        gap = (282 - n * bh) / (n + 1)
        for k, (head, use) in enumerate(uses):
            by = y + gap + k * (bh + gap)
            s.rect(790, by, 580, bh, stroke=color, fill="#fafbfc", sw=1.3)
            s.text(806, by + bh / 2 - 6, head, 20, INK, bold=True)
            s.text(806, by + bh / 2 + 22, "→ " + use, 19, color)
            s.arrow([(690, y + 160), (736, y + 160), (736, by + bh / 2), (788, by + bh / 2)], color, sw=1.8)
        y += 296
    s.render(out)


# ------------------------------------------------------------------ Hình 3.4
def fig_keyframes(a: Path, out: Path) -> None:
    st = json.loads((DEV / "raw" / "source.json").read_text(encoding="utf-8"))["stats"]
    rows = list(csv.DictReader((DEV / "metadata" / "keyframes.csv").open(encoding="utf-8")))
    q = sorted(float(x["q_blur"]) for x in rows)
    n_chunks = int(json.loads((DEV / "proposed" / "alignment" / "align_result.json").read_text(encoding="utf-8"))["n_chunks"])   # thư mục còn tệp chunk cũ đã bị loại
    de = lambda n: f"{n:,}".replace(",", ".")                                    # noqa: E731
    s = Svg(1400, 690)
    s.text(20, 34, "Video đầu vào (iPad)", 22, bold=True)
    for k in range(5):
        s.image(20 + k * 46, 52 + k * 9, 150, 200, a / f"kf_dev{k}.jpg")
    s.text(187, 322, f"{de(st['n_frames'])} khung, khoảng 60 s", 20, INK, "middle")
    steps = [("Lấy mẫu", f"{st['fps']:g} khung/giây", st["n_candidates"], ""),
             ("Lọc mờ", f"q_blur ≥ {st['q_drop']:.2f}".replace(".", ","), st["n_after_blur"], f"bỏ {st['n_candidates'] - st['n_after_blur']}"),
             ("Lọc phơi sáng", f"q_exposure ≥ {st['exposure_q_drop']:.1f}".replace(".", ","), st["n_after_exposure"], f"bỏ {st['n_after_blur'] - st['n_after_exposure']}"),
             ("Lọc chồng lấp", f"{st['overlap_min']:.2f}–{st['overlap_max']:.2f}".replace(".", ","), st["n_after_overlap"], f"bỏ {st['n_after_exposure'] - st['n_after_overlap']}"),
             ("Chọn keyframe", "SfM, 40 ≤ N ≤ 80", len(rows), "")]
    x = 430
    s.arrow([(386, 165), (x - 4, 165)])
    for k, (title, rule, n, drop) in enumerate(steps):
        last = k == len(steps) - 1
        color = ORANGE if last else BLUE
        s.rect(x, 96, 164, 138, stroke=color, fill="#fbfcfe", sw=1.7)
        s.text(x + 82, 124, title, 18, color, "middle", bold=True)
        s.text(x + 82, 150, rule, 17, GREY, "middle")
        s.text(x + 82, 202, str(n), 44, INK, "middle", bold=True)
        s.text(x + 82, 224, "keyframe" if last else "khung", 16, GREY, "middle")
        if drop:
            s.text(x + 82, 260, drop + " khung", 17, "#a4262c", "middle", italic=True)
        if not last:
            s.arrow([(x + 164, 165), (x + 194, 165)])
        x += 196
    # ví dụ điểm nét
    s.text(430, 316, "Ví dụ điểm độ nét trên hai khung được giữ", 19, bold=True)
    for k, (f, lab, v) in enumerate((("kf_blur.jpg", "thấp nhất còn giữ", q[0]), ("kf_sharp.jpg", "nét", q[-1]))):
        bx = 430 + k * 220
        s.image(bx, 334, 150, 200, a / f)
        s.text(bx + 75, 560, f"q_blur = {v:.2f}".replace(".", ","), 19, INK, "middle", bold=True)
        s.text(bx + 75, 586, lab, 17, GREY, "middle")
    # chunk VGGT
    s.arrow([(1296, 234), (1296, 366)], ORANGE)
    s.text(900, 398, f"VGGT: {n_chunks} chunk, mỗi chunk tối đa 12 ảnh, gối 2 ảnh", 20, ORANGE, bold=True)
    x0, wf = 900, 480 / 80
    for k in range(n_chunks):
        views = json.loads((DEV / "proposed" / "alignment" / f"chunk_{k:02d}_sim3.json").read_text(encoding="utf-8"))["views"]
        yy = 420 + k * 24
        s.rect(x0 + views[0] * wf, yy, len(views) * wf - 1, 17, stroke=ORANGE, fill="#f8e1c8", sw=1.2, rx=2)
        s.text(x0 + views[0] * wf + len(views) * wf / 2, yy + 14, f"{views[0]}–{views[-1]}", 13, INK, "middle")
    s.line(x0, 626, x0 + 480, 626, GREY, 1.4)
    for t in (0, 20, 40, 60, 79):
        s.line(x0 + t * wf, 626, x0 + t * wf, 634, GREY, 1.4)
        s.text(x0 + t * wf, 654, str(t), 15, GREY, "middle")
    s.text(x0 + 240, 678, "chỉ số keyframe", 16, GREY, "middle")
    s.render(out)


# ------------------------------------------------------------------ Hình 3.5
def fig_gate(a: Path, out: Path) -> None:
    g = json.loads((DEV / "proposed" / "plane_refinement" / "gate_result.json").read_text(encoding="utf-8"))
    pc = lambda v, n=1: f"{100 * v:.{n}f}%".replace(".", ",")                    # noqa: E731
    c = g["condition_pass_fraction"]
    s = Svg(1400, 700)
    s.text(150, 34, "Đầu vào", 22, GREY, "middle", bold=True)
    s.image(16, 52, 270, 220, a / "42444738_e.png", fit="contain")
    s.text(151, 298, "điểm sau fusion P_k, trọng số w_k", 17, INK, "middle")
    s.arrow([(151, 312), (151, 352)])
    s.image(16, 356, 270, 220, a / "dev_planes.png", fit="contain")
    s.text(151, 602, f"RANSAC: {g['n_planes']} mặt phẳng", 17, INK, "middle")
    s.text(151, 627, f"{g['n_struct_planes']} mặt sàn, tường, trần", 17, INK, "middle")
    s.text(560, 34, "Bốn điều kiện (tỷ lệ điểm thỏa riêng lẻ)", 22, GREY, "middle", bold=True)
    conds = [("Gần mặt phẳng", "r_k = |nᵀP_k + d| < τ_r = 5 cm", pc(c["r<tau_r"])),
             ("Cùng hướng pháp tuyến", "θ_k < τ_n = 15°", pc(c["theta<tau_n"])),
             ("Đủ tin cậy", "w_k > τ_w = 0,5", pc(c["w_k>tau_w"])),
             ("Mặt cấu trúc", "k ∈ S = {sàn, tường, trần}", f"{g['n_struct_planes']}/{g['n_planes']} mặt")]
    for k, (head, rule, val) in enumerate(conds):
        y = 60 + k * 140
        s.rect(350, y, 420, 108, stroke=BLUE, fill="#f7faff", sw=1.6)
        s.text(372, y + 40, head, 21, BLUE, bold=True)
        s.text(372, y + 78, rule, 20, INK)
        s.text(752, y + 40, val, 22, INK, "end", bold=True)
        s.arrow([(290, 330), (318, 330), (318, y + 54), (348, y + 54)], GREY, sw=1.7)
        s.arrow([(770, y + 54), (796, y + 54), (796, 330), (814, 330)], BLUE, sw=1.7)
    s.circle(854, 330, 40, fill="white", stroke=INK, sw=2.4)
    s.text(854, 338, "VÀ", 24, INK, "middle", bold=True)
    s.arrow([(854, 290), (854, 190), (938, 190)], GREEN, sw=2.4)
    s.text(862, 250, "g_k = 1", 17, GREEN, bold=True)
    s.arrow([(854, 370), (854, 566), (938, 566)], "#5f6773", sw=2.4)
    s.text(862, 480, "g_k = 0", 17, GREY, bold=True)
    s.rect(940, 52, 444, 400, stroke=GREEN, fill="#f6fbf3", sw=1.8)
    s.text(962, 88, f"Đạt: {pc(g['frac_gate_pass'], 2)} số điểm", 22, GREEN, bold=True)
    s.text(962, 120, "P′_k = P_k − α (nᵀP_k + d) n,   α = 0,5", 20, INK)
    # sơ đồ hình học: mặt phẳng, điểm trước và sau khi kéo
    s.line(990, 236, 1366, 236, INK, 2.6)
    s.text(1366, 258, "mặt phẳng (n, d)", 16, GREY, "end")
    s.line(1100, 150, 1100, 236, GREY, 1.4, dash="5 5")
    s.circle(1100, 150, 8, fill=INK)
    s.circle(1100, 193, 8, fill="white", stroke=GREEN, sw=3)
    s.arrow([(1100, 159), (1100, 183)], GREEN, sw=2.4)
    s.text(1114, 155, "P_k", 18, INK)
    s.text(1114, 199, "P′_k (đi nửa đường)", 18, GREEN)
    s.arrow([(1352, 236), (1352, 172)], INK, sw=1.8)
    s.text(1362, 186, "n", 18, INK, italic=True)
    s.line(1054, 150, 1070, 150, INK, 1.2)
    s.line(1054, 236, 1070, 236, INK, 1.2)
    s.line(1062, 150, 1062, 236, INK, 1.2)
    s.text(1052, 199, "r_k", 18, INK, "end")
    s.image(962, 272, 210, 164, a / "dev_gate.png", fit="contain", border=False)
    d = g["displacement_cm"]
    for k, t in enumerate(("điểm đạt tô đỏ", f"dịch trung vị {d['median_of_passed']:.1f} cm".replace(".", ","), f"tối đa {d['max']:.2f} cm".replace(".", ","))):
        s.text(1188, 326 + k * 34, t, 18, INK)
    s.rect(940, 510, 444, 112, stroke=GREY, fill="#f6f6f6", sw=1.6)
    s.text(962, 552, "Không đạt: giữ nguyên tọa độ", 22, INK, bold=True)
    s.text(962, 590, "điểm vẫn nằm trong đám mây đầu ra", 18, GREY)
    s.text(16, 682, "Số liệu của scene ARKitScenes 42444738.", 17, GREY)
    s.render(out)


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--assets", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--app", help="ảnh màn hình app đang đo (cho Hình 3.1)")
    ap.add_argument("--tape", help="ảnh đo thước dây (cho Hình 3.1, 3.2)")
    ap.add_argument("--skip-assets", action="store_true")
    a = ap.parse_args(argv)
    assets, out = Path(a.assets).resolve(), Path(a.out).resolve()
    if not a.skip_assets:
        make_assets(assets)
    # khối keyframe của Hình 3.1: lưới 2×2 ảnh thật
    grid = Image.new("RGB", (4 * 300 + 18, 400), "white")
    for k in range(4):
        grid.paste(Image.open(assets / f"kf_dev{k}.jpg").resize((300, 400)), (k * 306, 0))
    grid.save(assets / "42444738_kf.png")
    out.mkdir(parents=True, exist_ok=True)
    tape = Path(a.tape).resolve()
    fig_architecture(assets, Path(a.app).resolve(), out / "c3_1_kientruc_v2.png")
    panel = Image.open(tape)
    w, h = panel.size
    panel.crop((int(0.04 * w), int(0.06 * h), int(0.6 * w), int(0.47 * h))).save(assets / "tape_a.png")   # ô (a): chỉ cuộn thước
    fig_datasets(assets, assets / "tape_a.png", out / "c3_4_chiadulieu_v4.png")
    fig_keyframes(assets, out / "c3_2_keyframe_v2.png")
    fig_gate(assets, out / "c3_3_gate_v2.png")
    print("đã ghi 4 sơ đồ vào", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
