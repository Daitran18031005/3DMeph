# reports/

Thống kê kiểm tra và khám phá dữ liệu ARKitScenes. Thư mục nằm trong `.gitignore`; chỉ README này được commit.

- `statistics/validation_report.csv`: đầu ra của `scripts/validate_dataset.py` (toàn vẹn và định dạng asset).
- `statistics/eda_stats.csv`: đầu ra của `scripts/explore_dataset.py` (độ mờ, phơi sáng, depth, mesh; đo trên `lowres_wide` 256×192).

Trong CSV, trung vị `blur_mean` của 40 scene là 581. Đây là số cũ của đề cương, **không dùng** làm cấu hình: `V_ref` đo lại trên `vga_wide` của các scene Validation (xem `configs/README.md`).
