# pipeline/

Lõi kỹ thuật của 3DMeph: hai nhánh độc lập (COLMAP hình học và VGGT học sâu), sau đó căn, đổi mét, hợp nhất, làm phẳng có cổng, xuất mesh và đánh giá. `run.py` điều phối chín stage. Mỗi module có README riêng gồm vai trò, input/output, công thức, tham số, cách chạy, test vector và lỗi thường gặp. Công thức chi tiết nằm ở README từng module, không lặp lại ở đây.

| Thư mục | Stage | Làm gì |
|---|---|---|
| [keyframe](keyframe/README.md) | `keyframe` | đọc zip ARKit, video điện thoại hoặc gói quay của app; xoay đứng, lọc mờ/phơi sáng/chồng lấp; `q_blur`, `q_exposure` |
| [colmap](colmap/README.md) | `sfm`, `mvs` | COLMAP CLI: SfM trên tập dày rồi chọn 40–80 keyframe đã đăng ký, MVS; tín hiệu `e_reproj`, `σ_depth`; B0 theo mét |
| [vggt](vggt/README.md) | `vggt` | VGGT-1B theo chunk (đỉnh VRAM 6.021 MiB với chunk 12 ảnh); `c_model` |
| [alignment](alignment/README.md) | `align` | Sim(3) từng chunk VGGT về hệ COLMAP; mốc A–B tam giác hoá từ click 2D → `s_m`; chế độ `ar` theo quỹ đạo AR của app |
| [fusion](fusion/README.md) | `fuse` | trọng số sáu tín hiệu, `P̂_k`, `w_k`; biến thể `abl_quality` |
| [plane_gate](plane_gate/README.md) | `gate` | RANSAC mặt phẳng, nhãn sàn/trần/tường, cổng bốn điều kiện, kéo về mặt phẳng; biến thể `abl_gate`, `refined_*` |
| [export](export/README.md) | `export` | Poisson → `model.glb` (mét, `+Y` lên), `measurements.json`; đo hai điểm theo (30) |
| [eval](eval/README.md) | `eval` | Acc, Comp, Chamfer, F-score, P2Plane, ATE, sai số chiều dài; B0, B1, B2, B3, đề xuất và ablation |
| [common](common/README.md) | — | cấu hình, I/O, cây thư mục scene, hình học Sim(3), chất lượng ảnh, chia tập, PLY |

Chạy: `python -m pipeline.run --scene <dataset>/<id> --from-stage X --to-stage Y [--variant V]` (xem README gốc, mục "Chạy pipeline").

**Quy ước chung**
- Các stage giao tiếp **qua file**, không qua RAM. Tên file theo cây thư mục scene ở README gốc và `common/io.py`. Mỗi stage ghi `run_meta.json` (thời gian, đỉnh VRAM, hash cấu hình, mã lỗi).
- Chỉ số: **i = view**, **k = điểm**. Theo (i,k): `c_model, e_reproj, σ_depth, q_texture`; theo view i: `q_blur, q_exposure`.
- Ký hiệu theo đề cương: `w` là trọng số **thô** (19), `w̃` là **đã chuẩn hóa** (22); thang đổi sai số là `τ_e, τ_σ`.
- Tham số nằm ở `configs/default.yaml`; README module liệt kê khoá đúng tên (kiểm bởi `scripts/check_docs.py`). Tham số `null` nghĩa là tắt hoặc không dùng; `require()` báo lỗi thay vì đoán khi khoá bắt buộc là `null`.
- Luôn `import pipeline` (gói này đã `import torch` trước) trước `open3d`, `cv2`, `pycolmap`.
- Mã lỗi: `E_TOO_FEW_KEYFRAMES`, `E_SFM_FAILED`, `E_AR_SCALE`, `E_ANCHOR_STALE`, `E_MISSING_INPUT`, … (`common/errors.py`).
