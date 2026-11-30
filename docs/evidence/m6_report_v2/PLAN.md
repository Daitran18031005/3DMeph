# Lượt bổ sung cho báo cáo Mốc 3 (30/11/2026): giao thức ghi TRƯỚC khi chạy

Ba lượt dưới đây là **phân tích bổ sung sau khi đã biết kết quả chính**. Không đổi `configs/default.yaml`, không chỉnh tham số,
không ghi đè `metrics.csv` hay bảng đã công bố; đầu ra mới nằm ở file riêng. Commit mã lúc chạy: `4465f92` + hai script mới.

## A. Sai số theo lớp trên Replica (`scripts/replica_class_errors.py`)

- **Dữ liệu:** 8 scene test Replica (room_0–2, office_0–4) đã chạy 20/11; đám mây và phép căn mô hình → GT đọc từ file đã có
  (`evaluation/logs/align_<biến thể>.json`). Không chạy lại pipeline. Báo thêm trung bình trên 4 scene của Bảng 4.11
  (room_0, room_1, office_0, office_3) để đối chiếu. hotel_0, frl_apartment_0 là scene dev của bộ dò `refined`, không đưa vào.
- **Biến thể:** B3, proposed, refined_struct, refined_all, abl_gate.
- **Nhóm lớp** (từ `semantic.json`, lớp của mặt = lớp của segment gốc): tường = `wall`; sàn = `floor`; trần = `ceiling`;
  cửa–cửa sổ–rèm–cột = `door, window, blinds, pillar, beam`; vật thể = mọi lớp có nhãn khác; bỏ `undefined` và mặt không nhãn.
- **Chỉ số theo lớp** (cùng quy ước eval: voxel `eval.voxel_m`, ICP cứng như `evaluate_geometry`, ngưỡng `eval.delta_m` = 5 cm,
  vùng GT là `gt_points.ply`): Acc = trung bình khoảng cách từ điểm mô hình tới GT, điểm mô hình nhận lớp của điểm GT gần nhất;
  Comp = trung bình khoảng cách từ điểm GT của lớp tới mô hình; F@5 từ Precision, Recall cùng cách chia.
- **P2Plane theo lớp:** mặt GT preseg như `plane_gt.py`; lớp của mặt phẳng = nhóm chiếm đa số tam giác; P2Plane tính như
  `plane_metrics` (phép căn Kabsch, không ICP), trung bình theo mặt rồi theo scene.
- **Trung bình:** trung bình số học theo scene (8 scene là 8 không gian khác nhau); scene không có lớp đó thì không tính, ghi số scene.
- **Điều kiện hợp lệ:** script tự kiểm pháp tuyến mặt `floor` gần song song và `wall` gần vuông góc với trọng lực (trung vị); sai thì dừng.

## B. Đối chứng trên video tự thu (`scripts/selfcollected_variants.py`)

- **Dữ liệu:** 8 video đã chấm ở `proposed_clean`; đoạn test theo `measurements.csv` (loại đoạn mốc).
- **Phương pháp đo:** *truyền đầu mút* (kế hoạch §4.8 mục 3, `measure_transfer`): đầu mút người dùng đã chọn trên
  `proposed_clean` được gắn vào điểm gần nhất của đám mây từng biến thể; bán kính `eval.snap_radius_m` = 2 cm, báo thêm 5 cm.
  Biến thể: B0, B3, proposed (cùng hệ COLMAP × s_m); B1, B2 qua phép cứng scale 1 theo tâm camera chung.
- **Giới hạn:** đầu mút chọn trên đề xuất nên phép đo thiên về đề xuất; không thay cho việc chấm mù từng cấu hình.
  B0 chấm tay riêng của 4206, 4205 giữ nguyên.
- **Hợp lệ:** đoạn chỉ tính khi cả hai đầu gắn được. So sánh chính trên **tập đoạn chung** của các biến thể được so.
- **B1:** `build_b1` mã hiện tại, ngưỡng `eval.b1.c_min`; không nối được chunk thì ghi thông báo lỗi. **B2:** chỉ chạy cho
  video B1 dựng được (cùng hình học), bằng `scripts/unidepth_depth.py` + `scripts/baseline_b2.py`.

## C. Held-out ARKitScenes

- Không chạy lại pipeline held-out (đã chạy một lần 26/11). Chỉ đọc file đã có để đếm số đoạn hợp lệ và lý do mất mẫu.
- Scene thứ 5: 44796254 (căn Faro lệch, dữ liệu đã xoá 19/11) và 47332314 (không đặt được mốc) đã loại trước khi chấm;
  thêm scene khác nghĩa là chọn scene sau khi biết kết quả ⇒ **không làm**.
- Chấm tay đầu mút trên mô hình held-out cần người chấm không thấy số tham chiếu; agent đã thấy số nên không tự chấm.

---

## Kết quả và lệnh đã chạy (ghi SAU khi chạy, 30/11/2026)

- Commit mã `4465f92` + `scripts/{replica_class_errors,selfcollected_variants,b1_chunk_links}.py` (chưa commit lúc chạy);
  `config_hash` `ffa70f866e4d1ba443fde5b7ef690124d37de1184ea62540bab4bb9f3df60757`. Env conda `3d_metric`.
- A: `python scripts/replica_class_errors.py` → `replica_class_errors.csv` (8 scene × 5 biến thể × lớp), log cùng tên.
  Lượt 1 lỗi đọc `gravityDirection` (dạng dict). Lượt 2 dừng vì Chamfer dựng lại 9,357 cm khác eval 8,422 cm: script chưa
  dùng vùng `visible_gt`. Sửa script cho đúng vùng rồi chạy lượt 3 (mọi scene, biến thể khớp Chamfer của eval ≤ 0,05 cm).
  Không có số nào của hai lượt lỗi được dùng. Trần không có điểm GT trong vùng đánh giá.
- B: `python scripts/selfcollected_variants.py --build-b1` → `selfcollected_variants.csv`. B1 lỗi `E_MISSING_INPUT` ở 8/8
  video (7 video không nối được chunk; 4188 dừng trước vì mốc không có `observations_2d`) ⇒ không chạy B2.
  `python scripts/b1_chunk_links.py` (viết thêm sau giao thức, chỉ đếm) → `b1_chunk_links.csv`; 4188 cũng có 6/7 mối nối
  dưới 100 cặp.
- C: không chạy lại held-out. Bảng 4.12 tính từ `../m4_improve/length_error_heldout/kabsch/per_segment.csv` và
  `outputs/eval_results/b2_per_scene.csv` (B2 không lưu sai số từng đoạn).
- Android: không có điện thoại nối máy và không có `adb` trên PATH ⇒ chưa kiểm chuỗi quay → gửi → xử lý → tải → đo.
- Ba tệp CSV ở thư mục này là bản sao của `outputs/eval_results/` (thư mục đó không vào git).

## Bổ sung sau (30/11, không thuộc giao thức ghi trước)

Làm sau khi người dùng hỏi vì sao hai ô trong báo cáo trống: `python scripts/report_length_fill.py` đo lại sai số chiều dài từng đoạn trên đám mây
đã lưu (không chạy lại pipeline, không đổi tham số) cho B2 held-out và `abl_quality` trên validation → `report_length_fill.csv`.
B2: theo scene khớp `b2_per_scene.csv` (script dừng nếu lệch); gộp 4/22 đoạn, MAE 1,54, trung vị 1,62 cm; 14 đoạn một đầu, 4 đoạn hai đầu cách > 5 cm.
`abl_quality`: 30/46 đoạn; trung vị trung bình theo scene trên 30 đoạn chung 1,33 cm so với đề xuất 1,56 cm (chênh chủ yếu ở 42898849).

## Phát hiện khi vẽ hình (30/11, chỉ đọc, không đổi số đã công bố)

`replica_region_check.log`: trên 8 scene Replica test, khoảng cách điểm mô hình → GT trong vùng `visible_gt` lớn hơn rõ so với toàn bộ mesh GT ở
room_0, office_2, office_3, office_4 (đề xuất, trung bình: 10,4/2,0 · 13,6/2,8 · 19,9/2,1 · 3,2/2,3 cm). Vùng đánh giá không chứa GT tại một số bề mặt
mô hình dựng được, nên Accuracy, Chamfer, F-score Replica ở các scene đó bi quan. Chưa sửa `eval/region.py` và chưa chấm lại (cần người dùng quyết định).

`report_scene_figures.csv`: số trong chú thích Hình 4.3–4.8 của bản v6 (`python scripts/report_scene_figures.py arkitscenes/45662981 replica/room_0
self_collected/smi_a_4169`). Ảnh app Hình 5.2–5.3: bản Windows dựng lại 30/11 sau khi sửa `Physics.queriesHitBackfaces`, cờ
`-preview-view 30,66,0.62,1.2` (4127: `45,66,0.62,1.15`; 43828368: `60,70,0.55,1.2`), `-preview-measure`; số đo ở vị trí cố định, chỉ minh họa.

## Chẩn đoán vùng đánh giá (30/11, người dùng yêu cầu "Kiểm vùng đánh giá"; chỉ đọc, không đổi cấu hình, mã eval hay số đã công bố)

`python scripts/diag_eval_region.py <8 scene Replica test> <5 ARKit validation> <4 held-out>` → `diag_eval_region.log`,
`diag_region_coverage.csv`, `diag_region_metrics.csv`, `region_office_3.png`. Vùng hiện tại dựng lại trùng `metrics.csv` (lệch ≤ 0,05 cm Acc, không cảnh báo).
Phương án so sánh: chỉ bỏ cận xa 4,5 m của `eval.region.z_range_m` (held-out chỉ đếm độ phủ).

- **Nguyên nhân:** cận xa 4,5 m. Ở room_0, office_2, office_3 có 85–91% điểm GT "bị phạt oan" là do quá xa camera (office_4 66%); phòng nhỏ (office_0, office_1) không đổi.
- **Replica 8 scene, đề xuất:** Acc 10,68 → 3,84 cm, Chamfer 7,02 → 3,65 cm, F@5 0,781 → 0,840; Comp gần như không đổi (3,36 → 3,46). office_3 Acc 30,71 → 3,78.
- **So sánh cấu hình:** đề xuất ≈ B3, ép phẳng không cổng kém hơn, đề xuất hơn B0 ở 5/8 scene (cả hai phương án). Riêng chênh lệch rất nhỏ của biến thể mở
  rộng đổi chiều (Chamfer 6,95 so với B3 7,01 → 3,68 so với 3,65). P2Plane và PlaneRecall không dùng vùng này nên không đổi.
- **ARKitScenes:** không bị ảnh hưởng (điểm bị phạt oan ≤ 0,4%); bỏ cận xa làm Completeness và Chamfer xấu giả vì laser Faro phủ cả phần ngoài phòng
  (45662981 Chamfer 14,4 → 54,4 cm). Cận xa 4,5 m cần cho ARKit, không phù hợp với phòng Replica lớn.
- **Quyết định (người dùng, 30/11):** thêm bảng độ nhạy vào báo cáo (v8: Mục 4.6.4, Bảng 4.17, tạo từ `diag_region_metrics.csv`, script chặn nếu cột
  "đã công bố" lệch Bảng 4.15); giữ nguyên `eval/region.py`, cấu hình và mọi số đã công bố.
