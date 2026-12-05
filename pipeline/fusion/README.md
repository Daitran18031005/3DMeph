# pipeline/fusion/

Gồm `fusion.py` (trọng số, chuẩn hóa, ghép, `w_k`; test theo ví dụ đề cương) và `stage.py` (stage `fuse`: đọc `fused.ply.vis`, chiếu điểm vào từng view,
lấy mẫu bản đồ VGGT và năm tín hiệu còn lại, ghép, ghi `fused_points.ply` và `fusion_log.npz`). Đã chạy thật trên 42444738 (số đo ở `WORKING_LOG.md`).

## Vai trò

Node **Confidence Fusion** của dataflow. Mỗi view cho một "phiếu bầu" vị trí của điểm; view nét, hình học khớp được phiếu
nặng, view mờ hoặc nhìn qua gương gần như không có phiếu (ĐC §16). Kết quả là một điểm đã ghép `P̂_k` và trọng số `w_k`
chuyển cho [plane_gate](../plane_gate/README.md).

Chỉ số: **i = view, k = điểm/correspondence**. Điểm `k` là điểm của `stereo_fusion` (MVS dày); `V_k` đọc từ
`fused.ply.vis`. `P_{i,k}` là vị trí VGGT dự đoán ở view i: chiếu `k` vào view i bằng camera COLMAP rồi lấy mẫu song tuyến
bản đồ điểm VGGT (đã sang mét). COLMAP chỉ cho tín hiệu; nhánh VGGT mới là "người bỏ phiếu".

![Trọng số fusion 42444738](../../docs/figures/42444738_e_fusion_w.png)

*Điểm sau fusion trên scene 42444738, tô theo trọng số `w_k` (vàng cao, tím thấp) (Hình 4.3e).*

## Input/Output

| | Đường dẫn (trong thư mục scene) | Nội dung | Đơn vị |
|---|---|---|---|
| vào | `baselines/colmap/mvs/fused.ply`, `fused.ply.vis` | điểm `k` và tập view `V_k` | đv COLMAP |
| vào | `proposed/alignment/` | Sim(3) từng chunk, `scale.json` | |
| vào | `baselines/vggt/chunk_XX/vggt_out.npz` | `c_model`, điểm VGGT | |
| vào | `baselines/colmap/sfm/e_reproj_map/`, `baselines/colmap/mvs/sigma_depth/` | `e_reproj` (px), `σ_depth` (đổi sang **mét** bằng `s_m`) | |
| vào | `metadata/keyframes.csv` | `q_blur_i`, `q_exposure_i` (theo view) | |
| ra | `proposed/fusion/fused_points.ply`: `x, y, z, w_k, n_views` | điểm đã ghép | m |
| ra | `proposed/fusion/fusion_log.npz`: `view, point, c_model, e_reproj, sigma_m, q_blur, q_texture, q_exposure, w, w_tilde` | log **theo (i, k)** ("bảng trước/sau, log trọng số", ĐC §25) | |
| ra | `proposed/fusion/fusion_result.json` | số cặp lấy được, phân vị `w_k`, trung vị từng tín hiệu, lệch VGGT so với COLMAP theo cặp (cm) | |

## Công thức

- Trọng số **thô**: `w_{i,k} = c_model · e^{−e_reproj/τ_e} · e^{−σ_depth/τ_σ} · q_blur · q_texture · q_exposure` (19).
  Theo (i,k): `c_model, e_reproj, σ_depth, q_texture`; theo view i: `q_blur, q_exposure`. Phép nhân: một tín hiệu rất thấp hạ cả view.
- Đổi sai số thành điểm tin cậy `f(x) = e^{−x/τ}` (21): `f(0)=1`, `f(τ)=0,37`, `f(2τ)=0,14`.
- `q_texture = min(1, ‖∇I‖_{N(k)} / G_ref)` với cửa sổ 15×15 (20).
- Trọng số **đã chuẩn hóa** `w̃_{i,k} = w_{i,k} / Σ_{j∈V_k} w_{j,k}` và `P̂_k = Σ_i w̃_{i,k} P_{i,k}` (22).
- **`w_k = Σ_i w̃_{i,k} · w_{i,k}`**: trọng số tin cậy của điểm đã ghép chuyển sang cổng (24). Đề cương chỉ nói "từ fusion";
  đây là quyết định của nhóm (ví dụ A/B/C: 0,79; trung bình cộng thô 0,52 sát ngưỡng 0,5; max 0,895).
- Không xoá view có `w ≈ 0` ("thuật toán không xóa ảnh C, nó hạ phiếu xuống dưới 1%", ĐC §16.4). Điểm có tổng `w` bằng 0: chia đều
  cho view nhìn thấy để tránh NaN (suy luận, nên ghi log).
- Ngoài vùng nội suy `e_reproj`: gán `e_cap_px` (suy luận). Cặp không có `σ_depth` (pixel MVS không hợp lệ): coi `f_σ = 0` (suy luận, ghi `sigma_nan_fraction`).
  `P_{i,k}` lấy từ vị trí chiếu `k` vào view i; điểm chiếu ngoài ảnh hoặc view không thuộc chunk nào được nhận bị bỏ khỏi `V_k`.
- View nằm trong hai chunk (ảnh gối): chọn chunk mà view xa biên hơn (suy luận).

## Tham số

| Khoá | Giá trị | Nguồn |
|---|---|---|
| `fusion.tau_e` | 2.0 | ĐC §16.1: px, "minh họa"; khoá 12/11 trên 5 Validation (M4): quét 3 giá trị, không giá trị nào qua quy tắc, giữ mặc định |
| `fusion.tau_sigma` | 0.20 | ĐC §16.1: m, "minh họa"; khoá 12/11 trên 5 Validation (M4): quét 3 giá trị, không giá trị nào qua quy tắc, giữ mặc định |
| `fusion.e_cap_px` | 4.0 | Suy luận (ngưỡng RANSAC 1–4 px, ĐC §14.1) |
| `fusion.use_quality` | true | `false` là Ablation 1: bỏ `q_blur, q_texture, q_exposure` |
| `fusion.max_shift_m` | null | Suy luận (M4 đợt 2, hướng B): kẹp độ dịch ‖P̂_k − điểm MVS‖ ≤ giá trị (m) vì P̂_k lấy toạ độ VGGT; `null` = không kẹp, `0` = giữ đúng vị trí MVS (`fusion.clamp_shift`) |
| `fusion.mvs_cloud` | fused.ply | Suy luận (M4 đợt 2, hướng D): tên PLY MVS trong `baselines/colmap/mvs/` mà `fuse` đọc (kèm `<tên>.vis`); biến thể dày hơn do `scripts/stereo_fusion_variant.py` ghi, mặc định là `fused.ply` |
| `fusion.fill_enabled` | false | Suy luận (M4 đợt 2, hướng A): `true` = thêm điểm VGGT vào ô voxel MVS không có điểm (`fusion.fill.fill_points`); không thuộc đề cương |
| `fusion.fill_voxel_m` | 0.10 | hướng A: cạnh ô voxel (m); đặt trước khi chạy |
| `fusion.fill_min_views` | 3 | hướng A: số view khác nhau có điểm VGGT trong cùng ô |
| `fusion.fill_min_conf` | 0.5 | hướng A: c_model tối thiểu của điểm VGGT ứng viên |
| `fusion.fill_stride` | 4 | hướng A: lấy mỗi n pixel trên lưới VGGT |
| `fusion.filter_min_views` | null | Suy luận (M4 đợt 3, f1): bỏ điểm có ít hơn n view lấy được (`fusion.noise.min_views_mask`); `null` = tắt |
| `fusion.filter_sor_std_ratio` | null | Suy luận (M4 đợt 3, f2): ngoại lai thống kê (`fusion.noise.statistical_outlier_mask`), bỏ điểm có khoảng cách trung bình tới k láng giềng > trung bình + giá trị × độ lệch chuẩn; `null` = tắt |
| `fusion.filter_sor_k` | 20 | số láng giềng k của f2 (cố định 20; quét thử 10 và 40) |

## Cách chạy riêng

```bash
# skip (cần stage align, mvs, vggt đã chạy)
python -m pipeline.run --scene arkitscenes/42444738 --from-stage fuse --to-stage fuse
```

## Test vector và tiêu chí đạt

- `tests/test_m1d_stages.py`: `read_vis` (định dạng nhị phân COLMAP), lấy mẫu song tuyến chính xác trên mặt tuyến tính, `view_to_chunk` chọn chunk xa biên hơn; stage `fuse` trên 3 view và mặt phẳng z = 2 biết trước
  khôi phục đúng `s_m · (điểm COLMAP)` (kiểm cả chuỗi chiếu → `pad_geometry` → Sim(3) chunk → `s_m`), tổng `w̃` mỗi điểm bằng 1.
- `tests/test_fusion.py`, ví dụ ba ảnh A/B/C của §16.4 (độ sâu 2,00/2,08/3,40 m): `w = 0,895/0,659/0,012`;
  `w̃ = 0,571/0,421/0,008`; `P̂ = 2,04 m` (thật 2,05 m); trung bình đơn giản 2,49 m; ảnh C còn dưới 1% phiếu.
- `f(e)` với `τ=2 px` cho 0,97/0,92/0,30; `w_k = 0,789` với A/B/C; một view thì `w_k = w`.
- Tiêu chí đạt (M1–M3): tổng `w̃` mỗi điểm bằng 1; B3 (fusion không gate) tốt hơn B0 và B1 trên scene dev.

## Lỗi thường gặp

- Gọi trọng số thô là `w̃`, hoặc dùng `λ` thay `τ` (ghi chú cũ làm vậy): theo PDF thô là `w`, chuẩn hóa là `w̃`, thang là `τ`.
- Quên đổi `σ_depth` từ đv COLMAP sang mét trước khi chia cho `τ_σ = 0,20 m`.
- Nói "bốn loại confidence": đúng là **sáu tín hiệu, ba nhóm** (model uncertainty, geometric evidence, image quality; ĐC §23).
- Dùng `V_ref`, `G_ref` chưa đo: hàm `q_blur`, `q_texture` báo lỗi khi tham số là `null` thay vì đoán.
