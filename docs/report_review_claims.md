# Rà soát claim của báo cáo gốc — 04/12/2026

## Kết luận cần sửa trước khi đưa vào luận văn

1. **Italian GP 2023 thực tế có 51 vòng.** Không phải FastF1 thiếu hai vòng của một cuộc đua 53 vòng. Cấu hình Monza 53 vòng trong mô hình legacy là benchmark danh nghĩa/counterfactual; không dùng chênh tổng thời gian giữa hai độ dài làm sai số chiến thuật thực tế.
2. **Khuyến nghị SC phụ thuộc thứ tự stint và trạng thái quá khứ.** Hai kế hoạch hòa 4497.997 s trước SC có thể cho `box`/`stay` ngược nhau. Bảng SC chỉ tái lập khi khóa đúng baseline `S14/M20/M19`, RNG và phiên bản helper.
3. **Funnel số lượng đúng nhưng tên bước loại pit-in/pit-out chưa đúng.** Bộ thu thập lịch sử chỉ lưu `PitDuration` trên pit-entry lap; cleaner loại các dòng này, không chứng minh đã loại riêng mọi out-lap. Không gọi các mẫu còn lại là tyre-only ground truth.
4. **Tách lịch sử, code hiện tại và thí nghiệm mới.** Benchmark SGA một stop, GA warm-start, replay Pygame và 48 tests là trạng thái lịch sử. SGA hiện tại có crossover, cùng miền stop; helper SC hiện tại là suffix search chứ không GA tái sử dụng population. Không thay nhãn lịch sử bằng kết quả mass hiện tại.
5. **Các số thời gian máy không phải bảo đảm.** Bảng runtime/SC thiếu raw 7 repeats và hardware manifest đi kèm; không thể xác nhận các min/median/max đó chỉ từ TeX. Các phép đo kiểm tra dưới đây chỉ là sanity check mới trên máy đang chạy nhiều việc.
6. **Không có bộ tái tạo bảng được trích dẫn trong gói báo cáo.** Phần lớn số dữ liệu tái tính được từ asset Git đã phục hồi; cần công bố asset, revision, checksum và script thực sự tồn tại thay vì dẫn đường dẫn `reproduce` không có.

## Phạm vi và dấu vết kiểm tra

Đã đọc trực tiếp toàn bộ [main.tex:1–615](<../output/report_review/2026-12-04/report_original/main.tex#L1-L615>), cả 14 bảng TeX liệt kê bên dưới, toàn bộ [refs.bib:1–141](<../output/report_review/2026-12-04/report_original/refs.bib#L1-L141>). Không dùng bản tóm tắt Opencode, không sửa báo cáo gốc, không sửa numerical sources, không chạy lại GA tối ưu lớn.

- Asset gốc được giữ ở [report_original](<../output/report_review/2026-12-04/report_original/main.tex>).
- Snapshot lịch sử `origin/main` được khóa tại revision `ba203350db41641c67e77842eb46779595ac9bee`; [RECOVERY_MANIFEST.json:1–4](<../output/report_review/2026-12-04/historical_assets/RECOVERY_MANIFEST.json#L1-L4>) ghi nguồn, checksum, ghi chú loại pickle cache. Đây không phải code được merge vào nguồn đang chạy.
- [verified_claims.json](<../output/report_review/2026-12-04/verified_claims.json>) lưu phép kiểm độc lập: 4 DP profile, 6 nhiệt độ, 6 trường hợp baseline/SC, funnel/data/fidelity/refit/GT. Thực thi tuần tự, BLAS một thread; không gọi `optimize()` của GA, không tải FastF1.
- [official_italy_2023.json](<../output/report_review/2026-12-04/verification/official_italy_2023.json>) ghi URL, ngày lấy 04/12/2026, giá trị classification công khai. Nguồn ngoài: [Formula 1 — Italian GP 2023 race result](<https://www.formula1.com/en/results/2023/races/1218/italy/race-result>). Kiểm tra chỉ public HTTPS, không tài khoản/token.

Trạng thái sử dụng: **đã xác minh** = số hoặc logic tái lập trực tiếp; **đúng có điều kiện** = đúng với cấu hình/asset cụ thể; **cần sửa** = phát biểu/nhãn sai; **chưa có bằng chứng tái lập** = thiếu raw/protocol, không đồng nghĩa đã chứng minh sai.

## Đối chiếu 14 bảng

| Bảng gốc | Kết quả kiểm tra | Trạng thái / cách viết đúng |
|---|---|---|
| [tab_data:13–25](<../output/report_review/2026-12-04/report_original/tables/tab_data.tex#L13-L25>) | Monza 957 raw / 878 clean, 19 drivers; Silverstone 971 / 803, 20 drivers. Weather 156 / 151 dòng; mean TrackTemp 42.9282 / 30.9411 °C. Compound clean Monza M404/H474; Silverstone S249/M438/H116. | **Đã xác minh trên asset lịch sử.** Đổi diễn giải 51 vòng: số vòng cuộc đua thực, không data gap. Pit median là pit-lane occupancy, không net pit loss. Không tự chuyển nhãn sang bộ cleaner hiện tại. |
| [tab_funnel:10–15](<../output/report_review/2026-12-04/report_original/tables/tab_funnel.tex#L10-L15>) | Tái tính đúng dãy Monza `957,957,932,913,904,878`; Silverstone `971,846,834,814,813,803`. | **Số đúng; tên bước cần sửa.** `Without pit-in / pit-out` phải là `PitDuration is null`; chưa loại out-lap độc lập. |
| [tab_gt:3–15](<../output/report_review/2026-12-04/report_original/tables/tab_gt.tex#L3-L15>) | VER M20/H31, PER M21/H30, SAI M19/H32; mỗi người 51 lap time không thiếu. Tổng lần lượt 4421.143 / 4427.207 / 4432.336 s, khớp official classification. | **Đã xác minh.** Nếu liệt kê theo thứ hạng phải VER, PER, SAI, không VER, SAI, PER. Không nhầm baseline M26/H27 với Verstappen thật. |
| [tab_circuit:10–14](<../output/report_review/2026-12-04/report_original/tables/tab_circuit.tex#L10-L14>) | Hằng số khớp nominal profile: Monza N53/pit23.2/alpha.058/gamma.022/Tref30; Silverstone N52/21.5/.062/.025/28. | **Đúng với mô hình nominal**, không phải số đo độc lập từ race. N53 Monza không phải độ dài actual 2023. |
| [tab_nominal:12–18](<../output/report_review/2026-12-04/report_original/tables/tab_nominal.tex#L12-L18>) | Các hệ số khớp cấu hình nominal và mã lịch sử. | **Đã xác minh giá trị cấu hình**, không xác minh calibration thật. Ghi rõ tham số giả định/legacy. |
| [tab_recovery:3–20](<../output/report_review/2026-12-04/report_original/tables/tab_recovery.tex#L3-L20>) | Artifact `models` lịch sử có `data_source=synthetic` từng compound; hệ số/R²/RMSE khớp bảng sau làm tròn. | **Đúng với artifact lịch sử đã phục hồi.** File artifact package hiện tại có thể không có cùng cờ; loader hiện tại bảo thủ `legacy_unverified`. Không suy từ R² cao thành real-data fit. |
| [tab_refit:3–18](<../output/report_review/2026-12-04/report_original/tables/tab_refit.tex#L3-L18>) | Dùng `WLSFitter` hiện tại trên clean parquet phục hồi cho đúng hệ số làm tròn và R², kể cả Soft Silverstone R²=-2.22780. | **Đã tái lập phép tính trong-sample**; không phải held-out validation. `non-negativity constraint` nên đổi thành `componentwise clipping of unconstrained IRLS solution`; không phải NNLS tối ưu chính xác. |
| [tab_fidelity:14–19](<../output/report_review/2026-12-04/report_original/tables/tab_fidelity.tex#L14-L19>) | Monza M bias 2.33459 / RMSE 2.53760; H 2.20623 / 2.30097. Silverstone S -.40256/1.99355; M -.31286/1.29132; H .60722/.86571. | **Đã tái lập**, với N53 và nominal coefficients/Tref, tập clean lịch sử. Bias gồm khác biệt driver/fuel/traffic/out-lap/temperature và cấu hình N, không phải pure tyre error. |
| [tab_bench_old:12–18](<../output/report_review/2026-12-04/report_original/tables/tab_bench_old.tex#L12-L18>) | Giá trị DP 4497.997 và các kế hoạch M26/H27, M24/H29 có thể kiểm bằng evaluator. Thiếu bộ raw paired seeds theo protocol P1 trong gói báo cáo. | **Giữ như historical restricted baseline**, không bằng chứng DAGA hơn SGA hiện tại. Chưa xác nhận claim mọi seed/std/p-value từ raw riêng của bảng. Không chạy lại historical GA để tạo chứng cứ thay thế. |
| [tab_bench_new:3–17](<../output/report_review/2026-12-04/report_original/tables/tab_bench_new.tex#L3-L17>) | DP lần lượt 4497.997, 4821.8165, 4497.5479095, 4827.5185775 s. 1381/1345 state được quan sát. | **DP tái lập**; 10-seed hit rate cần raw đúng profile/population/generations/source. Bốn optimum không chứng minh duy nhất thứ tự stint. Lưu ý 4821.8165 được in 4821.816 là quy tắc làm tròn cần khai báo, không sai biệt mô hình. |
| [tab_temp:12–18](<../output/report_review/2026-12-04/report_original/tables/tab_temp.tex#L12-L18>) | Tái DP max_stops2 cho cả 6 nhiệt độ: 4486.4014,4497.997,4510.394444;4809.5234,4821.8165,4832.064393. | **Đúng với nominal analytical subset.** Permutations hòa; không khẳng định undercut/order vật lý. |
| [tab_sc:3–15](<../output/report_review/2026-12-04/report_original/tables/tab_sc.tex#L3-L15>) | Với baseline S14/M20/M19, pit12.5, warm15, seed42: lap18 stay4497.997; lap25 box4493.199; lap32 box4487.597. | **Score/advice tái lập có điều kiện.** Đổi tên method từ GA warm population sang immediate-box suffix search cho code hiện tại; runtime bảng chưa tái lập cùng 7-repeat protocol. |
| [tab_runtime:3–13](<../output/report_review/2026-12-04/report_original/tables/tab_runtime.tex#L3-L13>) | Một DP hiện tại khoảng 40–55 ms trong bounded check; SC medians 3 repeats khoảng 7.45–9.15 ms. Không có raw 7 repeats của bảng để kiểm min/max. | **Chưa có bằng chứng tái lập cho các số máy cụ thể.** Bảng trộn SGA restricted và DAGA protocol cũ; không dùng để xếp hạng runtime code mới. Ghi CPU/OS/Python/deps/thread limits/clock/load/evaluations và raw repeats. |
| [tab_simcfg:11–22](<../output/report_review/2026-12-04/report_original/tables/tab_simcfg.tex#L11-L22>) | Khớp cấu hình replay lịch sử: SC speed .6, pit .46, VSC .8/.68, dirty .35, DRS .5. | **Đúng cho Pygame lịch sử**, không engine full_2d hiện tại. Mô hình gọi lambda Poisson nhưng generator chỉ Bernoulli `1-exp(-lambda)` tối đa một event, không Poisson count tổng quát. |

## 51 vòng actual, ground truth và baseline

[main.tex:158–163](<../output/report_review/2026-12-04/report_original/main.tex#L158-L163>) và [main.tex:557–563](<../output/report_review/2026-12-04/report_original/main.tex#L557-L563>) hiện diễn đạt “FastF1 record has 51 laps while model uses nominal 53” như một data gap. Cần viết rõ:

> Italian GP 2023 thực tế hoàn thành 51 vòng theo official classification. Bộ raw FastF1 đã lưu có đúng 51 lap times của từng top-three driver. Benchmark `legacy_monza` vẫn dùng 53 vòng nhằm giữ cấu hình analytical lịch sử, do đó không phải mô phỏng hồi cứu đúng độ dài sự kiện này.

| Hạng thật | Tay đua | Actual stint từ asset | Tổng 51 lap time (s) | Official |
|---|---|---|---:|---|
| 1 | VER | M20/H31 | 4421.143 | 1:13:41.143 |
| 2 | PER | M21/H30 | 4427.207 | +6.064 s |
| 3 | SAI | M19/H32 | 4432.336 | +11.193 s |

Nguồn stint: [ground_truth_monza.json:7–61](<../output/report_review/2026-12-04/historical_assets/src/data/monza_2023/ground_truth_monza.json#L7-L61>) và compound theo từng raw lap; nguồn official trong [verification JSON:3–16](<../output/report_review/2026-12-04/verification/official_italy_2023.json#L3-L16>). Official page không tự xác minh stint, chỉ classification/time/laps.

Nhãn Verstappen M26/H27 trong [race_configs.py:45–49](<../output/report_review/2026-12-04/historical_assets/data/race_configs.py#L45-L49>) và [replay race.py:195–217](<../output/report_review/2026-12-04/historical_assets/Simulation/race.py#L195-L217>) là **mislabelling lịch sử**. Gọi đây là “one-stop analytical baseline 53 laps”, không chiến thuật actual VER 2023. Không sửa frozen math chỉ để khớp dữ liệu thực.

## SC: score hòa không làm trạng thái tương đương

Tổng analytical trước SC không phụ thuộc hoán vị stint, đúng như [main.tex:414–424](<../output/report_review/2026-12-04/report_original/main.tex#L414-L424>). Nhưng sau một lap nhất định, compound/tyre age/pit history khác nhau nên quyết định không hoán vị tự do.

| Baseline cố định | Lap SC | Khuyến nghị kiểm mới | Objective full-plan (s) |
|---|---:|---|---:|
| S14/M20/M19 | 18 | Stay | 4497.997 |
| S14/M20/M19 | 25 | Box | 4493.199 |
| S14/M20/M19 | 32 | Box | 4487.597 |
| M20/S14/M19 | 18 | Box | 4487.470 |
| M20/S14/M19 | 25 | Stay | 4497.997 |
| M20/S14/M19 | 32 | Box | 4488.184 |

Bằng chứng toàn bộ plans/RNG/timing: [verified_claims.json:427–575](<../output/report_review/2026-12-04/verified_claims.json#L427-L575>). Không chạy GA nền mới; truyền baseline trực tiếp để cô lập order effect. `seed=42`, `warm_generations=15`, `sc_pit_loss=12.5`; 3 repeats đo lại chỉ để kiểm bounded behavior.

[main.tex:279–287](<../output/report_review/2026-12-04/report_original/main.tex#L279-L287>) và [main.tex:520–525](<../output/report_review/2026-12-04/report_original/main.tex#L520-L525>) nói một GA nhỏ/pop40/crossover.85/mutation.20/two elites. Code hiện tại [optimizer.py:171–253](<../thanh_vien_1_algorithm_ga/src/ga_strategy/optimizer.py#L171-L253>) thực hiện một bounded randomized suffix search, giữ prefix, so immediate-box với stay plan; chưa warm-population reuse, không dự báo SC speed/bunching. Report phải chỉ rõ historical implementation hay current implementation. Đừng dùng “replans within milliseconds” như hard real-time guarantee.

Tests [test_ga_baseline.py:99–129](<../thanh_vien_1_algorithm_ga/tests/test_ga_baseline.py#L99-L129>) kiểm số vòng/FIA/penalty/runtime, không assert chính xác `stay` ở18 và `box` ở25,32 cho mọi baseline. Không suy nội dung advice cố định từ tên test.

## Dữ liệu, cleaner và fit: số tái lập được nhưng phạm vi cần thu hẹp

- Collector [collector.py:31–47](<../output/report_review/2026-12-04/historical_assets/src/data/collector.py#L31-L47>) bfill pit-exit rồi gán `PitDuration` lên entry lap, sau đó export chỉ bảy cột; không giữ `PitInTime`/`PitOutTime`. Cleaner [cleaner.py:66–97](<../output/report_review/2026-12-04/historical_assets/src/data/cleaner.py#L66-L97>) chỉ loại `PitDuration.notna()`, lap1, missing time và cutoff median compound. Do đó [main.tex:151–154](<../output/report_review/2026-12-04/report_original/main.tex#L151-L154>) không nên nói chắc đã loại cả in/out hay isolate pure tyre effects.
- `FuelEffectSeconds`/`TrackRubberSeconds` là hiệu chỉnh theo hệ số giả định, không quan sát được fuel mass/track grip; [cleaner.py:99–109](<../output/report_review/2026-12-04/historical_assets/src/data/cleaner.py#L99-L109>). R² từ refit cùng tập chỉ là descriptive fit, không held-out accuracy.
- `PitDuration` đo pit-entry tới next-exit, khác net loss so với no-stop counterfactual. Medians 24.406/28.757 s không trực tiếp chứng minh pit-cost23.2/21.5 tốt hay sai.
- Synthetic flags được xác nhận trong [historical Monza artifact:9–60](<../output/report_review/2026-12-04/historical_assets/models/tyre_params_monza.json#L9-L60>). Giữ cách gọi “historical shipped synthetic artifacts”; current loader vẫn đánh dấu [legacy_unverified khi thiếu provenance:44–50](<../f1lab/config.py#L44-L50>).
- Claim real-data fallback trong [main.tex:161](<../output/report_review/2026-12-04/report_original/main.tex#L161>) đúng với historical training: [origin_main train.py:152–168](<../output/report_review/2026-12-04/origin_main_evidence/tyre/train.py#L152-L168>) dùng real nếu ≥20 mẫu compound. **Không đúng với train.py hiện tại**, vốn ghi rõ fit synthetic, không tự đọc parquet: [train.py:102–110](<../tyre/train.py#L102-L110>). Không nhập nhằng hai pipeline.
- “Non-negativity constraint” ở bảng refit không phải solver NNLS: [fitter.py:58–76](<../tyre/fitter.py#L58-L76>) giải normal equations rồi clip componentwise, cập nhật Huber; zero-clipping có thể làm R² âm. Trình bày đúng ceiling; không đổi estimator trong lúc frozen study.

## DP, feasibility và attribution thuật toán

[main.tex:170–177](<../output/report_review/2026-12-04/report_original/main.tex#L170-L177>) vừa nói không vượt Lmax vừa nói vượt bị phạt. Cần định nghĩa **hard legality** và **soft risk** riêng. Hiện tại [RuleConfig:98–109](<../f1lab/schemas.py#L98-L109>) mặc định max_stops3, same-compound new set allowed, cliff soft; score có thêm cliff/constraint penalties. Công thức objective không phạt và minimum không quá2stop trong văn bản không mô tả đầy đủ bài toán đang so sánh.

Công thức DP lịch sử [main.tex:463–474](<../output/report_review/2026-12-04/report_original/main.tex#L463-L474>) cấm `c'=c`, hard safe limit và max_stops2. Nếu dùng nó làm exact reference cho GA cho phép same-compound/new-set3stops/softcliff thì miền feasible không đồng nhất, dù optimum nominal đang trùng. Cần dùng shared RuleConfig hoặc ghi rõ hai protocol. Current stint-level DP [dp.py:17–66](<../f1lab/strategy/dp.py#L17-L66>) giải cùng rules, `states_evaluated` là số cached Bellman states, **không phải số toàn bộ candidate strategies**. Các số1381/1345 trong report đúng về state count; 75831/28888 không được xác nhận lại bởi solver hiện tại, cần generator bảng/state-definition lịch sử nếu giữ.

SGA hiện tại [run_comparison.py:23–54](<../thanh_vien_1_algorithm_ga/src/benchmark/run_comparison.py#L23-L54>) có Pc=.80/Pm=.15, uniform initialization, crossover/mutation/elitism, 1–3 stops; không phải Pc none/tournament2 ở [main.tex:236](<../output/report_review/2026-12-04/report_original/main.tex#L236>). P2 không chỉ cô lập adaptivity vì initialization vẫn khác, chaos khác; không nói mọi khác biệt còn lại “attributable to adaptive components” [main.tex:322](<../output/report_review/2026-12-04/report_original/main.tex#L322>) nếu chưa ablate từng yếu tố. Các đoạn negative-result rằng restricted SGA không phải chứng minh superiority là đúng và nên giữ.

## Reproducibility, runtime và references

| Claim / vị trí | Kiểm tra | Hành động đề nghị |
|---|---|---|
| [main.tex:572–587](<../output/report_review/2026-12-04/report_original/main.tex#L572-L587>): `reproduce/make_tables.py`, `reproduce/data` | Không có các đường dẫn này trong current checkout/gói report_original và các asset historical đã phục hồi. | Đính kèm script thật và per-table raw JSON/CSV + checksum/revision; không hứa một lệnh chưa tồn tại. Historical raw có thể tái tính nhiều bảng nhưng không tự thay thế 7-repeat/pairedseed benchmark evidence. |
| Branch labels `feature-thanh-vien-1-algorithm-ga`, `feat-hoan-thien-simu` | Git refs đọc tại review là `origin/feature/thanh-vien-1-algorithm-ga`, `feat/hoan-thien-simu`; branch name là moving pointer. | Dùng commit hash đã chạy và manifest; không dựa chỉ tên nhánh. |
| [main.tex:307](<../output/report_review/2026-12-04/report_original/main.tex#L307>): single CPU thread | TeX không kèm hardware/deps/thread manifest cho bảng cũ; current mass campaign dùng nhiều process, BLAS giới hạn mỗi worker là khái niệm khác. | Phân biệt protocol timing cũ / elapsed optimizer runtime / simulation runtime / report-coordinator overhead; không cộng trial elapsed rồi gọi CPU hoặc campaign wall. |
| [main.tex:362–363](<../output/report_review/2026-12-04/report_original/main.tex#L362-L363>): 48 tests ~6s | Là suite algorithm lịch sử, không toàn repo hiện tại; timing hardware-sensitive. | Pin test command+revision+test log. Không đổi 48 thành bằng chứng tests hiện tại đã kiểm đầy đủ physics/data/UI. |
| [refs.bib:128–141](<../output/report_review/2026-12-04/report_original/refs.bib#L128-L141>): FastF1/FIA | Citation FastF1 là URL repo+access month; FIA không có document URL/revision/article. | Thêm FastF1 version/session cache hashes, FIA exact document/version/article; dẫn official race result cho51laps. Citation không chứng minh asset đã calibrate. |
| [refs.bib:1–126](<../output/report_review/2026-12-04/report_original/refs.bib#L1-L126>): related work/books | Đã đọc keys/titles/DOI; chưa tải và xác minh nội dung mọi paper. | Không gắn trạng thái “đã kiểm chứng thư mục toàn bộ”. Kiểm DOI/metadata và bài gốc trước nộp; background citation không thay kiểm định thuật toán này. |

Bảng Wilcoxon cũ có thể minh họa `2^-10` với cùng dấu, nhưng thiếu raw/method/version chính xác không thể suy claim thực nghiệm. Current ties báo `not_tested`, p=null; không diễn đạt “equivalent algorithms” từ lack of significance. Luôn giữ failed/missing denominator, cohort, pairing unit và multiple-test correction của campaign mới.

## Bằng chứng mass mới — giữ riêng báo cáo cũ

Đọc trực tiếp report completed [extended campaign](<../output/mass_simulation/2026-12-04/campaigns/campaign-3ae9c08dd48a536ffdedf3fb/report.json>), ID `campaign-3ae9c08dd48a536ffdedf3fb`, source fingerprint `47fc93604531202d91205d3b723be59078c1399e5e56bed1817cb241fced685d`: **3172/3172 successful; failed/invalid/DNF/missing đều0**. Đây là kết quả actual mới, không raw cho10seed/pop60/gen50 của bảng lịch sử.

| Stage | Yêu cầu / thành công |
|---|---:|
| reference | 4 / 4 |
| tuning | 960 / 960 |
| ablation | 800 / 800 |
| sensitivity | 384 / 384 |
| physical_validation | 120 / 120 |
| arena | 72 / 72 |
| replanning | 256 / 256 |
| holdout | 576 / 576 |

Trong128 trial bật replanning:128 decision,4 strategy_update,12576 suffix evaluations;68 SC start và60 VSC start. Không suy “SC luôn thay chiến thuật” hay “method tốt hơn” chỉ vì decision đã chạy. Phải xem paired objective/race outcome, role và event-realized histories. Trial grid/optimizer/environment lặp không tự thành IID physical samples. Report full-distance5976 còn đang chạy tại lúc tài liệu này chốt; không công bố incomplete survivors thành kết quả cuối.

## Checklist gói bàn giao / README luận văn

- Giữ report gốc nguyên vẹn; tài liệu này là errata/claim map, không rewrite lịch sử.
- Có source code, environment/dependency manifest, immutable model/map hashes, report inputs và per-case outputs. Loại `.git`, `.venv`, credentials, home config, cache pickle không cần thiết khỏi ZIP.
- Chia chương: analytical nominal benchmark; provenance/fidelity descriptive; physical model ước lượng; experiment design; results/ablation; sensitivity/SC; holdout; limitations/numerical convergence. Không dùng nhiều trang bằng cách lặp bảng benchmark giả.
- Bảng GT ghi actual51laps; analytical53laps nhãn rõ counterfactual. Bảng SC luôn có baseline order/RNG/current lap convention; pit loss semantics tách analytical vs physical service/transit.
- Nêu sai số timestep riêng: smoke3lap dưới0.16% không là error bound cho30lap; small physical margins cần hậu kiểm cùng frozen plan tại dt.025, không rerun optimizer rồi gọi convergence.
- Chỉ commit các thay đổi tài liệu/tooling đã kiểm; không đưa nguồn số đang chạy vào diff hoặc sửa artifact cũ để khớp kết quả mong muốn.

**Giới hạn review:** đã xác minh trực tiếp số dữ liệu/bounded numerical checks nêu trên; chưa chứng nhận toàn bộ lịch sử benchmark, tính đúng từng citation, calibration vật lý, chất lượng dữ liệu upstream hay hiệu năng hardware khác. Không có authentication, remote job hay sử dụng Kaggle credentials.
