# Bộ bằng chứng DS106 — bản cuối 2026-12-05

## 1. Tình trạng bàn giao

Đây là bộ bằng chứng **đã terminal**, dùng để viết tiếp báo cáo khoảng 30 trang.
Không còn campaign/experiment nào ở trạng thái queued, running hay cancelling.
Báo cáo gốc `DS106_F1.zip` được giữ nguyên byte-for-byte; mọi nhận xét, bảng kiểm
chứng và kết quả mới nằm ở lớp tài liệu riêng.

| Hạng mục | Kết quả |
|---|---:|
| Extended 5 vòng | 3.172 / 3.172 thành công |
| Full-distance 52/53 vòng + physics 30 vòng | 5.976 / 5.976 thành công |
| **Tổng trial** | **9.148 / 9.148** |
| Failed / invalid / DNF / missing | 0 / 0 / 0 / 0 |
| Source fingerprint | `47fc93604531202d91205d3b723be59078c1399e5e56bed1817cb241fced685d` |
| Numerical implementation fingerprint | `a48604d57fc02cc42d5af5e186588599a030d4162528553087a94e9aa50018d8` |
| Active wall time full-distance | 14.133 giây (≈3 giờ 56 phút) |
| Active wall time extended | 1.994 giây (≈33 phút) |

Full-distance từng bị ngắt ít nhất ba lần (checkpoint 5.303, 5.466, 5.612 case).
Các lần resume đọc lại SQLite, giữ nguyên case đã hoàn thành và không chạy lại
case cũ. Vì vậy manifest ghi nhiều code revision (các commit tài liệu/tooling),
nhưng numerical fingerprint và source fingerprint không đổi. Nhật ký chi tiết ở
`docs/run_completion_2026-12-05.md`; không có nhãn “running” cũ nào được dùng làm
kết quả cuối.

Checksum chính:

| File | SHA256 |
|---|---|
| `full-distance-result.json` | `beafd322f9670a2c01a36a529179881cc8c0ee89e3f4799c940be76828f09bbf` |
| `extended-result.json` | `702b1f47aa65ee7acce98b4217e820aef75fbee17adebd478d496aeca31a7c2c` |
| Full campaign report | `5cc83b229597154316b0804431b4b77cb306910071456fa5bde03e93b4f962b3` |
| Extended campaign report | `32d0fe10b25933651fcd72975dd7ee24f544432ae0251651c93ad12138fb6679` |
| `FINAL_EVIDENCE_LEDGER.json` | `c23586f153c1bef8c80cfd328cb255978d66ba24501c5fb1b112fa5daad05035` |
| `timestep-audit.json` | `8473a0b486859148da13d990f8f07a50251ce870e868edbeb87236cd74c0460f` |
| Báo cáo gốc `DS106_F1.zip` | `87015a69242cc5154ebe95a6701872cbb81d55e244d99e9c4bafecfedbaeaad7` |

## 2. Đủ cho báo cáo 30 trang chưa?

**Đủ nền cho một báo cáo môn học nghiêm túc** về xây dựng mô hình, exact
reference, đánh giá heuristic, thiết kế thực nghiệm, hiệu ứng âm tính và giới hạn
mô hình. **Chưa đủ để tuyên bố mô hình dự đoán chiến thuật F1 thực tế**, hiệu
chuẩn telemetry, hay một thuật toán vượt trội phổ quát.

Có thể bảo vệ tốt các kết luận:

1. Công thức stint và bất biến thứ tự trong mô hình analytical tĩnh.
2. DP exact trên đúng miền khai báo; gap của GA khi cùng evaluator.
3. Budget thấp SGA thường tốt hơn DAGA; budget cao hai bên gần hòa.
4. Bài 5 vòng bão hòa, không dự đoán được budget response của bài dài.
5. Ablation có hiệu ứng nhỏ, phụ thuộc điều kiện; không có thành phần “cần thiết
   tuyệt đối”.
6. SC/VSC replanning trong thiết kế này không tạo lợi ích robust.
7. Physics 30 vòng kích hoạt trade-off tyre/pace/stop, nhưng surrogate lệch lớn
   và ranking DAGA/SGA không ổn định.
8. Holdout DAGA mean nhỉnh hơn, nhưng SGA vẫn thắng nhiều cell; không universal.

Không nên bảo vệ các kết luận:

- DAGA là thuật toán tốt nhất hoặc vượt SGA một cách công bằng.
- Mô hình đã calibrated với F1 thực tế.
- SC luôn có lợi hoặc luôn vô dụng ngoài các cửa sổ đã thử.
- Hai stop luôn tối ưu ngoài miền `K_max=2`.
- Surrogate residual là optimality gap.
- 4,37 s timestep là error bound toàn cục.
- Kết quả 5 vòng suy ra được cho 52/53 vòng.

## 3. Cách đọc gói

Thứ tự khuyến nghị:

1. `README_EVIDENCE.md` (file này): trạng thái, kết luận, cảnh báo.
2. `PACKAGE_MANIFEST.json`: inventory, SHA256 từng file, Git HEAD, exclusions,
   secret-scan và lý do loại file.
3. `repository/docs/report_final_results_2026-12-05.md`: bảng kết quả cuối đầy
   đủ để viết báo cáo.
4. `repository/docs/report_review_claims.md`: đối chiếu 14 bảng báo cáo gốc.
5. `repository/docs/report_method_sufficiency.md`: công thức, DP/rules, SC đúng mã.
6. `repository/output/report_review/2026-12-04/FINAL_EVIDENCE_LEDGER.json`: xác
   nhận requested/observed/successful, fingerprint, plan hash.
7. `repository/output/report_review/2026-12-04/final_analysis/`: CSV đầy đủ và
   `analysis.md`.
8. `repository/output/report_review/2026-12-04/final_primary_figures/`: 32 hình
   PNG/SVG, caption và dữ liệu companion.
9. `report/original/DS106_F1.zip`: báo cáo gốc không sửa.
10. `report/review/`: bản giải nén, asset lịch sử, verification và kết quả cuối.

Các đường dẫn trong ZIP:

- `repository/`: snapshot repo tại thời điểm đóng gói, gồm source, docs, tests,
  configs, maps, frontend build, `output/` và toàn bộ kết quả/log/SQLite.
- `report/original/DS106_F1.zip`: báo cáo gốc byte-for-byte.
- `report/review/`: bản review ngoài repo; có thể trùng checksum với
  `repository/output/report_review/...`, không phải sample mới.
- `history/repository.bundle`, `history/git-log.txt`, `history/git-status.json`:
  full reachable Git history; khôi phục bằng `git clone history/repository.bundle`.
- `PACKAGE_MANIFEST.json`: danh sách file, size, SHA256, transformation,
  exclusions. Manifest không tự hash chính nó.

## 4. Kết quả cuối — bảng tóm tắt

Chi tiết đầy đủ ở `docs/report_final_results_2026-12-05.md`. Tóm tắt:

### 4.1. Exact DP dài vòng

- 18 cấu hình analytical (Monza 53 / Silverstone 52 vòng; 24/42/55 °C; pit
  12/23/35 s; hard cliff; tối đa 3 stop).
- DP tối ưu dùng 1 stop ở 3 cấu hình, 2 stop ở 9, 3 stop ở 6. Câu “hai stop luôn
  thắng” chỉ đúng trong miền `K_max=2`.
- Greedy cách DP 0,4336–47,5476 s; trung vị 17,3743 s.
- 2.160/2.160 budget row và 300/300 ablation row join đúng evaluator; 0
  unmatched, 0 negative-reference violation.

### 4.2. Budget response dài vòng

| Budget | DAGA exact hit /360 | SGA exact hit /360 | DAGA nhanh / hòa / SGA nhanh | Mean DAGA−SGA |
|---:|---:|---:|---:|---:|
| 100 | 69 | 87 | 78 / 57 / 225 | +2,0904 s |
| 400 | 204 | 243 | 54 / 198 / 108 | +0,2573 s |
| 1200 | 280 | 276 | 44 / 273 / 43 | −0,0531 s |

Ở budget thấp SGA thường tốt hơn; budget cao gần hòa. Tăng budget thực sự có ích
trên bài dài (DAGA 100→1200: 256 tốt hơn / 104 hòa / 0 xấu hơn; SGA: 239 / 121 /
0). DAGA không phải trajectory lồng nhau vì cooling schedule đổi theo tổng
generation; 4 và 10 cặp xấu hơn ở DAGA là run khác, không phải bug best-so-far.

### 4.3. Ablation dài vòng

60 cặp mỗi biến thể, baseline 400 evaluation, 42 °C, pit 23 s:

| Biến thể | Tốt / hòa / xấu | Mean delta | Exact hit /60 |
|---|---:|---:|---:|
| `neutral_repair` | 15 / 37 / 8 | +0,0829 s | 49 |
| `no_adaptive` | 8 / 44 / 8 | +0,0100 s | 41 |
| `no_chaos` | 4 / 47 / 9 | +0,0532 s | 36 |
| `no_split_merge` | 7 / 44 / 9 | +0,1541 s | 38 |
| baseline | — | — | 40 |

Không có Holm-significant trong 20 within-cohort ablation contrasts. Không được
viết “mọi thành phần đều cần thiết”.

### 4.4. Sensitivity 30 vòng

2.160 row track surrogate, DAGA–SGA cùng cell:

| Pace | DAGA nhanh / hòa / SGA nhanh | Mean DAGA−SGA |
|---|---:|---:|
| balanced | 100 / 38 / 102 | +0,278 s |
| push | 96 / 23 / 121 | +0,469 s |
| save | 121 / 28 / 91 | +0,527 s |

Mean dương nhưng DAGA thắng nhiều cặp hơn ở `save`; outlier/condition effect lớn.
Không có Holm-significant same-pace contrast. Stop count 1/2/3 thay đổi rõ, chứng
minh bài 30 vòng kích hoạt phân bổ stint — khác bài 5 vòng.

### 4.5. Physics 30 vòng

864 row, 48 same-pace cell:

| Map | DAGA nhanh hơn | Hòa | SGA nhanh hơn |
|---|---:|---:|---:|
| Monza | 5 | 1 | 6 |
| Silverstone | 7 | 0 | 5 |
| Bahrain | 4 | 0 | 8 |
| Barcelona | 5 | 0 | 7 |
| **Tổng** | **21** | **1** | **26** |

Mean DAGA−SGA +0,399 s; median +0,0452 s; range −1,6774…+3,3814 s. 13/48 cell
có |delta| < 0,1 s; 32/48 < 1 s. Không universal winner.

Hiệu ứng factor (288 cặp DAGA/SGA):

- 30→50 °C: tất cả chậm hơn +122,59…+261,36 s; 126 cặp thêm stop, 1 giảm.
- service 2,5→12 s: tất cả chậm hơn +9,25…+39,95 s; 118 cặp giảm stop.
- balanced→push: tất cả nhanh hơn −50,24…−115,05 s; 56 cặp thêm stop.
- balanced→save: tất cả chậm hơn +208,84…+356,39 s; 57 cặp giảm stop.

Surrogate residual 252,27–374,63 s (mean 312,82 s). Đây là model discrepancy,
không phải optimality gap.

### 4.6. SC/VSC replanning

96 row, 48 cặp on/off; 48 quyết định, 7 update, 4.037 suffix evaluation.

| Stage | Cặp | Nhanh / hòa / chậm | Mean delta |
|---|---:|---:|---:|
| SC sớm/giữa | 16 | 2 / 13 / 1 | −0,00719 s |
| SC/VSC muộn | 32 | 0 / 28 / 4 | +0,07468 s |

Không có discounted pit boundary; update là điều chỉnh nhỏ stint. Bốn update muộn
là cùng một seed/plan lặp qua bốn điều kiện, không phải bốn khám phá độc lập.
Không có lợi ích robust; cũng không kết luận policy vô dụng ngoài thiết kế này.

### 4.7. Arena và holdout

- Arena 72 row, finite grid: Monza DAGA 8/12 cell, greedy 4/12, SGA 0/12;
  Bahrain DAGA 9/12, SGA 3/12. Không p-value, không IID.
- Holdout 288 row, 3 map mới:

| Map | DAGA mean | SGA mean | Greedy mean | DAGA/SGA/Tie |
|---|---:|---:|---:|---:|
| Spa | 4262,314 | 4263,238 | 4383,827 | 7 / 9 / 16 |
| Suzuka | 3830,753 | 3833,438 | 3929,494 | 8 / 16 / 8 |
| Red Bull Ring | 2715,220 | 2716,853 | 2768,295 | 24 / 8 / 0 |

DAGA mean nhỉnh hơn nhưng SGA thắng nhiều cell; không có Holm-significant holdout
contrast. Greedy chậm hơn rõ nhưng không phải baseline tối ưu.

### 4.8. Extended 5 vòng

- 3.172/3.172 thành công.
- Budget 200→600: 160/160 cặp mỗi solver giữ nguyên strategy/objective; bài
  5 vòng bão hòa.
- DAGA vs SGA: 100 DAGA nhanh / 44 hòa / 16 SGA nhanh; mean −0,7943 s.
- Ablation: `no_adaptive`, `no_chaos`, `no_split_merge` hòa baseline 160/160;
  `no_physics_repair` mean +0,6333 s (16 tốt / 64 hòa / 80 xấu).
- Replanning: 128 quyết định, 4 update, 12.576 suffix evaluation.

## 5. Những kết quả ngược kỳ vọng — phải viết đúng

1. **5 vòng không đại diện cho bài dài.** Budget 200→600 bão hòa ở 5 vòng, nhưng
   100→1200 ở 52/53 vòng cải thiện 256/360 cặp DAGA và 239/360 cặp SGA.
2. **SGA không yếu hơn DAGA ở budget thấp.** Trên bài dài, budget 100 SGA nhanh
   hơn 225/360 cặp; budget 1200 gần hòa. Điều này ngược với kỳ vọng “DAGA luôn
   tốt hơn SGA”.
3. **Ablation không chứng minh từng thành phần cần thiết.** Ba thành phần hòa
   baseline tuyệt đối ở 5 vòng; bài dài chỉ có hiệu ứng nhỏ, không Holm-significant.
4. **SC replanning không tạo lợi ích robust.** 48 quyết định nhưng chỉ 7 update;
   đa số no-op, bốn update muộn làm chậm 0,585–0,635 s.
5. **Physics không có universal winner.** DAGA 21 cell, SGA 26 cell, 1 hòa; margin
   nhỏ hơn hoặc tương đương timestep change.
6. **Surrogate lệch hàng trăm giây.** 252–375 s trên 30 vòng; không được gọi là
   optimality gap hay calibration error.
7. **Holdout không xác nhận generalization.** DAGA mean nhỉnh hơn nhưng SGA thắng
   9/32 cặp Spa và 16/32 cặp Suzuka.
8. **Greedy không phải baseline tối ưu.** Nó là medium/hard được repair; đôi khi
   thắng cell Arena Monza nhưng chậm hơn hàng chục giây ở holdout.

## 6. Những điểm bắt buộc sửa trong báo cáo gốc

1. **Italian GP 2023 thực tế 51 vòng**, không phải FastF1 thiếu 2 vòng. Monza 53
   vòng là benchmark legacy/counterfactual.
2. **SC không phải “GA warm-start”.** Code hiện tại là bounded suffix search;
   không tái sử dụng population. Bảng SC phụ thuộc thứ tự stint và RNG.
3. **DP của báo cáo bị giới hạn `K_max=2`**, trong khi campaign cho phép 1–3
   stop. Không viết “hai stop luôn tối ưu” ngoài miền đó.
4. **SGA hiệu dụng**: Pc = 0,80 cố định, Pm = 0,15 cố định, tournament = 3; không
   phải “Pc none / tournament 2”.
5. **Runtime `tab_runtime` không tái lập**; thiếu hardware/protocol/raw repeat.
   Không dùng để xếp hạng tốc độ.
6. **`reproduce/make_tables.py` và `reproduce/data` không tồn tại**. Thay bằng
   verifier/script thực có trong gói.
7. **`data_source: synthetic`** có trong artifact `origin/main`, không có trong
   file cùng tên ở branch hiện hành. Ghi rõ nguồn lịch sử.
8. **48 test trong báo cáo là suite algorithm package**, không phải toàn repo.
   Suite này hiện vẫn có 48 test; root suite hiện tại có 188 test/29 file (và 110
   subtest). Log cuối ở mục 10.
9. **Pit-in/pit-out**: cleaner chỉ loại `PitDuration.notna()`, không chứng minh
   đã loại riêng mọi out-lap.
10. **`tab_gt`**: tổng lap time khớp official classification; ground-truth JSON
    chỉ có stint, race time được ghép từ raw parquet. Ghi rõ nguồn.
11. **Biên tập**: sửa lặp “glossary of racing terms”, “coefficients coefficients”,
    “one-stop baseline”, nhãn DRS/replay lịch sử và citation FIA/FastF1.

Chi tiết từng bảng ở `repository/docs/report_review_claims.md`; không sửa báo cáo gốc.

## 7. Dàn ý khoảng 30 trang

| Phần | Trang mục tiêu | Nội dung/bằng chứng |
|---|---:|---|
| Abstract, introduction, câu hỏi nghiên cứu | 3 | Phạm vi; không hứa chiến thắng thuật toán |
| Related work và bối cảnh | 3 | Simulation/DP/GA; định vị đóng góp có điều kiện |
| Dữ liệu, provenance và cleaning | 3 | Funnel, missing compounds, real vs synthetic |
| Mô hình toán và miền nghiệm | 4 | Objective/rules, thermal, Faulhaber, order invariance |
| Phương pháp và đối chứng công bằng | 4 | DP subset, DAGA/SGA hiệu dụng, repair, replanning |
| Protocol và reproducibility | 3 | Seed units, budgets, holdout, runtime, manifests |
| Kết quả | 6 | DP gaps, budgets, ablation, sensitivity, physics, SC |
| Thảo luận, threats to validity, kết luận | 3 | Hiệu ứng âm tính, timestep, thiếu calibration |
| Tài liệu tham khảo/phụ lục chọn lọc | 1 | Tùy quy định môn; bảng dài sang phụ lục |

Không kéo dài bằng cách chèn toàn bộ CSV hay 32 hình. Nếu 30 trang không tính phụ
lục, phân bổ lại với giảng viên. Chưa có TeX compiler trong môi trường kiểm tra,
nên không khẳng định số trang chính xác từ 615 dòng nguồn.

## 8. Bảng/hình nên chọn

- Một bảng protocol P1/P2/extended/full-distance: mode, rules, seed, budget.
- Một bảng exact-reference gap theo đúng configuration, không gộp DP physics.
- Một bảng budget response: exact hit, mean gap, DAGA/SGA wins/ties.
- Một bảng ablation paired delta, kèm exact hit và cảnh báo bundle.
- Một bảng sensitivity pace/temperature/pit; không pool raw seconds cross-map.
- Một bảng physics cell DAGA/SGA, kèm timestep resolution.
- Một bảng SC/VSC: eligible/decision/update/no-op, predicted vs realized.
- Một bảng Arena finite grid, không p-value.
- Một bảng holdout valid fraction + mean time, failures visible.
- Hình exact gap theo budget (`final_primary_figures/exact_gap_budget_*.png`).
- Hình budget pair outcomes, ablation paired deltas, sensitivity heatmaps.
- Một hình workflow/DAGA cập nhật nhãn; một screenshot viewer đủ minh họa.

Mỗi bảng cuối nên ghi source path, command, input SHA và filtering rule.

## 9. Thiếu hoặc chỉ nên bổ sung nếu đổi mục tiêu

**Bắt buộc trước khi nộp:**

- Sửa các claim ở mục 6 và đồng bộ số liệu với `report_final_results`.
- Ghi rõ 51 vòng thực tế và 53 vòng legacy.
- Ghi rõ DP exact chỉ cho analytical, physics không có exact reference.
- Ghi rõ timestep audit 12 cell, không universal bound.
- Compile/crossref/citation check bằng TeX trên máy có template.
- Giữ nguyên mẫu số 9.148; không bỏ case failed/missing (hiện đều 0).

**Có ích nhưng không bắt buộc:**

- Multi-driver hierarchical fit với train/test split thực.
- Tyre-set inventory, event distribution ước lượng từ dữ liệu độc lập.
- Calibration phanh/aero/tyre/traffic bằng telemetry.
- Kiểm chứng chiều/map/pit thực.
- Chạy thêm seed synthetic **không** thay thế calibration; chỉ làm CI hẹp hơn
  trong cùng mô hình.

## 10. Tái lập và kiểm chứng

Chạy các lệnh dưới trong `repository/` (thư mục snapshot mã nguồn). Tạo môi
trường theo `requirements-lab.lock`; không cần Kaggle/token.

```bash
uv venv .venv --python 3.14
uv pip install --python .venv/bin/python -r requirements-lab.lock
uv pip install --python .venv/bin/python --no-deps -e .
```

Kiểm chứng campaign (không chạy lại solver):

```bash
.venv/bin/python scripts/verify_campaign_evidence.py \
  output/mass_simulation/2026-12-04/campaigns/campaign-3ae9c08dd48a536ffdedf3fb \
  --output output/verification-extended.json

.venv/bin/python scripts/verify_campaign_evidence.py \
  output/mass_simulation/2026-12-04/campaigns/campaign-940778c81bae4f7dc552df0f \
  --output output/verification-full-distance.json
```

Tái tạo CSV/hình/ledger từ hai report terminal:

```bash
.venv/bin/python scripts/finalize_report_analysis.py
```

Hoặc chạy trực tiếp:

```bash
.venv/bin/python scripts/analyze_mass_results.py \
  output/mass_simulation/2026-12-04/extended-result.json \
  output/mass_simulation/2026-12-04/full-distance-result.json \
  --output /tmp/ds106-final-analysis

.venv/bin/python scripts/check_mass_numerics.py \
  output/mass_simulation/2026-12-04/full-distance-result.json \
  --output /tmp/ds106-timestep-audit.json --workers 2
```

Kiểm chứng bảng báo cáo gốc:

```bash
.venv/bin/python scripts/verify_report_evidence.py \
  --assets output/report_review/2026-12-04/historical_assets \
  --report-dir output/report_review/2026-12-04/report_original \
  --official output/report_review/2026-12-04/verification/official_italy_2023.json \
  --output output/verification-report.json
```

Test:

```bash
.venv/bin/python -m pytest -q thanh_vien_1_algorithm_ga/tests
.venv/bin/python -m pytest -q tests
```

Nếu môi trường chưa có pytest, cài từ lock/cache nội bộ; không tải dữ liệu thật.
Log test cuối nằm ở `output/report_review/2026-12-04/tests-root-final.log` và
`tests-algorithm-final.log`.

Đóng gói lại (output phải nằm ngoài repo):

```bash
.venv/bin/python scripts/package_report_evidence.py \
  --root /home/hexx/F1_Optimization- \
  --report '/home/hexx/Bản tải về/DS106_F1.zip' \
  --review-dir output/report_review/2026-12-04 \
  --output /home/hexx/DS106_F1_FINAL_EVIDENCE_2026-12-05.zip \
  --readme docs/README_EVIDENCE_PACKAGE.md
```

## 11. Gói cuối và giới hạn

Gói ZIP cuối nằm ngoài repo tại:

`/home/hexx/DS106_F1_FINAL_EVIDENCE_2026-12-05.zip`

Gói gồm code, docs, tests, configs/maps/models, frontend build, toàn bộ output
thực nghiệm/log/SQLite, báo cáo gốc, bản giải nén/review, analysis CSV, 32 hình,
ledger, timestep audit và Git history bundle. Các thứ bị loại có chủ ý: `.venv`,
`node_modules`, cache/bytecode, credential/private-key files, symlink; danh sách
và lý do nằm trong `PACKAGE_MANIFEST.json`. Không có secret nào bị phát hiện bởi
pattern scan, nhưng pattern scan không chứng minh tuyệt đối không có dữ liệu nhạy
cảm trong ảnh/encryption.

Giới hạn quan trọng:

- Đây là bằng chứng **model-internal**, không phải F1 telemetry hay calibration.
- Physical model dùng hệ số/map ước lượng; residual hàng trăm giây.
- Timestep audit chỉ 12 cell; không phải error bound toàn cục.
- Các CI/p-value chỉ trên seed/design đã khai báo, không phải IID map/circuit.
- Không có universal winner; kết luận phải theo cohort/stage.
- Báo cáo gốc vẫn cần tác giả duyệt sửa trước khi nộp.
