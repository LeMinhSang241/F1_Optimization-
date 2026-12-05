# Kết quả thực nghiệm cuối — 2026-12-05

Tài liệu này chốt số liệu từ hai campaign đã terminal, để dùng khi viết báo cáo
khoảng 30 trang. Đây là **mô tả kết quả trong mô hình**, không phải calibration
với F1 thực tế. Báo cáo gốc `DS106_F1.zip` vẫn được giữ nguyên; các nhận xét và
số liệu dưới đây là lớp bằng chứng bổ sung, không sửa bảng gốc.

## 1. Trạng thái campaign

| Campaign | Vai trò | Yêu cầu | Thành công | Failed | Invalid | DNF | Missing | Trạng thái |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `campaign-3ae9c08dd48a536ffdedf3fb` | Extended 5 vòng, breadth/robustness | 3.172 | 3.172 | 0 | 0 | 0 | 0 | completed |
| `campaign-940778c81bae4f7dc552df0f` | Full-distance 52/53 vòng và physics 30 vòng | 5.976 | 5.976 | 0 | 0 | 0 | 0 | completed |
| **Tổng** | | **9.148** | **9.148** | **0** | **0** | **0** | **0** | |

- Tổng số case thành công bằng đúng mẫu số khai báo; không có case nào bị bỏ khỏi
  mẫu số, không có survivor mean.
- Source fingerprint của cả hai campaign:
  `47fc93604531202d91205d3b723be59078c1399e5e56bed1817cb241fced685d`.
- Numerical implementation fingerprint trong mọi stage:
  `a48604d57fc02cc42d5af5e186588599a030d4162528553087a94e9aa50018d8`.
- Full-distance có nhiều code revision được ghi trong manifest vì các lần resume
  sau khi máy bị ngắt; đây là thay đổi tài liệu/tooling, không đổi numerical
  fingerprint. Mọi run vẫn qua kiểm tra source/config trước và sau.
- Active wall time: extended 1.994 giây (≈33 phút); full-distance 14.133 giây
  (≈3 giờ 56 phút). Full-distance mất khoảng 22,3 giờ theo lịch vì có các lần
  dừng/resume; SQLite đã giữ các case hoàn thành và campaign resume từ đúng phần
  còn lại.
- Kết quả JSON:
  - `full-distance-result.json`: 554.610.169 byte, SHA256
    `beafd322f9670a2c01a36a529179881cc8c0ee89e3f4799c940be76828f09bbf`.
  - `extended-result.json`: SHA256
    `702b1f47aa65ee7acce98b4217e820aef75fbee17adebd478d496aeca31a7c2c`.
  - Report nội bộ của full campaign: SHA256
    `5cc83b229597154316b0804431b4b77cb306910071456fa5bde03e93b4f962b3`.
  - Report nội bộ của extended: SHA256
    `32d0fe10b25933651fcd72975dd7ee24f544432ae0251651c93ad12138fb6679`.
  - Ledger cuối: `output/report_review/2026-12-04/FINAL_EVIDENCE_LEDGER.json`,
    SHA256 `c23586f153c1bef8c80cfd328cb255978d66ba24501c5fb1b112fa5daad05035`.
- Báo cáo gốc: SHA256
  `87015a69242cc5154ebe95a6701872cbb81d55e244d99e9c4bafecfedbaeaad7`.

## 2. Stage của full-distance

| Stage | Vai trò | Yêu cầu / thành công | Nội dung |
|---|---|---:|---|
| `distance_exact_reference` | reference | 36 / 36 | 18 cấu hình analytical × DP + greedy |
| `distance_budget_response` | tuning | 2.160 / 2.160 | 18 cấu hình × 20 seed × DAGA/SGA × budget 100/400/1200 |
| `distance_component_ablation` | ablation | 300 / 300 | 2 profile × 5 biến thể × 30 seed |
| `long_track_pace_sensitivity` | sensitivity | 2.160 / 2.160 | 4 map × 3 nhiệt độ × 2 pit × 3 pace × 3 solver × 10 seed |
| `long_physics_validation` | validation | 864 / 864 | 4 map × 2 nhiệt độ × 2 service × 3 pace × 3 solver × 6 seed |
| `long_observed_sc_policy` | replanning | 32 / 32 | 16 cặp on/off, SC sớm/giữa |
| `late_sc_vsc_stress` | replanning | 64 / 64 | 32 cặp on/off, SC/VSC muộn |
| `long_fixed_field_arena` | arena | 72 / 72 | 2 map × 3 solver × 4 seed × 3 grid |
| `long_unseen_map_holdout` | holdout | 288 / 288 | 3 map mới × 3 solver × 4 seed × 8 event seed |

Không có route-invalid, DNF, nonfinite hay penalty khác 0 trong các stage
full-distance đã chốt.

## 3. Exact DP và budget response

### 3.1. Miền exact

18 cấu hình analytical gồm Monza 53 vòng và Silverstone 52 vòng, nhiệt độ
24/42/55 °C, pit loss 12/23/35 s, hard cliff, tối đa 3 stop. DP cho phân bố
stop tối ưu:

- 1 stop: 3/18 cấu hình
- 2 stop: 9/18 cấu hình
- 3 stop: 6/18 cấu hình

Vì vậy câu “hai stop luôn thắng” chỉ đúng trong miền bị giới hạn `K_max=2` của
báo cáo cũ, không đúng cho miền 1–3 stop.

Greedy (baseline medium/hard được repair) cách DP:

- nhỏ nhất: 0,4336 s
- trung vị: 17,3743 s
- lớn nhất: 47,5476 s

Join exact dùng toàn bộ effective evaluator configuration hash: 2.160/2.160
budget rows và 300/300 ablation rows khớp; 0 unmatched, 0 negative-reference
violation.

### 3.2. Exact hit và gap theo budget

Mỗi ô là 360 cặp cấu hình × seed. Exact hit dùng tolerance 1e-8 s.

| Solver | Budget | Exact hit /360 | Mean gap (s) | Median gap (s) | Max gap (s) |
|---|---:|---:|---:|---:|---:|
| DAGA | 100 | 69 | 3,1212 | 1,1387 | 23,1396 |
| DAGA | 400 | 204 | 0,6249 | 0 | 12,1524 |
| DAGA | 1200 | 280 | 0,1772 | 0 | 4,9553 |
| SGA | 100 | 87 | 1,0308 | 0,3470 | 12,1524 |
| SGA | 400 | 243 | 0,3676 | 0 | 11,8373 |
| SGA | 1200 | 276 | 0,2303 | 0 | 5,5482 |

Đây là mô tả trên 18 điều kiện khác nhau, không phải pooled IID. 280 so với 276
exact hit không chứng minh DAGA vượt SGA.

### 3.3. DAGA so với SGA theo budget

Delta dương nghĩa DAGA có objective lớn hơn (chậm hơn) SGA.

| Budget | DAGA nhanh hơn | Hòa | SGA nhanh hơn | Mean DAGA−SGA (s) |
|---:|---:|---:|---:|---:|
| 100 | 78 | 57 | 225 | +2,0904 |
| 400 | 54 | 198 | 108 | +0,2573 |
| 1200 | 44 | 273 | 43 | −0,0531 |

Ở budget thấp SGA thường tốt hơn; ở budget cao hai bên gần như hòa. Không có
“người thắng chung”.

### 3.4. Tăng budget có ích trên bài dài

| Solver | Chuyển | Tốt hơn | Hòa | Xấu hơn | Mean delta (s) |
|---|---|---:|---:|---:|---:|
| DAGA | 100→400 | 249 | 107 | 4 | −2,4963 |
| DAGA | 400→1200 | 97 | 253 | 10 | −0,4477 |
| DAGA | 100→1200 | 256 | 104 | 0 | −2,9440 |
| SGA | 100→400 | 233 | 127 | 0 | −0,6632 |
| SGA | 400→1200 | 42 | 318 | 0 | −0,1373 |
| SGA | 100→1200 | 239 | 121 | 0 | −0,8005 |

DAGA không phải trajectory lồng nhau: đổi tổng số generation làm đổi cooling
schedule và RNG path. Vì vậy 4 và 10 cặp “xấu hơn” không phải bug best-so-far;
đó là run khác. SGA fixed-rate có trajectory prefix-compatible trong thiết kế này.

Holm trong family phân tích cuối chỉ đánh dấu 12 dòng thuộc 6 so sánh budget cục
bộ; không có tuyên bố DAGA thắng toàn cục. Các stage physics/ablation/sensitivity/
holdout có 0 Holm-significant trong family tương ứng.

## 4. Ablation thành phần (analytical, 42 °C, pit 23 s, budget 400)

300 row = 2 profile × 5 treatment × 30 seed. Mỗi biến thể có 60 cặp so với
baseline.

| Biến thể | Tốt hơn | Hòa | Xấu hơn | Mean delta (s) | Max loss (s) | Exact hit /60 |
|---|---:|---:|---:|---:|---:|---:|
| baseline | — | — | — | — | — | 40 |
| `neutral_repair` (physics repair off) | 15 | 37 | 8 | +0,0829 | 3,8361 | 49 |
| `no_adaptive` | 8 | 44 | 8 | +0,0100 | 1,5937 | 41 |
| `no_chaos` | 4 | 47 | 9 | +0,0532 | 2,0309 | 36 |
| `no_split_merge` | 7 | 44 | 9 | +0,1541 | 6,1720 | 38 |

Không có Holm-significant trong 20 within-cohort ablation contrasts. Việc bỏ một
thành phần đôi khi cũng tốt hơn; không được viết “mọi thành phần đều cần thiết”.
`neutral_repair` còn tắt guided initialization/inner repair, nên là một bundle
chứ không phải một dòng code.

## 5. Sensitivity 30 vòng trên track surrogate

2.160 row = 4 map × 3 nhiệt độ × 2 pit × 3 pace × 3 solver × 10 seed. So sánh
DAGA–SGA trong cùng cell:

| Pace | DAGA nhanh hơn | Hòa | SGA nhanh hơn | Mean DAGA−SGA (s) |
|---|---:|---:|---:|---:|
| balanced | 100 | 38 | 102 | +0,278 |
| push | 96 | 23 | 121 | +0,469 |
| save | 121 | 28 | 91 | +0,527 |

Mean dương nhưng DAGA thắng nhiều cặp hơn ở `save`: outlier và condition effect
lớn. Không có Holm-significant same-pace contrast. Không dùng bảng này để nói
DAGA thắng `save` toàn cục.

Stop count cho thấy bài 30 vòng thực sự kích hoạt phân bổ stint:

| Pace / solver | 1 stop | 2 stop | 3 stop |
|---|---:|---:|---:|
| balanced DAGA | 11 | 72 | 157 |
| balanced SGA | 12 | 46 | 182 |
| push DAGA | 0 | 32 | 208 |
| push SGA | 0 | 21 | 219 |
| save DAGA | 25 | 121 | 94 |
| save SGA | 17 | 96 | 127 |

Fixed baseline là 1 stop trong toàn bộ 720 row. Đây là phản ứng của mô hình
synthetic, không phải khuyến nghị chiến thuật F1 thật.

## 6. Full physics 30 vòng

864 row = 4 map × 2 nhiệt độ × 2 service hold × 3 pace × 3 solver × 6 seed.
Mỗi map có 12 cell same-pace; tổng 48 cell.

### 6.1. DAGA so với SGA

| Map | DAGA nhanh hơn | Hòa | SGA nhanh hơn |
|---|---:|---:|---:|
| Monza | 5 | 1 | 6 |
| Silverstone | 7 | 0 | 5 |
| Bahrain | 4 | 0 | 8 |
| Barcelona | 5 | 0 | 7 |
| **Tổng** | **21** | **1** | **26** |

- Mean DAGA−SGA: +0,399 s; median +0,0452 s.
- Range: −1,6774 đến +3,3814 s.
- 13/48 cell có |delta| < 0,1 s; 32/48 có |delta| < 1 s.
- Không có universal winner; chênh lệch nhỏ so với timestep audit.

### 6.2. Hiệu ứng factor (paired, DAGA+SGA)

| So sánh | Cặp | Thay đổi thời gian | Stop count thay đổi |
|---|---:|---|---|
| 30→50 °C | 288 | tất cả chậm hơn, +122,59…+261,36 s, mean +194,91 | 120 thêm 1 stop, 6 thêm 2, 1 giảm 1, 161 giữ nguyên |
| service 2,5→12 s | 288 | tất cả chậm hơn, +9,25…+39,95 s, mean +23,43 | 115 giảm 1, 3 giảm 2, 170 giữ nguyên |
| balanced→push | 192 | tất cả nhanh hơn, −50,24…−115,05 s, mean −77,33 | 56 thêm stop, 136 giữ nguyên |
| balanced→save | 192 | tất cả chậm hơn, +208,84…+356,39 s, mean +273,91 | 57 giảm 1, 2 thêm 1, 133 giữ nguyên |

Nếu tính cả greedy, số cặp là 432 cho temperature/service và 288 cho pace. Bảng
trên chỉ dùng DAGA/SGA để giữ so sánh thuật toán.

Stop count toàn stage: DAGA 32/138/118 (1/2/3 stop), SGA 20/129/139. Baseline cố
định 1 stop.

### 6.3. Surrogate residual

Engine trừ surrogate:

- Toàn bộ: 252,27–374,63 s, mean 312,82 s.
- Monza: 288,08–317,57 s.
- Silverstone: 308,06–330,63 s.
- Bahrain: 337,87–374,63 s.
- Barcelona: 252,27–276,03 s.

Đây là **model discrepancy**, không phải optimality gap và không phải sai số so
với telemetry thật. Không dùng residual để “sửa” thời gian race.

## 7. SC/VSC replanning

96 row, 48 cặp on/off; 48 quyết định, 7 cập nhật chiến thuật, 4.037 suffix
evaluation ghi trong event.

| Stage | Cặp | Nhanh hơn | Hòa | Chậm hơn | Mean delta (s) |
|---|---:|---:|---:|---:|---:|
| SC sớm/giữa | 16 | 2 | 13 | 1 | −0,00719 |
| SC/VSC muộn | 32 | 0 | 28 | 4 | +0,07468 |

- Delta = replan minus committed; âm là nhanh hơn.
- Không có `discounted_pit_boundary` nào được tìm thấy; các update là điều chỉnh
  nhỏ độ dài stint, không phải khai thác pit discount.
- Bốn update muộn là cùng một seed/initial plan trên Silverstone lặp qua bốn
  điều kiện flag, không phải bốn khám phá độc lập.
- Không có lợi ích race-time robust. Không kết luận policy vô dụng ngoài các
  cửa sổ event/initial plan đã thử.

## 8. Arena

72 row = 2 map × 3 solver × 4 optimizer seed × 3 grid position.

- Monza: DAGA thắng 8/12 cell, greedy 4/12, SGA 0/12. Mean DAGA−SGA −0,1449 s.
- Bahrain: DAGA thắng 9/12, SGA 3/12. Mean DAGA−SGA +0,0482 s; range rất rộng
  (−46,19…+46,32 s) do strategy khác nhau.
- Đây là finite grid design, không phải IID environment; không tính p-value.

## 9. Holdout map mới

288 row = 3 map × 3 solver × 4 optimizer seed × 8 environment seed.

| Map | DAGA mean (s) | SGA mean (s) | Greedy mean (s) | DAGA/SGA/Tie | Mean DAGA−SGA (s) |
|---|---:|---:|---:|---:|---:|
| Spa | 4262,314 | 4263,238 | 4383,827 | 7/9/16 | −0,9237 |
| Suzuka | 3830,753 | 3833,438 | 3929,494 | 8/16/8 | −2,6847 |
| Red Bull Ring | 2715,220 | 2716,853 | 2768,295 | 24/8/0 | −1,6330 |

- “DAGA/SGA/Tie” là số cell DAGA nhanh hơn / SGA nhanh hơn / hòa; cột mean lấy
  trên 32 row mỗi solver/map.
- DAGA mean nhỉnh hơn nhưng SGA thắng 9/32 cặp Spa và 16/32 cặp Suzuka.
- Greedy chậm hơn rõ rệt ở cả ba map nhưng không phải baseline tối ưu.
- Không có Holm-significant holdout contrast; không tuyên bố generalization.

## 10. Extended 5 vòng — chỉ là bằng chứng breadth

- 3.172/3.172 thành công.
- Budget 200→600: 160/160 cặp mỗi solver có cùng strategy và objective; bài
  5 vòng bão hòa, không suy ra budget vô ích cho bài dài.
- DAGA vs SGA tại 200 (và 600, vì saturation): 100 DAGA nhanh / 44 hòa / 16 SGA
  nhanh; mean −0,7943 s. Đây là 5 vòng, không phải kết luận cho 52/53 vòng.
- Ablation: `no_adaptive`, `no_chaos`, `no_split_merge` hòa baseline 160/160;
  `no_physics_repair` mean +0,6333 s (16 tốt hơn / 64 hòa / 80 xấu hơn).
- Replanning: 128 quyết định, 4 update, 12.576 suffix evaluation.
- Holdout 5 vòng: DAGA nhỉnh hơn SGA trên spa/suzuka/red_bull_ring; greedy chậm
  hơn; không có universal winner.

## 11. Timestep audit

12 case cùng plan, dt .05 so với .025, không tối ưu lại:

- 12/12 finish, giữ nguyên plan, không route excursion.
- Max |delta| = 4,374266 s (Bahrain balanced 30 °C).
- 11/12 same-condition DAGA−SGA gap ≤ 2× timestep change của cell tương ứng.
- Đây là diagnostic 12 cell, không phải universal error bound. Các margin vật lý
  dưới vài giây phải ghi “numerically unresolved” hoặc refine cả hai plan.

## 12. Cách viết trong báo cáo 30 trang

Nên dùng các tuyên bố có điều kiện sau:

1. “Trong mô hình analytical 52/53 vòng, DP là exact reference; GA với budget
   thấp còn gap, budget cao tiến gần DP.”
2. “Trên 18 điều kiện, SGA thường tốt hơn DAGA ở budget 100; ở budget 1200 hai
   bên gần như hòa. Không có bằng chứng DAGA vượt trội toàn cục.”
3. “Bài 5 vòng bão hòa và không dự đoán được budget response của bài dài.”
4. “Ablation cho thấy các thành phần có hiệu ứng nhỏ, phụ thuộc điều kiện; không
   có bằng chứng từng thành phần là cần thiết tuyệt đối.”
5. “SC/VSC replanning trong thiết kế này không tạo lợi ích robust; đa số là no-op
   hoặc thay đổi nhỏ dưới độ phân giải timestep.”
6. “Physics 30 vòng cho thấy trade-off tyre/pace/stop rõ hơn 5 vòng, nhưng
   surrogate lệch hàng trăm giây và ranking DAGA/SGA không ổn định.”
7. “Holdout cho thấy DAGA mean nhỉnh hơn ở ba map mới, nhưng SGA vẫn thắng nhiều
   cell; không có universal winner.”

Không nên viết:

- “DAGA là thuật toán tốt nhất” hoặc “DAGA vượt SGA một cách công bằng”.
- “Mô hình dự đoán chiến thuật F1 thật” hoặc “calibrated với telemetry”.
- “SC luôn có lợi/không bao giờ có lợi”.
- “Hai stop luôn tối ưu” ngoài miền `K_max=2`.
- “Residual surrogate là optimality gap”.
- “Timestep 4,37 s là error bound toàn cục”.
- “5 vòng đại diện cho 52/53 vòng”.
