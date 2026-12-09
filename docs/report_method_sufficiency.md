# Thẩm định độc lập phương pháp: mức đủ cho báo cáo học phần khoảng 30 trang

**Ngày:** 2026-12-04. **Phạm vi:** đọc báo cáo gốc, đối chiếu mã hiện tại; không sửa mã số, không khởi chạy thí nghiệm. Đây là đánh giá tính nhất quán và mức độ chứng cứ, không phải phản biện xác nhận mọi kết quả thực nghiệm. Các lượt đang chạy không được coi là đã hoàn tất.

## 1. Kết luận ngắn

**Đủ chất liệu cho một báo cáo học phần tốt khoảng 30 trang**, nếu định vị là: xây dựng một mô hình minh bạch, triển khai DP tham chiếu đúng miền khả thi, so sánh GA công bằng, kiểm chứng số học và công bố trung thực các kết quả âm/tính giới hạn của mô hình. Phần phòng thí nghiệm vật lý và quản lý thí nghiệm là đóng góp kỹ thuật đáng kể, nhưng phải tách khỏi mô hình giải tích.

**Chưa đủ cơ sở để tuyên bố tính mới hoặc ưu thế thuật toán ở mức bài báo nghiên cứu**, chỉ từ việc ghép GA thích nghi, repair, DP, giao diện và nhiều lượt chạy. DP đã tìm được nghiệm chính xác cho bài toán nhỏ; hai GA có thể hòa nhau. Đây là kết quả hợp lệ, không phải điều cần che giấu. Không có ngưỡng số seed, số trang hoặc số mô phỏng nào tự động biến một đồ án thành đóng góp khoa học mới.

**Cần sửa các tuyên bố phương pháp trước khi nộp**, ưu tiên hơn chạy thêm hàng nghìn lượt. Những sửa đổi dưới đây là sửa báo cáo/chú thích/phạm vi khẳng định; không yêu cầu thay mã số đang đóng băng.

## 2. Tài liệu đã đối chiếu

- Báo cáo gốc [main.tex](../output/report_review/2026-12-04/report_original/main.tex): đã đọc toàn bộ 615 dòng, gồm công thức, DP, GA, SC và các phụ lục. Báo cáo này phản ánh nhiều giai đoạn lịch sử, không mô tả hoàn toàn chương trình hiện tại.
- Bảng [benchmark sửa đổi](../output/report_review/2026-12-04/report_original/tables/tab_bench_new.tex) và [SC](../output/report_review/2026-12-04/report_original/tables/tab_sc.tex).
- Bộ [đánh giá giải tích](../f1lab/strategy/evaluators.py), [DP hiện tại](../f1lab/strategy/dp.py), [quy tắc](../f1lab/schemas.py), [mô hình lốp](../f1lab/models/tyre.py) và [hiệu chỉnh nhiệt](../tyre/thermal.py).
- [GA và helper SC](../thanh_vien_1_algorithm_ga/src/ga_strategy/optimizer.py), [repair theo quy tắc](../thanh_vien_1_algorithm_ga/src/ga_strategy/operators.py), [SGA và benchmark hiện tại](../thanh_vien_1_algorithm_ga/src/benchmark/run_comparison.py).
- [Bộ lập kế hoạch hậu tố từ snapshot](../f1lab/simulation/replanning.py), [engine vật lý](../f1lab/simulation/engine.py), [tương tác Arena](../f1lab/simulation/interactions.py), [ánh xạ vật lý](../f1lab/physics/vehicle.py), [tài liệu giới hạn vật lý](physics_model.md).
- [Kiểm thử DP với liệt kê đầy đủ](../tests/test_evaluator_parity.py), [kiểm thử SC giải tích](../tests/test_safety_car_replanning.py), [thống kê hiện tại](../f1lab/experiments/statistics.py), [huấn luyện tổng hợp](../tyre/train.py) và [WLS](../tyre/fitter.py).

Không suy diễn rằng bảng lịch sử đã được tái lập trên phiên bản đang chạy. Số liệu chiến dịch mới phải trích từ manifest/kết quả của chính chiến dịch đó, kèm trạng thái hoàn tất và mẫu số.

## 3. Các lỗi phải sửa trước khi nộp

| Mức | Vị trí báo cáo gốc | Vấn đề | Cách sửa tối thiểu, không đổi mã số |
|---|---|---|---|
| Bắt buộc | [Định nghĩa khả thi:171–175](../output/report_review/2026-12-04/report_original/main.tex#L171-L175), [penalty:496](../output/report_review/2026-12-04/report_original/main.tex#L496) | Vừa viết `không stint nào vượt L_max`, vừa nói `vượt thì phạt, không cấm`. Công thức T không có penalty nhưng dùng như fitness. | Định nghĩa riêng miền hard/soft, thời gian T và fitness J=T+P. Mỗi bảng ghi chế độ cliff, giới hạn dừng và đại lượng đang so sánh. |
| Bắt buộc | [DP:263–266](../output/report_review/2026-12-04/report_original/main.tex#L263-L266), [phụ lục:463–474](../output/report_review/2026-12-04/report_original/main.tex#L463-L474), [bảng P2](../output/report_review/2026-12-04/report_original/tables/tab_bench_new.tex#L3-L6) | DP ghi tối đa **2** dừng, GA được **1–3** dừng. Không cùng miền thì không được gọi gap so với nghiệm đúng cùng bài toán. DP trong mã hiện tại là Bellman theo stint, không phải bảng theo lap trong phụ lục. | Viết lại DP đúng mã và dùng chung RuleConfig, hoặc đánh dấu mô tả K=2 là lịch sử. Chỉ tính gap khi profile, nhiệt độ, N, pit, traffic, quy tắc đều trùng. |
| Bắt buộc | [Chuyển trạng thái DP:468](../output/report_review/2026-12-04/report_original/main.tex#L468), [SC lap25:14](../output/report_review/2026-12-04/report_original/tables/tab_sc.tex#L14) | DP cấm c'=c nhưng GA/SC có hai stint Soft liên tiếp. Thay bộ lốp mới cùng compound là một quyết định khác tiếp tục bộ cũ. | Cho phép cùng compound khi allow_same_compound=true trong cả mô hình lẫn DP; hoặc tuyên bố cấm và loại mọi kế hoạch đó khỏi so sánh. Không gộp hai stint cùng compound qua một lần pit. |
| Bắt buộc | [SC:281–287](../output/report_review/2026-12-04/report_original/main.tex#L281-L287), [phụ lục:522–525](../output/report_review/2026-12-04/report_original/main.tex#L522-L525) | Báo cáo nói GA quần thể40/chạy12–15 thế hệ; helper hiện tại không thực hiện vòng chọn lọc/lai/đột biến đó. Engine vật lý cũng không dùng warm-start GA này. | Gọi đúng là tìm kiếm hậu tố ngẫu nhiên có prefix bất biến ở helper giải tích; với engine gọi tìm kiếm hậu tố snapshot có giới hạn, không gọi là warm-start DAGA. Chỉ giữ mô tả GA cũ khi có mã và dữ liệu đúng phiên bản lịch sử. |
| Bắt buộc | [DRS/replay:213](../output/report_review/2026-12-04/report_original/main.tex#L213), [294–296](../output/report_review/2026-12-04/report_original/main.tex#L294-L296), [538–539](../output/report_review/2026-12-04/report_original/main.tex#L538-L539) | DRS ±giây/lap thuộc mô phỏng legacy trong báo cáo; engine vật lý hiện tại không có DRS, vùng kích hoạt hay drag thay đổi theo cánh. | Tách `legacy toy replay` với `reduced-order physical lab`. Không ghi engine mới có DRS. Không trình bày dữ liệu Arena như đầu ra của mô hình DRS lịch sử. |
| Bắt buộc | [Tóm tắt:60](../output/report_review/2026-12-04/report_original/main.tex#L60), [sử dụng dữ liệu:161–162](../output/report_review/2026-12-04/report_original/main.tex#L161-L162) | Câu đầu tạo ấn tượng mô hình benchmark được fit từ dữ liệu FastF1; mã huấn luyện hiện tại tạo dữ liệu tổng hợp. | Viết ngay trong tóm tắt: benchmark dùng hệ số nominal/synthetic; dữ liệu thực phục vụ mô tả/kiểm tra sai lệch riêng. Không dùng R² cao của synthetic recovery làm chứng cứ độ chính xác ngoài đời. |
| Bắt buộc | [SGA:236](../output/report_review/2026-12-04/report_original/main.tex#L236), [P2:322](../output/report_review/2026-12-04/report_original/main.tex#L322) | Bảng cấu hình vẫn ghi không crossover, baseline một dừng trong khi baseline hiện tại có crossover, biến độ dài và repair chung. Câu `chênh lệch còn lại do thích nghi` quá mạnh. | Tạo bảng P1 lịch sử/P2 hiện tại rõ ràng. SGA hiện tại pc=.80, pm=.15, khởi tạo khác DAGA; khác biệt không chỉ riêng adaptivity. Muốn cô lập adaptivity dùng ablation cùng khởi tạo/repair/budget. |
| Bắt buộc | [Giới hạn/độ chính xác DP:91](../output/report_review/2026-12-04/report_original/main.tex#L91), [kết luận:392–394](../output/report_review/2026-12-04/report_original/main.tex#L392-L394) | Dễ mở rộng `exact optimum` sang track-based/full2D/Arena. | Exact chỉ cho bài toán giải tích hữu hạn đã nêu. Với vật lý báo residual surrogate, không gọi optimality gap nếu chưa có reference thật. |

### 3.1 Không thể bỏ qua vì nghiệm nominal tình cờ giống nhau

Một giá trị nominal bằng 4497.997 s không chứng minh hai mô hình có cùng tập khả thi. Bài toán K≤2 có thể tình cờ đạt cùng nghiệm K≤3, nhưng dưới pit loss/nhiệt độ khác thứ hạng có thể đổi. Tương tự, DP hard-cliff và GA soft-cliff có thể cùng nghiệm trong một cấu hình mà vẫn là hai bài toán khác nhau. Khẳng định exact cần lập luận miền/recurrence và kiểm thử đối chiếu, không chỉ đối chiếu một con số.

## 4. Công thức thống nhất đề xuất cho chương phương pháp

### 4.1 Thời gian vật lý/giải tích và fitness phải có tên khác nhau

Cho S=((c₁,ℓ₁),…,(cₘ,ℓₘ)), K=m−1. Miền cơ bản gồm ℓₖ nguyên dương, tổng ℓₖ=N, ℓₖ≥ℓ_min, K_min≤K≤K_max và ít nhất q compound phân biệt; quy tắc đổi mới cùng compound được nêu riêng. Đây là miền dùng chung cho DP và GA.

Thời gian giải tích:

```text
T(S) = Σ_k T_st(c_k, ℓ_k, s_k) + K·T_pit + K·T_traffic
```

T_traffic chỉ xuất hiện nếu cấu hình thực sự có fixed traffic charge; nó không phải tương tác nhiều xe. Với oₖ=max(0,ℓₖ−L_max(cₖ)):

```text
Soft cliff: không cấm o_k>0; J(S)=T(S)+Σ_k(λ₁·o_k+λ₂·o_k²).
Hard cliff: yêu cầu o_k=0 trong miền; trên miền khả thi J(S)=T(S).
```

Các penalty cho sai tổng vòng, thiếu compound, sai stop/stint là cách evaluator chấm ứng viên ngoài miền; DP hiện tại tối ưu trực tiếp miền hợp lệ, không cần giả vờ rằng mọi ứng viên nhận một penalty lớn đều là khả thi. Quy tắc `is_valid=true` trong soft không đồng nghĩa không vượt L_max: dùng thêm `over_cliff` và công bố J/T riêng. Khi dùng fitness soft để tìm nghiệm rồi xếp hạng theo T, phải nói đây là hai tiêu chí, không gọi J là thời gian đua thực.

### 4.2 Tổng đóng: đúng với mô hình, không phải bằng chứng mô hình đúng

Với tuổi đầu stint a₀, độ dài L và lap bắt đầu s:

```text
Σ_i = Ls + L(L−1)/2
Σ_age = La₀ + L(L+1)/2
Σ_age² = La₀² + a₀L(L+1) + L(L+1)(2L+1)/6
T_st(c,L,s,a₀) = Lt_c + d₁Σ_age + d₂Σ_age²
                 + α(LN−Σ_i) − γΣ_i.
```

Đối với bộ mới a₀=0, công thức trong báo cáo đúng. Bổ sung a₀ làm rõ tại sao tiếp tục bộ đang dùng không được reset tuổi. Tính tổng đóng O(K) áp dụng đánh giá giải tích nhanh, không áp dụng bước tích phân full2D; bản detailed có thể cố ý O(N) để kiểm tra độc lập.

Đạo hàm liên tục của d₁a+d₂a² là d₁+2d₂a; **bước rời rạc** từ a lên a+1 là d₁+d₂(2a+1). Không dùng chung ký hiệu ∇ mà bỏ mất d₂ khi diễn giải finite difference. Nếu tham số chỉ yêu cầu d₂≥0 thì kết luận là convex; strict convex chỉ khi d₂>0.

### 4.3 DP theo stint: phù hợp triển khai hiện tại

Đặt F(s,u,M,p) là fitness nhỏ nhất còn lại tại lap s, khi u stint đã hoàn thành, mask compound là M và compound trước là p. Với u≥1, số pit trước stint s chính là u; stint cuối có K=u. Chọn compound c và độ dài L:

```text
G(s,c,L) = T_st(c,L,s,0) + P_cliff(c,L)
L ∈ [ℓ_min, N−s+1]
Hard cliff bổ sung L≤L_max(c)
Nếu allow_same_compound=false thì c≠p
M' = M ∪ {c}

F(s,u,M,p) = min theo c,L của
  G(s,c,L), nếu s+L=N+1, u≥K_min và |M'|≥q;
  G(s,c,L)+T_pit+T_traffic+F(s+L,u+1,M',c),
      nếu s+L≤N và đủ vòng cho stint kế tiếp.
```

Không mở rộng trạng thái khi u≥K_max+1 hoặc còn ít hơn ℓ_min lap. Trạng thái đầu F(1,0,∅,∅). Vì s tăng nghiêm ngặt, đồ thị không có chu trình; tính tối ưu theo Bellman có thể chứng minh bằng quy nạp trên số lap còn lại. Tuổi không cần là chiều trạng thái riêng trong **DP theo stint mới** vì mỗi hành động bao trọn một bộ lốp mới; snapshot đang chạy là bài toán khác, không tự động được DP này giải chính xác.

Đây là mô tả [mã DP hiện tại](../f1lab/strategy/dp.py#L17-L75). Độ phức tạp thô với C compound, B=K_max+1 stint và bitmask có thể chặn bởi O(N²·B·2^C·C²) thời gian, O(N·B·2^C·C) bộ nhớ trạng thái, cộng bảng chi phí stint. Đây là upper bound, không khẳng định số lần gọi evaluator bằng số state. Số 75,831/28,888 và 1,381/1,345 trong phụ lục gốc không được giữ như số đo của thuật toán mới nếu không có log đúng phiên bản.

Đã có [kiểm thử](../tests/test_evaluator_parity.py#L52-L81) DP với liệt kê đầy đủ các bài toán nhỏ cho cả hard/soft và cho phép/cấm cùng compound. Đây là căn cứ tốt cho tính đúng của cài đặt; không thay thế định nghĩa miền và lập luận đúng thuật toán.

### 4.4 Bất biến thứ tự stint: phải giới hạn phạm vi kết luận

Với α,γ cố định theo lap và không phụ thuộc chiến lược:

```text
Σ_i [α(N−i)−γi] = αN(N−1)/2 − γN(N+1)/2.
```

Đó là hằng số; mục tiêu giải tích chỉ còn tổng chi phí các stint mới, số pit và penalty. Bởi vậy nhiều hoán vị của **cùng multiset stint** hòa nhau; không tuyên bố M20–S14–M19 là nghiệm duy nhất.

Cần thêm điều kiện: so sánh chỉ giữa các hoán vị **vẫn khả thi**. Nếu cấm hai compound kề nhau giống nhau, một hoán vị có thể không hợp lệ. Tính đối xứng không còn bảo đảm trong snapshot có tuổi đầu khác0, pit discount theo lap, nhiệt độ biến thiên theo thời gian hay vật lý phụ thuộc fuel/traffic. Không chuyển nguyên xi chứng minh này sang Arena.

## 5. SC: ba cơ chế khác nhau cần phân loại rõ

| Cơ chế | Hiện thực hiện tại | Được khẳng định | Không được khẳng định |
|---|---|---|---|
| Helper giải tích mang tên warm_start_optimize | [Mã:171–254](../thanh_vien_1_algorithm_ga/src/ga_strategy/optimizer.py#L171-L254): cố định prefix; thử compound một stint, chia đôi hai stint và một số hậu tố ngẫu nhiên; số mẫu phụ thuộc warm_generations | So sánh pit tại ranh giới SC với kế hoạch stay hiện có; một pit boundary được giảm chi phí; tuổi và compound của lap đã chạy giữ nguyên | GA quần thể40 với selection/crossover/elitism trong12–15 thế hệ; tái sử dụng quần thể GA; tối ưu receding horizon hoàn chỉnh |
| Replanner engine vật lý | [SnapshotSuffixPlanner](../f1lab/simulation/replanning.py#L14-L162): tối đa240 ứng viên hợp lệ; dùng wear/fuel/progress thật và prefix hoàn thành bất biến; forecast flag giả định20s | Tìm kiếm hậu tố quan sát được, quyết định stay/đổi stop tương lai; không biết trước lịch kết thúc SC | Warm-start DAGA, DP exact, incident prediction hoặc giảm pit không điều kiện cho mọi lần pit |
| Replay legacy mô tả trong báo cáo | Điều chỉnh giây/lap, tốc độ/pit theo hệ số trong mô tả lịch sử | Minh họa định tính khi được ghi rõ legacy và đúng dữ liệu phiên bản | Kết quả engine lực/quỹ đạo, hoặc xác nhận DRS/dirty-air ngoài thực tế |

`warm_generations` là tên tham số tương thích, không đủ để gọi việc lấy warm_generations×12 mẫu là thế hệ di truyền. Tương tự, chỉ nối lại tên API cũ không chứng minh cài đặt cũ còn tồn tại.

Bảng SC lap25 có hai Soft liên tiếp và thêm stop; nếu bảng DP dùng K≤2 thì không được so độ tốt của nó như cùng bài toán. Bảng này cũng ghi median7runs nhưng chưa cung cấp đủ version/seed/plan input/raw run để kiểm tra tính tái lập trong bản nguồn báo cáo được nhận. Nên giữ thành ví dụ lịch sử có nhãn, hoặc thay bằng kết quả campaign hiện tại kèm method `snapshot_suffix_search` và thời gian đo đúng cấu hình. Không sao chép lại các mili-giây cũ thành tốc độ replanner mới.

SC/VSC trong engine hiện tại là speed cap, phanh có lực, ràng buộc thứ tự main-route và pit tích phân; không có xe safety car vật lý hay quy định F1 đầy đủ. Lịch random mặc định tập trung ở đầu thời gian đua; nghiên cứu dài dùng lịch tường minh early/mid/late và ghi điều kiện quan sát. Giảm pit trong đánh giá phải chỉ áp dụng cơ hội thật sự tới được, không lấy tổng pit×hệ số cho toàn bộ race.

## 6. Vật lý: bổ sung có giá trị nhưng không xác nhận telemetry

Engine hiện tại có lực kéo/phanh, drag/downforce, giới hạn grip kết hợp, curvature, fuel mass và wear theo quãng đường; lap time là đầu ra của tích phân, không phải ảnh động từ tổng thời gian. Đây là phân biệt quan trọng so với replay legacy, đủ cho mục tiêu kỹ thuật của đồ án.

Tuy nhiên:

1. μ và hệ số wear vật lý là giả định độc lập; không đổi d₁,d₂ có đơn vị giây thành grip. L_max được dùng như life scale ước lượng, không phải ngưỡng hỏng đo được. Thermal model giải tích và grip/wear vật lý là hai ánh xạ khác nhau.
2. Không có DRS trong [tương tác vật lý](../f1lab/simulation/interactions.py) hoặc [vehicle](../f1lab/physics/vehicle.py). Không có mô hình aero CFD, lốp transient, chiến thuật ERS hay collision chuyên nghiệp.
3. Bản đồ có nguồn MIT được pin, nhưng width/pit/racing lines ước lượng. Pit_service_s là thời gian dừng phục vụ; không đồng nghĩa T_pit incremental trong mô hình giải tích. Không cộng hai lần fuel/wear/pit penalty vào thời gian tích phân.
4. Full2D vẫn **tối ưu bằng surrogate** track-based rồi chạy engine riêng. Residual full−surrogate không phải optimality gap; kết quả heuristic tốt trong surrogate không bảo đảm tối ưu thứ hạng ở vật lý/Arena.
5. Ghost là thí nghiệm xe độc lập; Arena phụ thuộc đối thủ/grid, không phải nhiều quan sát độc lập chỉ vì có nhiều xe.
6. Kiểm tra finite state/zero excursion/timestep convergence là kiểm chứng số và phạm vi ổn định, không là bằng chứng dự đoán thời gian F1 thật. Kết quả so sánh rất nhỏ phải đối chiếu sai số timestep trên cùng chiến lược cố định; không tái tối ưu khi muốn đo riêng sai số tích phân.

Do đó nên đưa vật lý vào chương `mở rộng kiểm chứng ngoài surrogate`, không dùng để hợp thức hóa câu `đã hiệu chuẩn từ FastF1`.

## 7. Các sửa toán/diễn giải nên làm, không cần mở rộng thí nghiệm

### 7.1 WLS và clipping

Phụ lục [WLS:445–455](../output/report_review/2026-12-04/report_original/main.tex#L445-L455) gần với triển khai IRLS. Nhưng [mã fitter](../tyre/fitter.py#L58-L74) giải hệ normal equations rồi clip β≥0 theo từng tọa độ. Đây **không nhìn chung là nghiệm exact của least-squares có ràng buộc không âm**; không gọi là NNLS tối ưu chính xác. Ghi rõ phép chiếu heuristic sau bước IRLS, ảnh hưởng scale của các cột1,a,a² và rằng không có bảo đảm nhận dạng nhân quả wear/fuel/driver từ dữ liệu tổng hợp nhiều xe.

Câu `training dùng dữ liệu thực khi≥20lap rồi fallback` phải gắn đúng pipeline và artifact. [tyre.train](../tyre/train.py#L102-L110) hiện gọi generator tổng hợp; việc có loader FastF1 không có nghĩa các hệ số benchmark đã được fit từ loader đó.

### 7.2 T_ref theo °C là quy tắc kinh nghiệm

δ=(T−T_ref)/T_ref với T tính theo °C không phải tỉ số nhiệt độ tuyệt đối có ý nghĩa nhiệt động học. Giữ được như quy tắc empirical được chọn, cần đơn vị và T_ref>0 nhất quán; không quảng bá là phương trình vật lý phổ quát. Clamp hiện tại còn giữ an toàn cho life nominal<8; câu `không bao giờ dưới8` trong báo cáo chỉ đúng cho các life nominal≥8 đang liệt kê.

### 7.3 Tính công bằng của baseline và ablation

SGA hiện tại dùng representation/repair/operator chung, fixed pc=.80/pm=.15, uniform initialization; DAGA dùng weighted initialization, rate schedule và chaos. Vì khác cả initialization, so sánh hai tên thuật toán không tự cô lập causal effect của adaptivity. Ablation nên giữ ngân sách evaluation, miền và các thành phần khác cố định; `physics_repair=false` vẫn có neutral feasibility repair, không có nghĩa bỏ kiểm tra hợp lệ. `split_merge=false` chỉ loại đề xuất thay đổi số stint ở nhánh được kiểm soát, không bảo đảm mọi repair/initialization khác không đổi cấu trúc.

### 7.4 Chi phí và bằng chứng thống kê

- So sánh evaluation budget lẫn runtime; cached surrogate có chi phí không đều, DP states không phải GA strategy evaluations. Hai thuật toán chạy đồng thời có thể có runtime chịu contention; không suy ra speedup phần trăm từ thời gian campaign tổng.
- [compare_paired hiện tại](../f1lab/experiments/statistics.py#L31-L78) mặc định two-sided. Báo cáo một phía phải nêu rõ gọi với alternative thích hợp và hướng hiệu ứng; không dùng p-value lịch sử một phía để mô tả test mặc định mới.
- All ties là `not_tested`, không chế p=.05 hay coi p=1 là bằng chứng tương đương. Muốn tuyên bố tương đương cần margin định trước và phân tích tương đương riêng; học phần chỉ cần nói chưa thấy khác biệt trong các cấu hình đã thử.
- Optimizer seed là lặp ngẫu nhiên thuật toán; environment seed chỉ là lặp vật lý khi nó thật sự thay lịch/tình huống. Greedy lặp seed ở môi trường deterministic vẫn là control lặp lại, không tăng số quan sát độc lập.
- Fixed event lists khác nhau là các điều kiện được định trước; không gộp như cùng một phân phối stochastic chỉ để tăng n. Nhiều optimizer seed trên cùng environment không thay thế nhiều environment độc lập.
- Không xếp hạng survivor mean khi có DNF/invalid/missing; giữ mẫu số yêu cầu/thực hiện/thành công. So sánh trong cohort cùng track/model/temperature/rules/budget/field; không lấy trung bình raw seconds của các map khác nhau.

## 8. Bao nhiêu chứng cứ là đủ cho học phần?

### Bộ tối thiểu nên có trong bản nộp

1. **Định nghĩa đúng bài toán** hard/soft, miền stop/compound, T và J; mô tả DP theo mã và lý do Bellman đúng.
2. **Kiểm chứng tính đúng:** closed-sum so lap-loop, tuổi ban đầu khác0, DP so exhaustive bài toán nhỏ, same-compound new sets, trường hợp vô nghiệm, deterministic seed; không chỉ ảnh dashboard.
3. **Baseline công bằng:** DAGA/SGA cùng miền và evaluation budget; DP exact chỉ giải tích; greedy control; các cấu hình và seed lưu cùng raw result.
4. **Thực nghiệm vừa đủ:** budget response, ablation các thành phần chính, một kiểm tra temperature/pit dài đủ tác động wear; báo cáo cả hòa/thua và thất bại. Không cần thêm hàng nghìn lượt chỉ để làm dày bảng.
5. **SC có kiểm soát:** prefix/tuổi lốp giữ nguyên; một vài lịch early/mid/late và paired replanning on/off, nêu predictor và giới hạn; không gọi nó GA khi không chạy GA.
6. **Độ tin cậy mô hình:** tách nominal/synthetic-fit/real-data audit, offset/RMSE và thiếu dữ liệu; không sửa kết luận bằng hình ảnh mô phỏng.
7. **Tái lập:** phiên bản/mã hash, profile/map checksum, seed, lệnh chạy, artifacts và trạng thái hoàn tất. Cần phân biệt `đã có mã`, `đã kiểm thử`, `đã chạy thí nghiệm`, `chỉ đề xuất`.

Với bộ tối thiểu này, một báo cáo có kết quả âm về adaptivity vẫn có giá trị học thuật: hiểu rõ thiết kế thí nghiệm, tính đúng và giới hạn suy luận. Việc full-distance còn đang chạy không ngăn viết chương phương pháp; nhưng chưa được ghi tổng số lượt cuối là đã hoàn tất.

### Chỉ bổ sung nếu còn thời gian; không phải điều kiện nộp

- Convergence dt=.05/.025 trên vài chiến lược30lap cố định, nhất là nóng/push và cặp solver có chênh lệch rất nhỏ.
- Bảng surrogate residual/rank agreement trên các map/điều kiện không dùng tuning; không chỉ mean residual.
- Một so sánh rule hard/soft như sensitivity có nhãn, thay vì trộn kết quả.
- Thử nghiệm so heuristic suffix search với baseline stay và một suffix reference nhỏ có thể liệt kê, để tách lợi ích phản ứng SC khỏi lợi ích tên DAGA.
- Kiểm tra inventory số bộ lốp chỉ khi thực sự đưa vào mô hình; chưa có thì nêu hạn chế, không buộc mở rộng phạm vi lúc đóng gói.

Không cần thêm neural network, Bayesian model hay tối ưu tương tác giao thông chỉ để đạt số trang. Các mở rộng đó là công việc nghiên cứu khác, dễ phá tính tái lập của bản đang đóng băng.

## 9. Gợi ý bố cục khoảng 30 trang, không kéo dài bằng log

| Phần | Trang mục tiêu | Nội dung cần có |
|---|---:|---|
| Tóm tắt, mục tiêu và câu hỏi nghiên cứu | 2 | Bài toán học phần, ba mức model, các khẳng định có/không đưa ra |
| Bối cảnh và công trình liên quan | 2 | DP/GA/race strategy; tránh mô tả phổ thông F1 quá dài |
| Dữ liệu, provenance và giới hạn | 3 | nominal/synthetic/real tách biệt, cleaning, thiếuSoft/51vs53lap |
| Mô hình và toán | 5 | miền, T/J, tổng đóng, thứ tự stint, thermal empirical, Bellman chính xác |
| Thuật toán và tái lập | 4 | DAGA/SGA/repair/ablation, budget, seed, snapshot suffix đúng tên |
| Thiết kế thí nghiệm | 3 | cohort/pairing/holdout, failure accounting, runtime và đơn vị mẫu |
| Kết quả và phân tích | 6 | exact gap, budget, ablation, SC, vật lý dài; kết quả âm và residual |
| Thảo luận, đe dọa tính hợp lệ và kết luận | 3 | khác model/realrace, numericerror, không tự suy ra novelty |
| Tài liệu tham khảo | 2 | trích dẫn thực sự dùng; giấy phép dữ liệu riêng trong artifact |
| **Tổng** | **30** | Điều chỉnh theo quy định trường; phụ lục log/schema có thể nằm ngoài phần chính |

Bảng đầy đủ hàng nghìn run, log cài đặt và ảnh tất cả dashboard nên để thư mục artifacts/appendix; phần chính chỉ giữ các bảng trả lời câu hỏi nghiên cứu. Thống nhất ngôn ngữ và tên thuật toán trước khi cắt/giãn trang.

## 10. Checklist sửa nhanh cho bản zip cuối

- [ ] Tóm tắt không còn tạo ấn tượng nominal/synthetic coefficients là real calibration.
- [ ] Mọi bảng có model mode/profile, N, rules hard/soft, stop bound, same-compound rule, seed/budget và số thành công/tổng.
- [ ] DP được mô tả theo stint hiện tại; state counts và bảng lịch sử có version hoặc bị bỏ khỏi khẳng định hiện tại.
- [ ] Warm-start helper và snapshot suffix planner có đúng tên, không giữ quần thể40/12–15 thế hệ không tồn tại trong phiên bản này.
- [ ] DRS chỉ còn nhắc như bối cảnh/legacy toy, không được đánh dấu tính năng engine vật lý.
- [ ] SGA cấu hình đúng; câu cô lập adaptivity được thay bằng ablation hoặc diễn giải thận trọng.
- [ ] Phân biệt race_time/objective/surrogate residual/exact gap; không gọi penalty là thời gian vật lý.
- [ ] All-ties, invalid/DNF/missing và sample independence được báo đúng.
- [ ] Kết quả full-distance dùng snapshot đã hoàn tất đúng thời điểm, hoặc ghi rõ phần đang chạy; không chọn bỏ run xấu.
- [ ] Lệnh tái lập, manifest/checksum, toàn bộ raw results, giấy phép map và hạn chế khoa học nằm trong gói cuối.

**Phán định:** sau các sửa bắt buộc, hướng nghiên cứu hiện tại hoàn toàn đủ làm một đồ án có phương pháp và báo cáo khoảng30 trang. Giá trị là cài đặt kiểm chứng được và suy luận đúng phạm vi. Muốn nâng thành bài báo mới cần thêm câu hỏi/đóng góp phương pháp được chứng minh trên đối chứng cạnh tranh và đánh giá độc lập; lượng mô phỏng hoặc giao diện đẹp không thay thế được yêu cầu đó.
