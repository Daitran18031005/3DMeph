# docs/

Tài liệu đi kèm mã nguồn: kế hoạch, bằng chứng thí nghiệm, mã dựng slide, hình và bài báo tham khảo.

| Thư mục / file | Nội dung |
|---|---|
| [PLAN_v4.md](PLAN_v4.md) | kế hoạch triển khai v4 (ánh xạ đề cương → module, quy tắc dữ liệu, tiêu chí từng mốc) |
| [figures/](figures/) | hình dùng trong README (sơ đồ kiến trúc `kientruc_3dmeph.png`) |
| [evidence/](evidence/) | bằng chứng từng đợt thí nghiệm (bảng CSV, hình, README ghi quy tắc chọn đặt trước và kết quả): `m2_sfm` khoá ngưỡng keyframe, `m3_eval` đánh giá scene dev, `m4_improve` và `m4_validation` cải tiến và khoá tham số trên Validation, `m5_replica*` Replica, `m6_report_v2` phân tích cho báo cáo |
| [slides/](slides/) | mã dựng slide (`build_deck.py`, sơ đồ SVG, hình kết quả); file `.pptx` và `img/` sinh lại được nên không vào git |
| `papers/` | PDF các bài báo tham khảo, **không vào git** (bản quyền của nhà xuất bản, khoảng 270 MB). Có ở bản trên máy; bản clone dùng link ngoài ở bảng dưới |

Báo cáo và slide nộp nằm ngoài repo, ở `Docs/NopBai/` của thư mục làm việc `3D_Metric/`. Đề cương gốc là `Docs/TaiTao3D_Metric_3DMeph.pdf`, bản đính chính là `Docs/TaiTao3D_Metric_3DMeph_DinhChinh.pdf`. README trong repo trích đề cương theo **ĐC §x** (mục) và **(n)** (số công thức).

## Tài liệu tham khảo

Số thứ tự theo danh mục tài liệu tham khảo của báo cáo. Cột "PDF" mở file trong `docs/papers/` (chỉ có ở bản trên máy). Cột "Link" lấy đúng mã arXiv, DOI hoặc URL ghi trong báo cáo; bài nào báo cáo không ghi mã thì để trống.

| # | Bài | PDF | Link |
|---|---|---|---|
| 1 | Baruch et al., ARKitScenes, NeurIPS Datasets & Benchmarks 2021 | [ARKitscenes.pdf](papers/ARKitscenes.pdf) | [arXiv:2111.08897](https://arxiv.org/abs/2111.08897) |
| 2 | Schönberger & Frahm, Structure-from-motion revisited, CVPR 2016 | [COLMAP_sfm.pdf](papers/COLMAP_sfm.pdf) | |
| 3 | Schönberger et al., Pixelwise view selection for unstructured MVS, ECCV 2016 | [COLMAP_mvs.pdf](papers/COLMAP_mvs.pdf) | |
| 4 | Wang et al., VGGT: Visual geometry grounded transformer, CVPR 2025 | [VGGT.pdf](papers/VGGT.pdf) | [arXiv:2503.11651](https://arxiv.org/abs/2503.11651) |
| 5 | Dufera & Cai, ConfidentSplat, 2025 | [ConfidentSplat.pdf](papers/ConfidentSplat.pdf) | [arXiv:2509.16863](https://arxiv.org/abs/2509.16863) |
| 6 | Chen et al., GGPT: Geometry-grounded point transformer, 2026 | [GGPT.pdf](papers/GGPT.pdf) | [arXiv:2603.11174](https://arxiv.org/abs/2603.11174) |
| 7 | Tan et al., PlanarSplatting, CVPR 2025 | [PlanarSplatting.pdf](papers/PlanarSplatting.pdf) | [arXiv:2412.03451](https://arxiv.org/abs/2412.03451) |
| 8 | Jin et al., PlanarGS, NeurIPS 2025 | [PlanarGS.pdf](papers/PlanarGS.pdf) | [arXiv:2510.23930](https://arxiv.org/abs/2510.23930) |
| 9 | Straub et al., The Replica dataset, 2019 | [Replica.pdf](papers/Replica.pdf) | [arXiv:1906.05797](https://arxiv.org/abs/1906.05797) |
| 10 | Hartley & Zisserman, Multiple View Geometry in Computer Vision, 2nd ed., 2004 (sách) | — | |
| 11 | Lowe, Distinctive image features from scale-invariant keypoints, IJCV 2004 | [SIFT_Lowe_2004.pdf](papers/SIFT_Lowe_2004.pdf) | |
| 12 | Fischler & Bolles, Random sample consensus, Commun. ACM 1981 | [RANSAC_Fischler_Bolles_1981.pdf](papers/RANSAC_Fischler_Bolles_1981.pdf) | |
| 13 | Triggs et al., Bundle adjustment — A modern synthesis, 2000 | [Bundle_Adjustment.pdf](papers/Bundle_Adjustment.pdf) | |
| 14 | Vaswani et al., Attention is all you need, NeurIPS 2017 | [Attention_Is_All_You_Need_2017.pdf](papers/Attention_Is_All_You_Need_2017.pdf) | |
| 15 | Dosovitskiy et al., An image is worth 16×16 words (ViT), ICLR 2021 | [ViT_Dosovitskiy_2021.pdf](papers/ViT_Dosovitskiy_2021.pdf) | |
| 16 | Wang et al., DUSt3R, CVPR 2024 | [DUSt3R_2024.pdf](papers/DUSt3R_2024.pdf) | |
| 17 | Zhu et al., Trust3R, 2026 | [Trust3R.pdf](papers/Trust3R.pdf) | [arXiv:2605.19539](https://arxiv.org/abs/2605.19539) |
| 18 | Shen et al., FastVGGT, 2025 | [FastVGGT.pdf](papers/FastVGGT.pdf) | [arXiv:2509.02560](https://arxiv.org/abs/2509.02560) |
| 19 | Pan et al., Global structure-from-motion meets feedforward reconstruction, 2026 | [GLUEMAP.pdf](papers/GLUEMAP.pdf) | [arXiv:2605.26103](https://arxiv.org/abs/2605.26103) |
| 20 | Xiangli et al., Doppelgangers++, CVPR 2025 | [Doppelgangers++.pdf](papers/Doppelgangers++.pdf) | |
| 21 | Umeyama, Least-squares estimation of transformation parameters between two point patterns, IEEE TPAMI 1991 | [Umeyama.pdf](papers/Umeyama.pdf) | |
| 22 | Wang et al., LiDAR-VGGT, 2025 | [LiDAR-VGGT.pdf](papers/LiDAR-VGGT.pdf) | [arXiv:2511.01186](https://arxiv.org/abs/2511.01186) |
| 23 | Kazhdan et al., Poisson surface reconstruction, SGP 2006 | [Poisson_2006.pdf](papers/Poisson_2006.pdf) | [doi:10.2312/SGP/SGP06/061-070](https://doi.org/10.2312/SGP/SGP06/061-070) |
| 24 | Sturm et al., A benchmark for the evaluation of RGB-D SLAM systems, IROS 2012 | [TUM_RGBD_Sturm_2012.pdf](papers/TUM_RGBD_Sturm_2012.pdf) | |
| 25 | Leroy et al., Grounding image matching in 3D with MASt3R, ECCV 2024 | [MASt3R_2024.pdf](papers/MASt3R_2024.pdf) | [arXiv:2406.09756](https://arxiv.org/abs/2406.09756) |
| 26 | Keetha et al., MapAnything, 2025 | [MapAnything.pdf](papers/MapAnything.pdf) | [arXiv:2509.13414](https://arxiv.org/abs/2509.13414) |
| 27 | Piccinelli et al., UniDepthV2, 2025 | [UniDepthV2.pdf](papers/UniDepthV2.pdf) | [arXiv:2502.20110](https://arxiv.org/abs/2502.20110) |
| 28 | Hu et al., Metric3Dv2, IEEE TPAMI 2024 | [Metric3D_v2_2024.pdf](papers/Metric3D_v2_2024.pdf) | [arXiv:2404.15506](https://arxiv.org/abs/2404.15506) |
| 29 | Apple, 3D parametric room representation with RoomPlan, 2022 | — | [machinelearning.apple.com](https://machinelearning.apple.com/research/roomplan) |
