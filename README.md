# F1 Optimization Lab

Môi trường thực nghiệm tối ưu hóa chiến thuật pit/lốp F1.

**Trạng thái:** đã triển khai nền giải tích (Phase 1). Ghost Lab, Race Arena,
vật lý 2D, catalog nhiều map và UI React là các giai đoạn tiếp theo, chưa có
trong bản này. Kế hoạch đầy đủ:
`/home/hexx/F1_Optimization-/implementation_plan.md`.

## Cài đặt

Python >=3.10, NumPy và SciPy. Từ môi trường ảo:

```bash
python -m pip install -e /home/hexx/F1_Optimization-
```

Nếu dùng uv:

```bash
uv pip install --python /home/hexx/F1_Optimization-/.venv/bin/python -e /home/hexx/F1_Optimization-
```

Core không cần sklearn, Streamlit, FastF1 hoặc Matplotlib. Nhóm tùy chọn:
`[legacy]`, `[data]`, `[plots]`, `[web]`, `[test]`. Khai báo web dependency chưa
đồng nghĩa web app đã được triển khai.

## Chạy đối chứng ngay

Các lệnh sau dùng môi trường ảo của repository:

```bash
/home/hexx/F1_Optimization-/.venv/bin/python -m f1lab profiles

/home/hexx/F1_Optimization-/.venv/bin/python -m f1lab solve \
  --solver dp --profile legacy_monza --detailed \
  --output /home/hexx/F1_Optimization-/output/nominal_dp.json

/home/hexx/F1_Optimization-/.venv/bin/python -m f1lab solve \
  --solver daga --profile artifact_silverstone --temperature 45 \
  --population 60 --generations 50 --seed 42

/home/hexx/F1_Optimization-/.venv/bin/python -m f1lab benchmark \
  --profile legacy_monza --seeds 10 --population 60 --generations 50 \
  --output /home/hexx/F1_Optimization-/output/monza_benchmark.json
```

Có thể tùy chỉnh `--laps`, `--pit-loss`, `--min-stint`, `--min-stops`,
`--max-stops`, `--cliff hard|soft`, `--no-same-compound`.
Solver có `dp`, `daga`, `sga`, `greedy`. Benchmark lưu từng seed, chiến thuật,
lap/stint, lịch sử hội tụ, runtime, evaluation count, CI và kiểm định paired.
Tham số số vòng/số pit bất khả thi được báo lỗi, không sửa ngầm.

### Profile và nguồn dữ liệu

- `legacy_monza` / `legacy_silverstone`: nominal cũ để tái lập kết quả.
- `artifact_monza` / `artifact_silverstone`: đọc hệ số thật sự từ JSON fit đã có;
  không tự gọi đây là dữ liệu thật đã hiệu chuẩn.
- Nominal Silverstone pit=21.5s và artifact Silverstone pit=25s được giữ riêng.
- DP chính xác trong mô hình giải tích và bộ ràng buộc được chọn, không phải
  nghiệm tối ưu của một cuộc đua vật lý nhiều xe.
- Hai thuật toán hòa hoặc kiểm định không tính được thì `p_value=null` kèm
  lý do; không tạo p-value giả hoặc tự kết luận thuật toán nào vượt trội.

### Tái tạo fit synthetic, không ghi đè model cũ

```bash
/home/hexx/F1_Optimization-/.venv/bin/python -m tyre.train \
  --circuit monza --seed 42 --no-plots \
  --output-root /home/hexx/F1_Optimization-/output/training

/home/hexx/F1_Optimization-/.venv/bin/python -m f1lab solve --solver dp \
  --artifact /home/hexx/F1_Optimization-/output/training/tyre/models/tyre_params_monza.json
```

Muốn xuất hình fit, bỏ `--no-plots` và cài nhóm `[plots]`.

## Kiểm thử

```bash
/home/hexx/F1_Optimization-/.venv/bin/python -m unittest discover \
  -s /home/hexx/F1_Optimization-/tests -t /home/hexx/F1_Optimization- -v

/home/hexx/F1_Optimization-/.venv/bin/python -m unittest discover \
  -s /home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/tests -v
```

Nền toán: `/home/hexx/F1_Optimization-/f1lab/`.
Audit và giới hạn: `/home/hexx/F1_Optimization-/docs/model_audit.md`.
Kết quả sinh ra ở `/home/hexx/F1_Optimization-/output/` được gitignore;
benchmark/model lịch sử không bị ghi đè mặc định.

## Dashboard Streamlit cũ

Cài nhóm `[legacy]`, sau đó:

```bash
/home/hexx/F1_Optimization-/.venv/bin/python -m streamlit run \
  /home/hexx/F1_Optimization-/thanh_vien_1_algorithm_ga/app.py
```

Dashboard này có lựa chọn profile và seed; chưa phải giao diện replay mới.