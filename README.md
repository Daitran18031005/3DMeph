# 3DMeph — Tái tạo 3D theo mét không gian trong nhà từ video điện thoại

Đồ án môn Thị giác máy tính và ứng dụng, Nhóm 7, Trường Đại học Công nghiệp TP.HCM. GVHD: TS. Lê Thị Vĩnh Thanh.

Người dùng quay video một căn phòng bằng điện thoại thường. Hệ thống trả về mô hình 3D có đơn vị **mét**; chọn hai điểm trên mô hình sẽ nhận được khoảng cách. Mục tiêu đặt ra là sai số chiều dài trung vị dưới 5 cm cho phòng 3–5 m, sau một lần neo tỷ lệ bằng một đoạn đo thước dây.

Ảnh RGB không tự xác định tỷ lệ: cả COLMAP lẫn VGGT đều cho mô hình theo đơn vị tuỳ ý. Vì vậy 3DMeph chạy hai nhánh độc lập (COLMAP hình học và VGGT học sâu), căn chúng về cùng một hệ toạ độ, đổi sang mét bằng một đoạn mốc, hợp nhất theo trọng số tin cậy từ sáu tín hiệu, rồi làm phẳng có cổng các mặt tường, sàn, trần.

## 1. Kiến trúc

![Kiến trúc 3DMeph: (a) triển khai điện thoại → FastAPI → mô hình; (b) pipeline chín stage](docs/figures/kientruc_3dmeph.png)

Chín stage chạy bằng một CLI. Các stage chỉ giao tiếp qua file, vì GPU 8 GB không giữ cùng lúc VGGT và COLMAP.

| # | Stage | Module | Làm gì | Chạy trên |
|---|---|---|---|---|
| 1 | `keyframe` | [pipeline/keyframe](pipeline/keyframe/README.md) | chọn 40–80 ảnh từ video: xoay đứng, lọc mờ, lọc phơi sáng, lọc theo độ chồng lấp | CPU |
| 2 | `sfm` | [pipeline/colmap](pipeline/colmap/README.md) | COLMAP SfM: pose camera, điểm thưa, sai số chiếu lại `e_reproj` | GPU |
| 3 | `mvs` | [pipeline/colmap](pipeline/colmap/README.md) | COLMAP MVS: đám mây dày, độ bất định độ sâu `σ_depth` | GPU |
| 4 | `vggt` | [pipeline/vggt](pipeline/vggt/README.md) | VGGT-1B theo chunk: point map, độ tin cậy `c_model` | GPU |
| 5 | `align` | [pipeline/alignment](pipeline/alignment/README.md) | Sim(3) từng chunk VGGT → hệ COLMAP; đổi sang mét bằng mốc A–B | CPU |
| 6 | `fuse` | [pipeline/fusion](pipeline/fusion/README.md) | hợp nhất theo trọng số sáu tín hiệu (19)–(22) | CPU |
| 7 | `gate` | [pipeline/plane_gate](pipeline/plane_gate/README.md) | tìm mặt phẳng, chỉ làm phẳng điểm qua cổng (23)–(25) | CPU |
| 8 | `export` | [pipeline/export](pipeline/export/README.md) | Poisson → `model.glb` theo mét, `+Y` lên; đo hai điểm (30) | CPU |
| 9 | `eval` | [pipeline/eval](pipeline/eval/README.md) | so với laser Faro hoặc mesh Replica: Acc, Comp, Chamfer, F-score, sai số chiều dài | CPU |

**Đầu ra từng stage trên scene 42444738** (báo cáo v14, Hình 4.2–4.3):

| (a) keyframe | (b) SfM, tâm camera | (c) MVS đổi mét (B0) | (d) VGGT neo mét (B1) |
|---|---|---|---|
| ![](docs/figures/42444738_a_keyframes.webp) | ![](docs/figures/42444738_b_sfm.png) | ![](docs/figures/42444738_c_mvs_b0.png) | ![](docs/figures/42444738_d_vggt_b1.png) |
| **(e) trọng số fusion** | **(f) mặt phẳng, điểm qua cổng** | **(g) mesh GLB** | **(h) khoảng cách tới Faro** |
| ![](docs/figures/42444738_e_fusion_w.png) | ![](docs/figures/42444738_f_gate.webp) | ![](docs/figures/42444738_g_mesh.png) | ![](docs/figures/42444738_h_faro.webp) |

Trên scene này: 80/80 keyframe đăng ký SfM; 0,6% số điểm qua cổng; khoảng cách tới Faro trung vị 5,5 cm, phân vị 90% 14,4 cm (vùng đỏ ở (h) là phần nhìn qua cửa sổ, ngoài vùng quét).

Mã dùng chung (cấu hình, I/O, hình học, chất lượng ảnh, chia tập) nằm ở [pipeline/common](pipeline/common/README.md). Bảng tổng quan các module: [pipeline/README.md](pipeline/README.md).

## 2. Kết quả đánh giá

Số liệu lấy từ báo cáo Mốc 3 (v14). Bảng chi tiết theo scene do `scripts/aggregate_eval.py` và các script báo cáo ghi vào `outputs/eval_results/` (thư mục này không vào git).

Các cấu hình so sánh:
- **B0:** COLMAP + mốc.
- **B1:** VGGT + mốc.
- **B2:** prior mét UniDepthV2.
- **B3:** fusion theo luật.
- **Đề xuất:** B3 + plane gate.

**ARKitScenes held-out**: 4 scene, chạy đúng một lần, trung bình theo scene.

| Cấu hình | Acc (cm) | Comp (cm) | Chamfer (cm) | F@5 cm | Sai số tỷ lệ (%) | Đoạn đo được | Trung vị chiều dài (cm) |
|---|---:|---:|---:|---:|---:|---:|---:|
| B0 – COLMAP | 20,05 | 35,88 | 27,96 | 0,398 | 0,56 | 17/22 | 0,70 |
| B1 – VGGT | 12,50 | 19,00 | 15,75 | 0,496 | 3,58 | 8/22 | 0,54 |
| B2 – Metric prior | 12,97 | 22,28 | 17,63 | 0,427 | 4,40 | 4/22 | 1,57 |
| B3 – Fusion theo luật | 17,83 | 34,49 | 26,16 | 0,406 | 0,56 | 16/22 | 0,63 |
| **Đề xuất** | 17,82 | 34,49 | 26,15 | 0,406 | 0,56 | 16/22 | 0,40 |

Scene 47331622 thất bại ở bước SfM, kéo theo mọi cấu hình dùng khung COLMAP. Chiều dài đo bán tự động: đầu mút Faro được gắn vào điểm mô hình gần nhất trong bán kính 5 cm.

**ARKitScenes validation**: 5 scene, trung bình theo scene.

| Cấu hình | Acc (cm) | Comp (cm) | Chamfer (cm) | F@5 cm | Đoạn đo được | Trung vị chiều dài (cm) |
|---|---:|---:|---:|---:|---:|---:|
| B0 – COLMAP | 9,81 | 31,05 | 20,43 | 0,485 | 31/46 | 1,52 |
| B3 – Fusion theo luật | 6,10 | 29,90 | 18,00 | 0,486 | 31/46 | 1,63 |
| **Đề xuất** | 6,10 | 29,90 | 18,00 | 0,486 | 31/46 | 1,62 |

Hợp nhất giảm Acc 37,9%, chủ yếu nhờ scene 42898849 (27,85 → 8,88 cm). Bỏ scene này, Acc là 5,31 cm (B0) so với 5,40 cm (B3).

**Video tự thu SMI-3D**: 8 video đo được, 5 không gian, so với thước dây, đã loại đoạn mốc. Trung vị sai số chiều dài **2,33 cm**, MAE 2,57 cm, đo được 53/72 đoạn, trong đó 46/53 đoạn dưới 5 cm.

**Replica**: 8 scene test, plane gate.

| Cấu hình | P2Plane (cm) | Đổi so với B3 | Chamfer (cm) | F@5 cm |
|---|---:|---:|---:|---:|
| B3 | 2,278 | — | 7,01 | 0,782 |
| Đề xuất | 2,276 | −0,13% | 7,02 | 0,781 |
| Mở rộng: mọi mặt | 2,222 | −2,65% | 7,02 | 0,781 |
| Ép phẳng không cổng | 2,937 | +31,3% | 10,79 | 0,608 |

Chưa đạt mục tiêu giảm 15–20% sai số mặt phẳng. Cổng tránh được mức suy giảm khi ép phẳng không có cổng.

**Thời gian chạy** (scene 42444738, RTX 4060 Laptop 8 GB): 8 stage mất 1.029,6 s (≈ 17,2 phút), đỉnh VRAM 6.021 MiB ở stage VGGT. Ứng dụng đã chạy thật trên điện thoại 2 lần ở chế độ AR; máy chủ xử lý xong trong 17,0 và 18,2 phút. Kết quả này chưa được đối chiếu với thước dây.

## 3. Cấu trúc repo

```
3DMeph/
├─ pipeline/      9 stage + common/; mỗi module có README (vai trò, I/O, công thức, tham số, test)
│  └─ run.py      CLI điều phối: python -m pipeline.run
├─ configs/       default.yaml: mọi tham số (README module ghi đúng tên khoá)
├─ scripts/       chuẩn bị dữ liệu, chấm GT, quét tham số, biến thể, phân tích cho báo cáo, check_docs.py
├─ tests/         pytest (test vector lấy từ đề cương, stage chạy trên dữ liệu tổng hợp)
├─ app/
│  ├─ backend_fastapi/   máy chủ nhận gói quay, chạy pipeline, trả model.glb
│  └─ unity_app/         ứng dụng Android (Unity 6, AR Foundation + ARCore, glTFast)
├─ environment/   create_env.bat, check_env.py, baseline-requirements.txt
├─ data/          splits.csv/.lock (khoá chia tập); raw/, scenes/, self_collected/ ngoài git
├─ docs/          kế hoạch, bằng chứng thí nghiệm, mã dựng slide, hình, bài báo tham khảo
├─ outputs/       eval_results/: bảng tổng hợp chéo scene (ngoài git)
├─ reports/       thống kê EDA và kiểm tra dữ liệu (ngoài git)
├─ AGENTS.md, CLAUDE.md   luật làm việc cho agent
└─ WORKING_LOG.md         nhật ký: việc đã làm, số đo, chỗ lệch kế hoạch
```

**Cây thư mục của một scene** tại `data/scenes/<dataset>/<scene_id>/` (ĐC §9):

```
raw/  frames/{candidates,keyframes}/  metadata/  ground_truth/{faro/}
baselines/{colmap/{sfm,mvs,metric},vggt/chunk_XX}/  proposed/{alignment,fusion,plane_refinement,export,variants}/
evaluation/{metrics.csv,logs,variants}/
```

## 4. Dữ liệu

![Ba nguồn dữ liệu và cách chia tập](docs/figures/du_lieu_chia_tap.webp)

| Nguồn | Vai trò | Dùng trong báo cáo |
|---|---|---|
| [ARKitScenes](https://github.com/apple/ARKitScenes) (iPad, có laser Faro) | khoá tham số và held-out | 40 scene chia 29 train / 6 val / 5 held-out theo venue, seed 42; thêm 1 scene held-out bổ sung. Đánh giá 5 val và 4 held-out (các scene còn lại bị loại, lý do ghi ở WORKING_LOG) |
| [Replica](https://github.com/facebookresearch/Replica-Dataset) | test plane gate (có nhãn ngữ nghĩa) | 2 scene dev, 8 scene test; video render từ mesh |
| SMI-3D (tự quay bằng điện thoại) | đo ngoài đời so với thước dây | 8 video đo được, thuộc 5 không gian |

- Chia tập được khoá bằng `data/splits.csv` + `data/splits.lock`. Scene held-out chạy đúng một lần; hàm tính tham số `raise` khi gặp scene held-out.
- Không dùng pose GT để suy tỷ lệ. Mốc tỷ lệ là một đoạn 1–2,5 m, được loại khỏi chỉ số test.
- `*_3dod_mesh.ply` của ARKitScenes là mesh ARKit, **không phải** laser Faro.
- Dữ liệu thô và kết quả từng scene nằm ngoài git. Chi tiết ở [data/README.md](data/README.md).

## 5. Cài đặt môi trường

Đã kiểm trên Windows 11, RTX 4060 Laptop 8 GB, conda env `3d_metric`: Python 3.12, PyTorch 2.5.1 + CUDA 12.1, Open3D 0.19, pycolmap 3.10.

1. **Env Python.** Mở Anaconda Prompt ở thư mục repo. `--dry-run` chỉ in lệnh; bỏ cờ này để cài thật. Chi tiết ở [environment/README.md](environment/README.md).

   ```bash
   # skip (cài gói, mất nhiều phút; chạy trong Anaconda Prompt)
   environment\create_env.bat --dry-run
   ```

2. **VGGT.** Clone [facebookresearch/vggt](https://github.com/facebookresearch/vggt) cạnh repo (`../vggt`); `create_env.bat` cài gói này dạng editable. Trọng số [facebook/VGGT-1B](https://huggingface.co/facebook/VGGT-1B) (`config.json`, `model.safetensors`, khoảng 4,7 GB) đặt ở `../vggt_weights/VGGT-1B` (khoá `vggt.weights_dir`).
3. **COLMAP CLI có CUDA.** Đặt biến môi trường `COLMAP_EXE` trỏ tới `colmap.exe`. Máy phát triển dùng COLMAP 4.0.4 bản CUDA 12.9 (`..\colmap_4.0.4_cuda12\bin\colmap.exe`). Bản 4.2.0 build bằng CUDA 13 cần driver ≥ 580. Nếu không đặt biến, mã tìm `../colmap/bin/colmap.exe`.
4. **Kiểm tra môi trường** (chỉ đọc):

   ```bash
   # check
   python environment/check_env.py
   ```

Lưu ý: `import torch` phải đứng trước `pycolmap`, nếu không sẽ lỗi "DLL load failed" trên Windows. Gói `pipeline` tự xử lý việc này, nên script riêng luôn phải import qua `pipeline`.

## 6. Chạy pipeline

Mọi lệnh chạy từ thư mục repo:

```
python -m pipeline.run --scene <dataset>/<id> [--from-stage X] [--to-stage Y] [--variant V]
```

- `<dataset>` nhận `arkitscenes`, `replica`, `self_collected`, `app`.
- Nếu không ghi `--to-stage`, pipeline dừng ở `export`.
- `--variant` nhận `proposed`, `B0`, `B1`, `B3`, `abl_quality`, `abl_gate`, `refined_struct`, `refined_all`.

Một scene ARKitScenes, từ đầu đến đánh giá:

```bash
# skip (chạy GPU khoảng 17 phút mỗi scene; cần dữ liệu thô của scene)
python -m pipeline.run --scene arkitscenes/42444738 --to-stage vggt
python scripts/click_anchor_2d.py --scene arkitscenes/42444738
python -m pipeline.run --scene arkitscenes/42444738 --from-stage align --to-stage eval
```

1. Chạy `keyframe` → `vggt`.
2. Chấm mốc tỷ lệ: click hai đầu mút trên ≥ 2 keyframe đã đăng ký mỗi đầu (cửa sổ OpenCV). Script tam giác hoá và ghi `L_model` vào `ground_truth/scale_anchor.json`. Độ dài thật `L_real` và các đoạn test do `scripts/annotate_segments.py` chấm trên Faro.
3. Chạy `align` → `eval`. Kết quả nằm ở `evaluation/metrics.csv`, mô hình ở `proposed/export/model.glb`.

Video tự quay: đặt video vào `data/self_collected/<id>/`, chạy `--scene self_collected/<id>`. GT là các đoạn đo thước dây, nhập bằng `scripts/pick_endpoints.py tape`.

Đo hai điểm trên mô hình (toạ độ theo mét):

```bash
# check
python -m pipeline.export.measure --a 0.52 0.75 1.20 --b 1.90 0.75 1.20
```

Các script chuẩn bị dữ liệu, chấm GT, quét tham số và phân tích được liệt kê ở [scripts/README.md](scripts/README.md). Mọi tham số nằm ở [configs/default.yaml](configs/default.yaml) (giải thích ở [configs/README.md](configs/README.md)).

## 7. Chạy ứng dụng

Điện thoại quay có hướng dẫn và lấy pose AR, rồi gửi `capture.zip` lên máy chủ. Máy chủ có GPU chạy pipeline và trả `model.glb`; người dùng xem mô hình và đo hai điểm trên điện thoại. Điện thoại không chạy VGGT hay COLMAP.

```bash
# skip (máy chủ chạy liên tục, không kết thúc)
python -m uvicorn app.backend_fastapi.main:app --host 0.0.0.0 --port 8000
```

![App đo hai điểm trên bốn mô hình tự thu](docs/figures/app_do_tu_thu.jpg)

*Ứng dụng (bản Windows) đo hai điểm trên bốn mô hình tự thu (báo cáo v14, Hình 5.2).*

- Build APK bằng Unity 6000.5 theo lệnh ở [app/README.md](app/README.md). Kết quả là `app/unity_app/Build/Room3D.apk` (Android ≥ 8.0, máy hỗ trợ ARCore).
- Điện thoại và PC phải cùng mạng Wi-Fi. Mở cổng 8000 trên tường lửa, rồi nhập `http://<IP LAN của PC>:8000` trong app.
- Có hai chế độ tỷ lệ: `ar` (theo quỹ đạo ARCore) và `tape` (chạm hai đầu mút một đoạn rồi nhập số đo thước dây).
- Kiểm thử không cần điện thoại: đóng gói một scene ARKitScenes bằng `scripts/arkit_to_capture.py`, rồi gửi lên `POST /jobs`.

## 8. Kiểm tra

```bash
# skip (khoảng 40 giây)
python -m pytest tests -q
python -m ruff check .
python scripts/check_docs.py
```

`check_docs.py` kiểm các điều sau:
- README khớp hai chiều với `configs/default.yaml`.
- README mỗi module đủ các mục bắt buộc.
- Số công thức nằm trong (1)–(37).
- Link tương đối trỏ tới file có thật.
- Các khối lệnh `# check` chạy được.

## 9. Tài liệu và báo cáo

- Báo cáo đồ án (`.docx`) và slide thuyết trình (`.pptx`): nằm ở `Docs/NopBai/` trong thư mục làm việc `3D_Metric/`, ngoài repo.
- Đề cương: `Docs/TaiTao3D_Metric_3DMeph.pdf` và bản đính chính `Docs/TaiTao3D_Metric_3DMeph_DinhChinh.pdf`. README trích dẫn theo **ĐC §x** (mục) và **(n)** (số công thức).
- 29 tài liệu tham khảo, kèm link PDF và link arXiv/DOI: [docs/README.md](docs/README.md#tài-liệu-tham-khảo).
- Kế hoạch triển khai: [docs/PLAN_v4.md](docs/PLAN_v4.md). Nhật ký và số đo từng việc: [WORKING_LOG.md](WORKING_LOG.md).

## 10. Giới hạn đã biết

- **Phụ thuộc một mốc tỷ lệ.** Sai số của đoạn mốc lan sang mọi phép đo. Mốc phải dễ nhìn, không nằm trên gương hay kính, và được chấm thủ công trước bước `align`.
- **Phụ thuộc khung COLMAP.** Fusion dùng điểm MVS làm khung nên không sinh điểm ở vùng COLMAP thiếu. SfM hỏng (47204552, 47331622) kéo theo mọi cấu hình dùng khung COLMAP.
- **Fusion khi VGGT yếu.** Vị trí điểm lấy từ VGGT kể cả khi mọi trọng số gần 0. Ở phòng nhiều kính và bề mặt phản chiếu, kết quả nhiễu hơn COLMAP.
- **Nhận nhầm sàn.** Mặt giường hoặc đồ đạc có thể bị gán là sàn, nên gốc độ cao sai. Khoảng cách giữa hai điểm không bị ảnh hưởng.
- **Quy mô đánh giá nhỏ.** 4 scene held-out, 5 không gian tự thu, mỗi đoạn chỉ đo và chấm một lần. Plane gate chỉ đánh giá trên Replica.
- **Ứng dụng.** Chưa đối chiếu với thước dây trên điện thoại. Chế độ `tape` chưa chạy trên điện thoại thật.
