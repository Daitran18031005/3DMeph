"""Hệ số mét của B2: trung vị theo view của trung vị pixel D_prior / d_VGGT, bỏ pixel tin cậy thấp và view thiếu pixel."""

import numpy as np
import pytest

from pipeline.common.errors import StageError
from pipeline.eval.b2 import prior_scale, ratio_by_distance


def test_prior_scale_trung_vi_bo_pixel_kem_tin_cay_va_view_thieu():
    d = np.linspace(1.0, 2.0, 400)
    good = np.ones(400)
    bad_conf = np.r_[np.ones(200), np.zeros(200)]
    wrong = np.r_[3.0 * d[:200], 100.0 * d[200:]]                        # nửa sau sai nhưng c_model = 0
    s, per_view = prior_scale([(2.0 * d, d, good), (3.0 * d, d, good), (wrong, d, bad_conf), (9.0 * d, d, np.zeros(400))], c_min=0.5)
    assert s == pytest.approx(3.0) and per_view.tolist() == pytest.approx([2.0, 3.0, 3.0])


def test_ratio_by_distance_chia_theo_trung_binh_nhan_va_bo_khoang_it_pixel():
    d = np.r_[np.full(200, 0.5), np.full(200, 2.5), np.full(20, 5.0)]
    prior = d * np.r_[np.full(200, 2.0), np.full(200, 2.4), np.full(20, 2.0)]
    out = ratio_by_distance([(prior, d, np.ones(420))], scale=2.0, c_min=0.5)
    assert [x["n_pixels"] for x in out] == [0, 200, 0, 220]                     # √(1·0,5·2) = 1 m; √(6·2,5·2) ≈ 5,5 m
    assert out[1]["median_ratio"] == pytest.approx(1.0) and out[3]["median_ratio"] == pytest.approx(1.2)
    assert out[0]["median_ratio"] is None


def test_prior_scale_loi_khi_khong_view_nao_du_pixel():
    d = np.ones(50)
    with pytest.raises(StageError):
        prior_scale([(d, d, d)], c_min=0.5)
