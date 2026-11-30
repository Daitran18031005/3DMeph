"""Logic nhỏ của các script cho báo cáo (nhóm lớp Replica, đoạn test tự thu, cặp điểm mối nối B1, màu ảnh render)."""
import base64
import io
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import b1_chunk_links as bl  # noqa: E402
import diag_eval_region as dr  # noqa: E402
import render_gallery as rg  # noqa: E402
import replica_class_errors as rc  # noqa: E402
import report_diagrams as dg  # noqa: E402
import report_length_fill as lf  # noqa: E402
import report_scene_figures as sf  # noqa: E402
import selfcollected_variants as sv  # noqa: E402


def test_nhom_lop_va_tam_giac(tmp_path):
    assert [rc.group_of(n) for n in ("wall", "floor", "ceiling", "window", "chair", "undefined")] == [0, 1, 2, 3, 4, -1]
    # 3 mặt tứ giác: mặt 0 thuộc lá con của "wall", mặt 2 thuộc "chair", mặt 1 không có nhãn
    meta = [{"id": 1, "class": "wall", "numPrimitives": 0, "parent": ""}, {"id": 2, "class": "other-leaf", "numPrimitives": 1, "parent": "1"},
            {"id": 3, "class": "chair", "numPrimitives": 1, "parent": ""}]
    (tmp_path / "semantic.json").write_text(json.dumps({"segmentation": meta}), encoding="utf-8")
    np.array([0, 2], dtype=np.uint64).tofile(tmp_path / "semantic.bin")
    assert rc.triangle_groups(tmp_path, 6).tolist() == [0, -1, 4, 0, -1, 4]


def test_doan_test_bo_moc(tmp_path):
    p = tmp_path / "measurements.csv"
    p.write_text("id,type,ground_truth_m,used_as_anchor,endpoints/notes\nS01,d,1.5,0,a\nS02,d,2.0,1,b\n", encoding="utf-8")
    assert [(s["id"], s["gt_m"]) for s in sv.segments(p)] == [("S01", 1.5)]


def test_cap_diem_moi_noi():
    pts = np.zeros((2, 1, 3, 3))
    conf = np.array([[[0.9, 0.9, 0.1]], [[0.9, 0.9, 0.9]]])
    # ảnh gối là view 5: chunk trước (chỉ số 1) và chunk sau (chỉ số 0) -> chỉ pixel cả hai ≥ 0,5
    assert bl.link_pairs([4, 5], pts, conf, [5, 6], pts, conf, 0.5) == 2


def test_gop_doan_do_chieu_dai():
    rows = [{"valid": True, "err_m": 0.01, "nn_a_m": 0.0, "nn_b_m": 0.0}, {"valid": True, "err_m": 0.07, "nn_a_m": 0.0, "nn_b_m": 0.0},
            {"valid": False, "err_m": None, "nn_a_m": 0.2, "nn_b_m": 0.0}, {"valid": False, "err_m": None, "nn_a_m": 0.2, "nn_b_m": 0.2}]
    m = lf.summarize(rows)
    assert (m["n_test"], m["n_valid"], m["n_lt5"], m["one_end"], m["both_ends"], m["other"]) == (4, 2, 1, 1, 1, 0)
    assert abs(m["mae_cm"] - 4.0) < 1e-9 and abs(m["median_cm"] - 4.0) < 1e-9


def test_he_mo_hinh_va_cat_phong():
    frame = {"rotation_from_colmap_metric": [[1, 0, 0], [0, 0, 1], [0, -1, 0]], "translation": [0.0, 1.0, 0.0]}
    assert sf.to_model(np.array([[2.0, 3.0, 4.0]]), frame).tolist() == [[2.0, 5.0, -3.0]]      # x_model = R·x + t
    box = (np.zeros(3), np.array([1.0, 2.0, 1.0]))
    p = np.array([[0.5, 0.1, 0.5], [0.5, 1.9, 0.5], [5.0, 0.1, 0.5]])
    assert sf.crop_mask(p, box).tolist() == [True, True, False]
    assert sf.crop_mask(p, box, 0.5).tolist() == [True, False, False]                          # bỏ phần trên cao


def test_ly_do_gt_bi_loai():
    far, nomargin = np.array([True, False, False, False]), np.array([True, True, False, False])
    assert dr.reasons(far, nomargin) == {"too_far": 1, "image_edge": 1, "occluded_or_outside": 2}


def test_so_do_giu_ti_le_va_nen(tmp_path):
    from PIL import Image

    Image.new("RGB", (100, 50), (10, 20, 30)).save(tmp_path / "a.png")
    uri = dg.data_uri(tmp_path / "a.png", 40, 40, "contain", bg="#ff0000")
    im = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1]))).convert("RGB")
    assert im.size == (120, 120)                                                            # 3× ô, đúng tỉ lệ ô
    assert im.getpixel((60, 5))[0] > 200 and im.getpixel((60, 60))[2] < 80                   # nền đỏ trên/dưới, ảnh ở giữa


def test_mau_noi_suy_barycentric():
    colors = np.array([[10, 0, 0], [0, 20, 0], [0, 0, 40]], dtype=np.uint8)
    uv = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.5, 0.5]])
    out = rg.vertex_color(colors, np.array([[0, 1, 2]]), np.zeros(4, dtype=np.int64), uv)
    assert out.tolist() == [[10, 0, 0], [0, 20, 0], [0, 0, 40], [0, 10, 20]]
