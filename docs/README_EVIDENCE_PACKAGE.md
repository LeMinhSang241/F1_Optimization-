# Bộ bằng chứng DS106 — đọc trước khi viết tiếp

## 1. Mục đích và tình trạng

Bộ này phục vụ **viết tiếp báo cáo khoảng 30 trang**, không phải bản viết thay
bài báo và không phải lời khẳng định mô hình đã dự đoán chính xác F1 thực tế.
Báo cáo gốc được giữ nguyên; mọi nhận xét/số liệu kiểm tra đặt riêng. Không sửa
bảng gốc để làm cho khớp kết quả hoặc chọn kết quả thuận lợi.

**Đây là README đang được hoàn thiện trong lúc chiến dịch dài còn chạy. Không
được coi bản ZIP là hoàn chỉnh nếu ledger đóng gói còn ghi chiến dịch active.**
Bản cuối phải có bảng trạng thái terminal của từng chiến dịch, audit timestep và
manifest checksum; số case dự kiến không phải số thành công.

Nguồn toán đã khóa khi chạy hai chiến dịch:
`47fc93604531202d91205d3b723be59078c1399e5e56bed1817cb241fced685d`.
Mốc nguồn ban đầu `8825737`; các commit sau chỉ lưu công cụ phân tích/tài liệu,
không đổi nguồn số học của các run. README cần phân biệt revision lúc chạy và
revision lúc đóng gói. Run manifest là bằng chứng gốc, không phải tên commit.

## 2. Có đủ cho báo cáo 30 trang chưa?

**Đủ nền để viết một báo cáo môn học nghiêm túc về xây dựng mô hình, đối chứng
exact và đánh giá heuristic; chưa đủ để tuyên bố một phương pháp mới vượt trội
trong F1 thực tế.** Số trang không được quyết định bằng số lượng case. Nên dùng
câu hỏi nghiên cứu, thiết kế công bằng, bằng chứng âm tính và giới hạn mô hình
làm trục chính. Kết luận cuối về long-race phải chờ kết quả terminal.

Có thể lập luận tốt về:

1. Công thức tổng stint và tính bất biến thứ tự trong mô hình giải tích tĩnh.
2. DP exact trên đúng miền khả thi đã khai báo và gap của GA khi cùng điều kiện.
3. Vì sao baseline bị giới hạn tạo lợi thế giả và vì sao P2 công bằng có thể hòa.
4. Hiệu ứng ngân sách, ablation, nhiều map/pace/nhiệt độ/pit trong mô hình synthetic.
5. Phân biệt surrogate objective với actual full-physics outcome, kiểm tra timestep,
   robustness, held-out map/seed và failure accounting.
6. Replanning có thể không có lợi; báo các lần ra quyết định/thay chiến thuật và
   chi phí suffix search thay vì chỉ chọn vài ví dụ đẹp.

Chưa thể lập luận mạnh về:

- Độ chính xác chiến thuật thi đấu thật, hiệu chuẩn aero/tyre/contact/traffic thực.
- DAGA tốt hơn mọi GA, mọi trường đua hay mọi điều kiện.
- Tác động nhân quả riêng của adaptive schedule khi initialization/repair khác nhau.
- Generalization ngoài phân phối map/seed/model đã thử hoặc sự mới lạ học thuật
  chỉ nhờ nhiều mô phỏng. So sánh literature cần lập luận riêng.

## 3. Cách dùng các lớp bằng chứng

### A. Báo cáo gốc

Giữ `DS106_F1.zip` byte-for-byte, cùng SHA256. Bản giải nén chỉ để tiện đọc.
Hiện bài dùng `cas-dc` hai cột; 30 trang hai cột khác đáng kể 30 trang báo cáo
một cột. Chưa có TeX compiler tại máy kiểm tra ban đầu nên không khẳng định đã
compile hay đo chính xác số trang. Không suy số trang từ số dòng LaTeX.

### B. Snapshot repo hiện hành

Đây là mã chạy analytical/track/full-2D lab. Đọc lockfile, README, test logs,
source fingerprints. Không tự đồng nhất nó với mọi nhánh lịch sử của nhóm.
Các thư mục môi trường dựng lại được (`.venv`, `node_modules`, cache) không phải
bằng chứng khoa học cần nhân bản; mọi loại trừ phải liệt kê trong manifest.
Git bundle/log bảo toàn các checkpoint nếu có trong bộ, thay vì sao chép `.git`.

### C. Tài sản lịch sử phục hồi

`historical_assets/RECOVERY_MANIFEST.json` ghi rõ revision của `origin/main` được
phục hồi và checksum từng file. Các module `Simulation/`, data collector/cleaner,
parquet và model của nhánh đó là **nguồn bổ sung lịch sử**, không được ghi đè vào
checkout hiện hành hay trộn với engine mới rồi gán chung một phiên bản.
Không unpickle cache không tin cậy; pickle cache không cần cho bảng báo cáo và
không nên nằm trong gói phục hồi tối thiểu.

### D. Thực nghiệm

- Extended: 3.172 case, bài 5 vòng; hữu ích về coverage/budget saturation nhưng
  không đủ stress tyre-life. Số lặp greedy không phải n độc lập.
- Full-distance: 5.976 case dự kiến, analytical52/53 vòng và physics30 vòng,
  hard cliff, có late SC/VSC và held-out maps/seeds. Chỉ lấy kết quả cuối đã kiểm
  tra source/plan/case và trạng thái, không lấy checkpoint dở dang làm final.
- Audit timestep: chạy lại **cùng plan**, không tối ưu lại, dt=.05 và .025.
  Đây là kiểm tra độ nhạy số, không thêm optimizer replicate hay calibration.
- Dữ liệu real-lap: mô tả/fidelity/refit riêng; độ khớp thấp hoặc compound không
  có dữ liệu phải báo thiếu, không thay bằng synthetic rồi gọi là real fit.

## 4. Những điểm bắt buộc sửa/kiểm chứng trong bài gốc

Đối chiếu chi tiết ở `docs/report_review_claims.md` và
`docs/report_method_sufficiency.md`; phần dưới là checklist, không thay thế log.

1. **Mô hình tới giới hạn cliff:** câu “feasible không vượt Lmax nhưng vượt thì bị
   phạt” mâu thuẫn. Chọn hard constraint hoặc soft risk objective rõ ràng. Phương
   trình mục tiêu phải nêu mọi penalty khi dùng soft, và DP/GA phải cùng rules.
2. **Miền DP/GA:** mô tả DP tối đa2stop và không pit cùng compound trong khi P2
   cho1–3stop và same-compound new sets không phải cùng miền. Tách P1 lịch sử,
   P2 hiện hành, engine vật lý và campaign mới thành protocol/version riêng.
3. **SC warm-start:** không mô tả random/ bounded suffix search là một short GA
   reuse population nếu code không làm điều đó. Ghi đúng helper giải tích hoặc
   planner từ snapshot; pin đầy đủ thứ tự plan vì các nghiệm hòa tĩnh có phản ứng
   sự kiện khác nhau. Không khái quát lời khuyên lap18/25/32 từ một permutation.
4. **Runtime:** không tái sử dụng số millisecond không có raw log, phần cứng,
   version, config, sample count và cách đo. Mass campaign có contention/JSON/
   persistence overhead; tổng wall không phải optimizer CPU-time. Không đổi
   bảng chỉ vì một fresh run nhanh/chậm hơn.
5. **Synthetic provenance:** metadata thiếu không chứng minh artifact real.
   Gắn nguồn theo manifest/training pipeline; snapshot origin/main có thể khác
   file cùng tên ở branch hiện hành. Không âm thầm thêm cờ vào artifact lịch sử.
6. **Reproduce:** xác minh thực sự có `reproduce/make_tables.py`, input data và
   đường dẫn được cite. Nếu thiếu, ghi thiếu và cung cấp verifier riêng có test;
   không nói mọi bảng đã sinh tự động khi chưa có script tương ứng.
7. **Dữ liệu cuộc đua:** sum per-lap durations, elapsed race duration và official
   finish time là ba đại lượng khác nhau. Bảng F1 chính thức xác nhận Italy2023
   thực sự **51 vòng**, VER1:13:41.143, PER+6.064, SAI+11.193; không phải FastF1
   thiếu2vòng so với cuộc đua53vòng. Tổng lap parquet khớp các elapsed time này.
   Mô hình53vòng là legacy/counterfactual, không so trực tiếp với race thực51vòng.
   Nguồn: https://www.formula1.com/en/results/2023/races/1218/italy/race-result .
8. **SGA hiệu dụng:** P1 restricted(no crossover/one-stop) không phải P2 fixed
   Pc=.8/Pm=.15, shared repair/operators. Request metadata có flag bị bỏ qua
   không được dùng để mô tả behavior thực tế.
9. **Test count:**48tests của algorithm package không phải toàn bộ repo. Nêu
   suite, command, revision, Python và log tại thời điểm kiểm tra; đếm lại sau
   khi thêm test phân tích/đóng gói. Timing test không là cam kết real-time.
10. **UI/physics:** mô tả Pygame lịch sử có DRS không đồng nghĩa engine web hiện
    hành có DRS. Bộ mới có reduced-order Ghost/Arena; ghi rõ cái nào cung cấp
    số liệu, cái nào chỉ trình diễn. Hình workflow/DAGA cũ cũng cần cập nhật nhãn.
11. **Biên tập/citation:** sửa lặp glossary, one-stop baseline, coefficients;
    kiểm tra claim mạnh “no car can finish on one set” và bối cảnh luật dry race;
    cập nhật chính xác branch/revision, tài liệu FIA phiên bản và ngày truy cập.

## 5. Dàn ý khoảng 30 trang (gợi ý, không viết thay)

| Phần | Trang mục tiêu | Nội dung/bằng chứng |
|---|---:|---|
| Abstract, introduction, câu hỏi nghiên cứu |3| Phạm vi rõ; không hứa chiến thắng thuật toán |
| Related work và bối cảnh |3| So simulation/DP/GA, định vị đóng góp có điều kiện |
| Dữ liệu, provenance và cleaning |3| Funnel, missing compounds, real vs synthetic, version |
| Mô hình toán và miền nghiệm |4| Objective/rules, thermal, Faulhaber, order invariance |
| Phương pháp và đối chứng công bằng |4| DP subset, DAGA/SGA hiệu dụng, repair, replanning |
| Protocol thực nghiệm và reproducibility |3| Seed units, budgets, holdout, runtime, manifests |
| Kết quả |6| DP gaps, budgets, ablation, sensitivity, physics residual/SC |
| Thảo luận, threats to validity, kết luận |3| Hiệu ứng âm tính, độ nhạy số, thiếu calibration |
| Tài liệu tham khảo/phụ lục chọn lọc |1| Tùy quy định môn, chuyển bảng dài sang phụ lục |

Không kéo dài bằng cách chèn toàn bộ CSV hay hàng trăm plot. Nếu30trang không
bao gồm phụ lục, phân bổ lại cùng giảng viên. Không thể xác nhận độ dài đầu ra
cho đến khi compile đúng template.

## 6. Các kết quả stage đã hoàn thành — chưa phải kết luận toàn campaign dài

Nguồn stage terminal được trích riêng để kiểm tra, không gán nhãn entire campaign
đã hoàn tất. Bốn stage đầu long-distance có4656/4656case hợp lệ:reference36,
budget2160,ablation300,track2160; source giữ nguyên.18configuration analytical
có DP tham chiếu chính xác, join đúng toàn bộ2160GA và300ablation, không unmatched
hay signed-negative reference violation trong kiểm tra độc lập.

| Ngân sách evaluations | Exact hit DAGA /360 | Exact hit SGA /360 | SGA thắng/tie/DAGA thắng (360 cặp) |
|---|---:|---:|---|
|100|69|87|225 /57 /78|
|400|204|243|108 /198 /54|
|1200|280|276|43 /273 /44|

Đây là các tần suất mô tả trên tập18scenario ×20seed đã khai báo, không phải một
p-value pooled cho mọi circuit/temperature/pit. SGA tốt hơn ở nhiều cặp ngân sách
thấp; ngân sách cao hai bên sát nhau. Không khẳng định280vs276hit tự chứng minh
DAGA vượt trội. Per-cohort CI/effect/Holm và exact gap nằm trong CSV thẩm định.

**Budget của DAGA không là trajectory lồng nhau:** đổi generations làm đổi toàn
bộ cooling schedule và RNG path, nên một seed ở400eval không phải prefix giữ
nguyên của1200eval. Best-so-far trong mỗi run vẫn không tăng, nhưng kết quả cuối
của hai run với ngân sách khác có thể xấu đi. Phải giải thích điều này khi vẽ
budget response, không gọi là bug monotonic incumbent hay giấu các cặp xấu hơn.

Kết quả5vòng budget200→600saturation là thật với domain nhỏ; nó **không** suy ra
budget100→400→1200ở52/53vòng vô ích. Đây là đóng góp phân tích relevance nên giữ
trong bài báo cáo, thay vì cố duy trì kết luận thuận lợi cho một solver.

## 7. Bộ bảng/hình nên chọn

- Một bảng protocol P1/P2/extended/full-distance, rõ mode/rules/seed/budget.
- Một bảng exact-reference gap theo đúng configuration, không gộpDPphysics.
- Convergence theo evaluations, kèm first-final-best và saturation200→600.
- Paired delta DAGA–SGA theo map/budget, CI và Holm family rõ.
- Long-race ablation baseline vs từng thành phần; phân biệt neutral initialization
  đi kèm neutral repair nên không gọi đó là hiệu ứng riêng một dòng code.
- Sensitivity heatmap pit/temperature/pace; không so raw seconds cross-map.
- Surrogate residual scatter và cùng-plan timestep diagnostic.
- SC/VSC policy pairs với số eligible/decision/update/no-op, extra evaluations.
- Arena ba grid positions mô tả finite design, không tạo IID p-value từ rotations.
- Holdout valid fraction + conditional time, failures visible, no universal winner.
- Một screenshot viewer đủ minh họa, không để UI chiếm phần kết quả toán.

Các bảng lớn/row-level CSV, every-run history, artifact metadata nên ở ZIP/phụ lục.
Mỗi bảng cuối nên có source path, script command, input SHA và filtering rule.

## 8. Thứ còn thiếu hoặc chỉ nên bổ sung nếu đổi mục tiêu

**Bắt buộc trước khi chốt bản nộp:** terminal full-distance evidence; raw-data
claim reconciliation; timestep audit long/hot cases; raw timing provenance;
regenerate/verify các bảng quan trọng; compile/crossref/citation check; sửa mô tả
thuật toán và rules cho đúng implementation. Nếu còn thất bại/thiếu run, giữ nguyên
mẫu số và giải thích thay vì bỏ hàng.

**Có ích nhưng không phải điều kiện để đủ30trang:** multi-driver hierarchical
real fit với train/test split thực, tyre-set inventory, event distribution được
ước lượng từ dữ liệu độc lập, kiểm chứng chiều/map/pit thực và traffic calibration.
Đây là nghiên cứu mới, không được bù bằng việc tăng số seed synthetic. Chỉ làm
khi bài muốn claim predictive race strategy hay novelty đủ mạnh hơn môn học.

## 9. Kiểm tra timestep đã thực hiện

Audit lưu trong `output/report_review/2026-12-04/timestep-audit.json`:12case cùng
plan DAGA đã hoàn thành,30vòng,3map Monza/Bahrain/Silverstone ×balanced/push
×30/50°C, service2.5s, không event. Rerun dt=.025 so với run gốc dt=.05, không
optimize lại. Cả12đều finish, giữ nguyên plan, không có tick excursion. Max
absolute time delta **4.374266s** (Bahrain balanced30°C); dấu chênh có thể dương
hoặc âm, nên không extrapolate tuyến tính để “sửa” bảng. Đây là quan sát ở12cell,
không là upper bound toàn bộ controller/Arena/SC hay calibrated error thật.

Với hai contender cùng điều kiện, lợi thế có độ lớn tương đương hai lần observed
error tương ứng nên ghi **numerically unresolved**, hoặc refine cả hai plan cùng
dt=.025 trước khi kết luận. Không dùng4.37s như một universal cutoff cho mọi map.
Các run audit không được cộng vào9148optimizer trials như sample độc lập.

## 10. Cách tái kiểm tra

Đọc README repo và lockfile trước. Commands final phải ghi log trong gói:

```bash
OPENBLAS_NUM_THREADS=1 .venv/bin/python -m unittest discover -s tests -t . -v
OPENBLAS_NUM_THREADS=1 .venv/bin/python -m unittest discover -s thanh_vien_1_algorithm_ga/tests -v
.venv/bin/python scripts/check_mass_progress.py
.venv/bin/python scripts/analyze_mass_results.py EXTENDED.json FULL_DISTANCE.json --output ANALYSIS_DIR
.venv/bin/python scripts/check_mass_numerics.py FULL_DISTANCE.json --output TIMESTEP.json --workers 2
```

Không resume vào nguồn khác; đừng gọi clean subset là toàn bộ race. Không sửa
báo cáo gốc trong gói này. Git checkpoint log và manifest giữ nguồn để quay lại.
