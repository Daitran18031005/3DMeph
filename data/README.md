# data/

Dữ liệu thô và kết quả từng scene **không vào git**. Chỉ `splits.csv`, `splits.lock`, `rejected.csv` và README này nằm trong repo.

![Ba nguồn dữ liệu và cách chia tập](../docs/figures/du_lieu_chia_tap.webp)

*Ba nguồn dữ liệu, mẫu của từng nguồn, cách chia tập và nơi dùng trong báo cáo (Hình 3.2).*

## Cấu trúc

| Thư mục / file | Nội dung (trạng thái trên máy phát triển, 06/12/2026) |
|---|---|
| `splits.csv`, `splits.lock`, `rejected.csv` | danh sách 40 scene ARKitScenes chia train/val/heldout, hash khoá (sha256 của `splits.csv`, xuống dòng chuẩn hoá LF), scene bị loại; sinh bằng `scripts/select_scenes.py` |
| `raw/arkitscenes/{Training,Validation}/<video_id>/` | `vga_wide.zip`, `vga_wide_intrinsics.zip`, `lowres_wide.traj`, `lowres_wide_intrinsics.zip`, `highres_depth.zip`, `<id>_3dod_mesh.ply`. Còn 10 scene dùng trong báo cáo: dev 42444738; Validation 42445022, 42897566, 42897599, 42898849, 45662981; held-out 43828368, 47331622, 47332312, 47332795 |
| `raw/arkitscenes/metadata.csv`, `download_log.csv` | metadata gốc của ARKitScenes; log tải của `scripts/download_arkitscenes.py` |
| `raw/arkitscenes/laser_scanner_point_clouds/<visit_id>/` | laser Faro (`.ply` + `_pose.txt`) của 10 visit ứng với 10 scene trên; chỉ `scripts/faro_align.py` đọc |
| `raw/replica/<scene>/` | `mesh.ply`, `preseg.*`, `semantic.*`, `glass.sur` (10 scene: 2 dev, 8 test) |
| `raw/smi_3D/sequence_{a_normal,b_stress,c_hand}/` | video gốc tự quay (MOV) |
| `self_collected/<scene_id>/` | một video mỗi scene tự thu (hard link tới `raw/smi_3D`, không tốn thêm chỗ) |
| `scenes/<dataset>/<scene_id>/` | cây thư mục một scene (README gốc, mục "Cấu trúc repo"); `dataset` ∈ `arkitscenes`, `replica`, `self_collected`, `app` |
| `sweeps/` | kết quả các lượt quét tham số (`scripts/sweep_*.py`) |

Pipeline đọc raw ARKitScenes ở hai chỗ: stage `keyframe` đọc `vga_wide*.zip`, stage `eval` đọc `lowres_wide.traj` qua đường dẫn `raw_dir` trong `scenes/.../raw/source.json`. Stage `eval` dùng Faro đã căn sẵn ở `scenes/.../ground_truth/faro/faro_scene_frame.ply`, không đọc Faro thô.

## Quy tắc

- **Danh sách scene = thư mục thật + `metadata.csv`.** Không dùng `selected_scenes.csv` của repo ARKitScenes: file này lệch 2 dòng không có trên đĩa và không chứa 6 scene Validation.
- **Chia tập theo `visit_id` (venue), seed 42:** 29 train / 6 val / 5 held-out; venue có 2 scene phải vào cùng một tập. Scene dev 42444738 luôn ở train.
  - Held-out ban đầu: 43828368, 44796254, 47331622, 47332314, 47332795.
  - Ngày 24/11, người dùng yêu cầu thêm 47332312 (cùng visit 471674 với 47332314). Bản khoá trước đó được giữ ở `splits.bak_20261124.*` (ngoài git).
- **Held-out chạy đúng một lần**; không chỉnh tham số trên held-out hay Replica. `compute_v_ref`, `compute_g_ref` và các script quét `raise` khi gặp scene held-out. Các lệnh chạy held-out cần `--allow-heldout`.
- **Scene bị loại khỏi đánh giá:**
  - 47204552 (Validation): SfM vỡ.
  - 44796254 (held-out): căn Faro lệch nặng (p90 33,1 cm).
  - 47332314 (held-out): không tìm được chỗ click mốc tỷ lệ.
  - Lý do và số đo ghi trong `WORKING_LOG.md`.
- `V_ref`, `G_ref` chỉ đo trên `vga_wide` của các scene Validation. Không dùng pose GT để suy tỷ lệ.
- Không ghi đè, không giải nén, không copy dữ liệu raw. Tải ARKitScenes bằng `scripts/download_arkitscenes.py` (`--dry-run` trước, `--yes` mới tải, có resume và kiểm dung lượng), **không** dùng `download_data.py` gốc vì script đó tự giải nén rồi xoá zip.

## Ghi chú về asset

- **ARKitScenes**
  - Ghép RGB, depth và pose theo `frame_id`: lấy phần sau dấu `_` đầu tiên của tên file, bỏ đuôi (`47333462_5201.456.png` → `5201.456`).
  - `.traj` là world→camera ở 10 Hz; đảo bằng (5) khi cần camera→world.
  - `sky_direction` cho biết hướng ảnh. Keyframe xoay về dạng đứng: Up→0°, Left→90° CW, Down→180°, Right→90° CCW.
  - Depth hợp lệ trong [0,05; 10] m (6).
- **Faro**
  - `.ply` của các scan cùng một visit đã ở chung một hệ toạ độ; `_pose.txt` là vị trí máy quét.
  - Mỗi điểm chiếm 44 B, nên kích thước file = 332 B header + số điểm × 44 B.
  - `faro_align.py` căn Faro vào hệ ARKit bằng phép cứng, nên khoảng cách giữa hai điểm Faro không đổi sau khi căn.
- `*_3dod_mesh.ply` là mesh ARKit, **không phải** Faro.
- **Replica** luôn là tập test, không dùng để train hay chọn tham số (ĐC §11). Video Replica render từ mesh bằng `scripts/render_replica.py`.
