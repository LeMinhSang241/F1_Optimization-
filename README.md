# F1 Optimization Lab / APEX

Lab local cho môn học tối ưu hóa: chỉnh mô hình, so sánh chiến thuật pit/lốp ×
controller preset, chạy thực nghiệm tái lập, xem telemetry/replay và xuất báo cáo.
Đây là **mô hình thực nghiệm giảm bậc, chưa hiệu chuẩn F1 thực tế**, không phải game
hay digital twin chuyên nghiệp. Hình đường đua có nguồn không đồng nghĩa có
centerline, pit lane, chiều chạy hoặc bộ tham số lốp thực đã kiểm chứng.

## Chạy giao diện

Tại thư mục repository, với Python 3.14 đã được kiểm thử và Node >=22:

```bash
uv venv .venv --python 3.14                       # chỉ khi chưa có venv
uv pip install --python .venv/bin/python -r requirements-lab.lock
uv pip install --python .venv/bin/python --no-deps -e .
npm --prefix frontend ci
.venv/bin/python scripts/run_lab.py --build
```

Mở **http://127.0.0.1:8000**. Một backend phục vụ cả React build và API;
không phải GUI DeepSeek Harness ở cổng 3080. Chọn `--port 8001` nếu 8000 đang bận;
launcher không tự tắt server khác. API chỉ nhận request loopback; không có tài
khoản, thực thi code Python người dùng nhập hoặc Supabase. Chỉ dùng local/trusted.
Dừng bằng Ctrl+C; batch được lưu để có thể resume sau khi mở lại.

Không dùng `uv` có thể dùng `python -m venv .venv`, sau đó
`.venv/bin/python -m pip install -r requirements-lab.lock` và
`.venv/bin/python -m pip install --no-deps -e .`.
Lockfile chọn runtime Python 3.14; các Python khác cần resolve/test tương thích
riêng theo [pyproject.toml](pyproject.toml), không mặc định mọi binary wheel có sẵn.
Numerical wheel có map/preset offline; giao diện/launcher hiện chạy từ source checkout.

## Ba trang — ưu tiên xem xe đua

- **Race Viewer:** một canvas lớn chiếm phần chính màn hình, bên phải chỉ có
  thứ hạng/timing và config xe đang chọn. Xe dùng thân/kính/đèn vẽ thích nghi từ
  TrafficJudge (MIT), không dùng glyph khối cũ. Theo xe hoặc toàn cảnh,
  play/pause/seek/speed, pan/zoom/minimap, trails và event. Ghost không cản nhau;
  Arena có tương tác/pit/SC ở mức giảm bậc. Setup/garage/model/map/preset nằm trong
  drawer, không chiếm cột trái. Config **recorded** tách rõ **next run**.
- **Analysis:** bảng run/lap/stint/event/generation, chọn cohort/treatment,
  tìm/sort/chọn cột, toàn bộ plot/thống kê/paired comparison và export. Model/map
  editor và provenance vẫn truy cập được từ drawer, không thành trang thứ tư.
- **Full Experiments:** pipeline end-to-end có các stage reference → tuning →
  ablation → sensitivity → physical validation → holdout; preview ngân sách rồi
  chạy/cancel/resume và mở từng stage trong Analysis. Tab Custom matrix giữ khả
  năng tự thiết kế map/model × solver × pace × line × seeds. Có preset smoke,
  research và extended với giới hạn thời gian/worker/case, không cố tình chờ để
  chạy lâu. Chuẩn bị notebook/source/shard kit Kaggle là **download only**,
  không tự xác thực hay gửi kernel.

Trong Session drawer có thể thêm nhiều xe, chọn DAGA/SGA/Greedy hoặc stint thủ
công, pace balanced/push/save, line preset, SC/VSC/nhiệt độ và replanning. Dữ liệu
runtime lưu trên SQLite/artifact local; lưu/import/export setup và geometry
sandbox JSON không ghi đè artifact lịch sử. Xem [an toàn credentials](docs/credential_safety.md)
và [Kaggle campaign](docs/kaggle_campaigns.md) trước khi dùng tài nguyên từ xa.

## Ba mức mô hình — không trộn cách diễn giải

| Mức | Mục đích | Đối chứng |
|---|---|---|
| `analytical` | Tổng thời gian giải tích, suy giảm bậc hai, fuel/track, luật/cliff | DP exact trong đúng miền/rules đã khai báo |
| `track_based` | Speed envelope theo curvature, tăng tốc/phanh, wear/fuel midpoint; evaluator nhanh cho tối ưu | Surrogate, không phải nghiệm vật lý toàn cục |
| `full_2d` | Fixed-step lực dọc/ngang, friction circle, hướng/lateral, wear/fuel, pit/interaction | Finish time sinh từ dynamics; so với surrogate bằng residual, không gọi optimality gap |

`t_base/d1/d2/alpha_fuel/gamma_track` là hệ số thời gian của analytical, **không
được coi là hệ số ma sát**. Trong physical mode, life scale `l_max` được ánh xạ
công khai sang wear-distance; μ, aero và lực kéo/phanh là ước lượng riêng.
Chỉnh d1/d2 không làm replay vật lý thay đổi một cách giả tạo. Không cộng lại
penalty thời gian fuel/wear đã thể hiện trong lực/chuyển động.

**Pit:** analytical/track_based `pit_loss_s` là chi phí thêm cố định. Full 2D
`pit_service_s` là thời gian đứng thay lốp (mặc định 2.5 s); `pit_loss_s` là alias
service trong mode này, không phải tổng tổn thất pit. Entry/transit/braking/exit
được mô phỏng riêng. Optimizer dùng ước lượng chênh lệch branch so với bypass;
actual finish time có thể khác dự đoán và residual được ghi lại.

**SC replanning:** bounded snapshot suffix search giữ nguyên lịch sử, compound
hiện tại, fuel và tyre age/wear; dự báo thời lượng flag theo giả định công khai,
không nhìn trước lịch ngẫu nhiên. Đây không phải DAGA warm-population reuse hay
DP tối ưu toàn bộ Arena. Pace hiện theo xe, chưa chuyển preset riêng từng stint.

## Chiến dịch nghiên cứu hoàn chỉnh / Kaggle kit

```bash
.venv/bin/python -m f1lab campaign --preset smoke --preview
.venv/bin/python -m f1lab campaign --preset smoke --workers 2 --store output/lab
.venv/bin/python -m f1lab campaign --preset research --preview
.venv/bin/python -m f1lab campaign --preset extended --preview
.venv/bin/python -m f1lab campaign --preset research --kaggle-bundle output/kaggle-kit.zip --shards 3
```

Preset hiện tại: smoke **14 case / 5 phút trần**, research **612 case / 4 giờ
trần**, extended **3.172 case / 12 giờ trần**. Đây là **trần ngân sách active**, không
phải thời lượng dự đoán hay cam kết mọi case hoàn thành; stage/denominator và
chi phí cụ thể phải xem lại preview sau mỗi lần chỉnh toán. Budget chia trên
các shard, resume không tự reset thời gian đã dùng. Không chạy research/extended
mặc định khi mở app; chọn rõ rồi xác nhận chạy trong UI.

Kaggle kit chứa notebook CPU-only, source/config/map có checksum và deterministic
paired shards. Nó **không chứa token, không gửi job, không xoay tài khoản để vượt
quota**. Notebook chạy trong tài nguyên hợp lệ do người dùng tự cấp; phải thu hồi
mọi token đã gửi vào chat và tạo lại riêng tư. Sau khi chạy, tải shard result JSON
và dùng collector để giữ missing/failed counts, xác minh source/plan/case và chống
nhập trùng. Xem [hướng dẫn chi tiết](docs/kaggle_campaigns.md).

## Chạy headless

```bash
.venv/bin/python -m f1lab profiles
.venv/bin/python -m f1lab tracks
.venv/bin/python -m f1lab solve --solver dp --profile legacy_monza --detailed \
  --output output/nominal_dp.json
.venv/bin/python -m f1lab benchmark --profile legacy_monza --seeds 10 \
  --population 60 --generations 50 --output output/benchmark.json
.venv/bin/python -m f1lab experiment configs/experiments/quick_compare.json --preview
.venv/bin/python -m f1lab experiment configs/experiments/quick_compare.json \
  --workers 2 --store output/lab --output output/quick_compare.json
.venv/bin/python -m f1lab race configs/lab_demo.json --output output/demo_race.json
.venv/bin/python -m f1lab export EXPERIMENT_ID --store output/lab --format csv
```

Preset batch: [quick compare](configs/experiments/quick_compare.json),
[ablation](configs/experiments/ablation.json), [Arena paired](configs/experiments/arena_paired.json),
[replanning](configs/experiments/replanning.json), [full catalog](configs/experiments/full_catalog.json).
**Preview full catalog trước**: chi phí tăng theo tích các trục; không tự chạy
hàng nghìn replay mỗi lần mở UI. Mặc định hai process worker, giới hạn thread BLAS;
chỉ lưu replay theo policy none/all/selected/top. Full runtime và optimizer runtime
là hai đại lượng khác nhau.

Resume:

```bash
.venv/bin/python -m f1lab experiment configs/experiments/quick_compare.json \
  --resume EXPERIMENT_ID --store output/lab --workers 2
```

Spec, model/map và fingerprint nguồn toán phải khớp; không ghép kết quả từ code
đã đổi vào cùng một experiment. Tạo experiment mới sau khi sửa toán là chủ ý.

## Thống kê có thể kiểm tra lại

- Tách optimizer seed/environment seed, giữ cùng biến cố ngoại sinh giữa các
  ứng viên; Arena giữ reference field và xoay grid theo cùng protocol.
- Lưu requested/executed/success/invalid/DNF/failed/cancelled/missing riêng.
  Không xếp hạng bằng mean của các lần sống sót khi cohort thiếu/hỏng.
- CI/kiểm định chỉ mô tả đơn vị seed hợp lệ; lặp seed môi trường trên bài toán
  giải tích xác định không tạo thêm bằng chứng độc lập. Ties/không đủ mẫu/lỗi
  kiểm định có lý do và `p_value=null`, không dựng significance.
- So trong cohort cùng cấu hình; tổng hợp nhiều map dùng rank/gap chuẩn hóa,
  không lấy mean giây thô giữa Monaco và Spa. Giữ tuning và evaluation map/seed
  riêng khi muốn tuyên bố tổng quát hóa.
- Nominal Monza vẫn có regression **4497.997 s**; nhiều chiến thuật cùng tối ưu.
  Kết quả phase 1 corrected SGA/DAGA đều đạt DP ở ngân sách 3,000 evaluations;
  không chứng minh DAGA vượt SGA.

Nguồn model: `legacy_*` là nominal cũ, `artifact_*` đọc JSON fit đã có nhưng
nguồn chưa xác minh; `synthetic_generic` là sandbox công khai không hiệu chuẩn.
Pipeline fit hiện dùng synthetic telemetry:

```bash
.venv/bin/python -m tyre.train --circuit monza --seed 42 --no-plots \
  --output-root output/training
```

FastF1 là nhóm data tùy chọn, import lazy; không yêu cầu mạng để chạy lab offline.
Xem [nguồn dữ liệu](docs/data_sources.md) trước khi diễn giải pit loss/fit từ dữ liệu thật.

## Kiểm thử và tài liệu

```bash
OPENBLAS_NUM_THREADS=1 .venv/bin/python -m unittest discover -s tests -t . -v
OPENBLAS_NUM_THREADS=1 .venv/bin/python -m unittest discover -s thanh_vien_1_algorithm_ga/tests -v
npm --prefix frontend test
npm --prefix frontend run build
OPENBLAS_NUM_THREADS=1 .venv/bin/python scripts/validate_catalog.py --workers 2
```

[Implementation plan](implementation_plan.md) · [Model audit](docs/model_audit.md) ·
[Physics và giới hạn](docs/physics_model.md) · [Experiment protocol](docs/experiment_protocol.md) ·
[Third-party notices](THIRD_PARTY_NOTICES.md).
Artifacts runtime/SQLite/replay nằm trong `output/` (gitignored), không ghi đè
model hay benchmark lịch sử. UI/physics đẹp hoặc chạy hết vòng không đồng nghĩa
mô hình đã có độ chính xác thực tế.

Dashboard Streamlit cũ vẫn dùng được nếu cài nhóm `[legacy]`:
`.venv/bin/python -m streamlit run thanh_vien_1_algorithm_ga/app.py`.
