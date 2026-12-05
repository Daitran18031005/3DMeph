# environment/

Dựng và kiểm tra môi trường conda `3d_metric` (Windows, GPU NVIDIA).

| File | Làm gì |
|---|---|
| `baseline-requirements.txt` | ghim các gói nền của env (đo bằng `pip list` ngày 17/10/2026), không gồm torch và vggt |
| `../requirements.txt` | gói **bổ sung** (hiện có `pytest`) |
| `create_env.bat` | tạo hoặc cập nhật env: cài torch CUDA 12.1, gói nền, gói bổ sung, `vggt` (editable, `--no-deps`), rồi chạy `check_env.py` |
| `check_env.py` | kiểm tra chỉ đọc: torch + CUDA + VRAM, thứ tự import `torch → pycolmap`, thư viện bắt buộc, `colmap.exe`, `nvidia-smi` |

## Dùng

Mở **Anaconda Prompt** ở thư mục gốc repo:

```bat
environment\create_env.bat --dry-run
environment\create_env.bat
```

- `--dry-run` chỉ in lệnh.
- `--recreate` xoá env rồi tạo lại.
- `--with-weights` cho `check_env.py` tải trọng số `facebook/VGGT-1B` từ Hugging Face.
- Nếu env `3d_metric` đã có, script bỏ qua bước tạo và chỉ cài hoặc cập nhật gói.
- `VGGT_DIR` là repo vggt, mặc định `..\vggt` so với repo.
- File `.bat` chỉ dùng ký tự ASCII để tránh lỗi mã hoá của `cmd.exe`.

**COLMAP:** đặt biến môi trường `COLMAP_EXE` (mức User) trỏ tới `colmap.exe` bản có CUDA. Nếu không đặt, mã tìm `../colmap/bin/colmap.exe` so với repo.

- Máy phát triển dùng **COLMAP 4.0.4, CUDA 12.9.1**: `COLMAP_EXE = D:\Nghien_Cuu\3D_Metric\colmap_4.0.4_cuda12\bin\colmap.exe`, tải từ GitHub releases của COLMAP.
- Bản 4.2.0 build bằng CUDA 13 nên không thấy GPU với driver 573.22 (cần ≥ 580).
- Stage `mvs` (`patch_match_stereo`) bắt buộc COLMAP có CUDA.

Kiểm tra riêng: `python environment/check_env.py`.

## Điều cần biết

- **`import torch` phải đứng trước `pycolmap`.** Nếu `import open3d` hoặc `import cv2` chạy trước `pycolmap`, Windows báo "DLL load failed". `check_env.py` chỉ cảnh báo các thứ tự này; riêng `torch → pycolmap` là bắt buộc.
- Env dùng `pycolmap 3.10.dev0` (bản dev có CUDA). `baseline-requirements.txt` ghim `pycolmap==3.10.0` (PyPI). Sau khi cài, chạy lại `tests/test_colmap_compat.py` để kiểm pycolmap đọc được model do COLMAP CLI ghi. Pipeline chỉ dùng pycolmap để đọc model.
- `torch 2.5.1+cu121` cài từ `https://download.pytorch.org/whl/cu121`. `vggt/requirements.txt` ghim `torch==2.3.1`, nên **không** cài `vggt` bằng file đó.
- Môi trường đã kiểm: Windows 11, RTX 4060 Laptop 8.188 MiB, driver 573.22, Python 3.12, COLMAP 4.0.4 có CUDA.
- Baseline B2 (`scripts/unidepth_depth.py`) cần env riêng có UniDepth (numpy ≥ 2), không cài vào `3d_metric`. Env này đã xoá ngày 06/12/2026; kết quả B2 vẫn còn trong cây scene. Muốn chạy lại thì dựng env từ repo [UniDepth](https://github.com/lpiccinelli-eth/UniDepth).
