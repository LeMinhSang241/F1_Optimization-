# TASK.md - làm hết task cho t trong tuần này, hoặc là trước thứ 3

- **Mục tiêu:** Nhắm tạp chí Giao thông / ITS Q1/Q2 (*TR Part C*, *IEEE TITS*, *Transportmetrica*, *JITS*).
- **Quy tắc dữ liệu:** Giữ nguyên `v1` (9.148 trial) làm mốc audit; toàn bộ chạy mới `v2` lưu thư mục riêng. **Chưa push.**
- **Trạng thái đồng bộ (`main`, 13/12/2026):** Đã gộp `feat/hoan-thien-simu`, `feat/daga-v2-beam`, đại tu UI (`1a718ec`), vá & mở rộng DAGA-v2/Beam (`d59f214`), và hoàn thành nâng cấp Exact NNLS + spec `v2` (`31881e4`).

## 1. Võ Hoàng Thông (Tác giả chính - Full Paper, NNLS & Thực nghiệm v2)
- [ ] Cập nhật thứ tự tác giả (**Võ Hoàng Thông** là First/Corresponding Author) và biên tập hoàn chỉnh `main.tex` (5 section chính + Appendix) theo khung `v1 → v2` *(đã có sẵn bản nháp `docs/v2_algorithm_draft.tex` và `docs/v2_tyre_nnls_draft.tex`)*.
- [x] Nâng cấp `tyre/fitter.py` sang **Exact NNLS** (`scipy.optimize.nnls`) + chuẩn hóa tách hiệu ứng tay đua (FWL); vá edge-case ở `tyre/metrics.py` (giữ `solver="legacy_clipped"` cho `verify_report_evidence.py`, test ở `tests/test_tyre_nnls_fitter.py`).
- [ ] Chạy đánh giá out-of-sample (Leave-One-Driver-Out & Held-Out Stint RMSE/`R^2`) trên 4–6 chặng từ Nhật Sang *(đã hoàn thiện pipeline `scripts/evaluate_tyre_oos.py` & chạy xong mốc 2 chặng Monza/Silverstone 2023 vào `output/tyre_oos_v2/`; chờ thêm 2–4 chặng từ Nhật Sang)*.
- [ ] Chạy lại toàn bộ thực nghiệm `v2` vào output riêng: Analytical (`DP`, `DAGA-v1/v2`, `SGA`, `Beam Search`, `Greedy` + Ablation sạch), 30-lap Surrogate/Full-2D, **Monte Carlo SC/VSC** (50–100 seeds), Arena, Holdout *(đã dựng sẵn spec ở `configs/campaigns/v2/` qua `scripts/prepare_v2_study.py` và nâng cấp `analyze_mass_results.py`, `plot_mass_report.py`, `finalize_report_analysis.py` cho `v2`)*.
- [ ] Chạy **Matched Fine-Timestep Audit** cho cả 2 đối thủ ở `dt = 0.05 / 0.025 / 0.0125 s`; chạy `verify_campaign_evidence.py` + `finalize_report_analysis.py` chốt CSV/SHA256 *(đã có sẵn `configs/campaigns/v2/v2_matched_timestep_audit.json` và script `scripts/run_matched_timestep_audit.py`)*.

## 2. Lê Minh Sang (Lõi thuật toán v2 & Baseline mới)
- [x] Sửa `operators.py` & `optimizer.py`: bỏ hardcode `MIN_STINT_LENGTH = 4`, bỏ double-repair, bỏ ngưỡng `25/18` khi `physics_repair=False`, thay prior cứng 65/30/5 bằng Capacity-Aware / Uniform Prior (`DAGA-v2`).
- [x] Sửa `f1lab/simulation/replanning.py`: scale `flag_forecast_s` theo thời gian vòng SC + thêm ngưỡng hysteresis `min_gain_s` (kèm guard tối đa 1 mốc pit được discount).
- [x] Thêm baseline xác định mạnh `f1lab/strategy/beam_search.py` (**Surrogate Beam Search**) và nối vào `adapters.py` (kèm hỗ trợ 0-stop, `progress_callback`/`cancel_check` và `_beam_cost`).
- [x] Viết test `tests/test_beam_and_v2_ga.py` và soạn nháp phần Thuật toán + chứng minh Appendix A (`docs/v2_algorithm_draft.tex`, đã rà và sửa Lemma A.3 + đánh số LaTeX).

## 3. Nguyễn Nhật Sang (Dữ liệu đa chặng & Phân phối SC/VSC)
- [ ] Dùng `fastf1_loader.py` lấy & làm sạch **4–6 chặng khô 2023–2024** (Monza, Silverstone, Bahrain, Barcelona, Red Bull Ring, Suzuka).
- [ ] Xuất bảng Cleaning Funnel chuẩn (tách riêng in-lap/out-lap/outlier), chuỗi `TrackTemp`, và Official Ground Truth (top 3–5 FIA) từng chặng.
- [ ] Tính **Net Pit-Loss thực nghiệm** từng chặng và trích xuất **phân phối xác suất, thời điểm, thời lượng SC/VSC thực** làm đầu vào Monte Carlo.
- [ ] Đóng gói parquet/JSON + manifest SHA256 + unit test data pipeline và viết nháp phần Data Characterization cho Thông.

## 4. Bùi Minh Khang (Đại tu UI hết "mùi AI" & Monte Carlo Charts)
- [x] Đại tu toàn bộ giao diện `frontend/src/` (`styles.css`, `viewer.css`, 3 trang `Race Viewer` / `Analysis` / `Full Experiments`): bỏ badge/gradient/câu chữ kiểu AI, tinh gọn chuẩn telemetry kỹ thuật, format lại code đang bị nén dòng (`App.tsx`, `Charts.tsx`, `ResultsPage.tsx`). *(Đã hoàn thành ở commit `3989514` + `1a718ec`; `results.ts` cũng đã được format sạch ở `a132528`.)*
- [x] Xây dựng biểu đồ **Monte Carlo cho toàn bộ lượt chạy** trên UI (`results.ts`, `Charts.tsx`, `ResultsPage.tsx`): vẽ `MonteCarloFanChart` (tất cả đường spaghetti + Median + dải IQR `p25–p75` & `p5–p95`, toggle đường cá thể, Export SVG) và `EcdfChart` (phân phối tích lũy `p5/p50/p95`) cho cả GA Convergence & Lap Progression. *(Hoàn thành ở `a132528` + vá ô màu SVG export, nét gạch ECDF trùng nhau & nhãn `init_prior`/`ablation`.)*
- [x] Thêm `monte_carlo_fan` và `ecdf` vào backend `f1lab/experiments/plots.py` (xuất SVG/PNG). *(Hoàn thành ở `a132528` + vá chống chữ chú thích đè trục X & nét gạch ECDF.)*
- [x] Viết test (`results.test.ts`, `tests/test_plots_monte_carlo.py`), check `npm test` + `npm run build`, chụp ảnh UI 300 DPI + xuất hình vector cho Thông. *(Hoàn thành ở `a132528`/`5d36f3b` tại `output/v2/khang_charts/`; tùy chọn thêm: nối `daga_v2`/`beam` vào dropdown UI khi cần demo trên web.)*

## 5. Nguyễn Minh Quốc (Related Work, Chuẩn Tạp chí & QA Bản thảo)
- [x] Viết trọn vẹn mục **Related Work** theo hướng Giao thông/Vận trù học kèm **Bảng ma trận so sánh** công trình của nhóm với các nghiên cứu nền tảng & gần đây.
- [x] Mở rộng `refs.bib` lên **35–45 bài Q1/Q2 kiểm chứng 100% DOI** (ưu tiên 2020–2026: *TR Part C/E*, *IEEE TITS*, *Transportmetrica*, *JORS*, *ASOC*, *ESWA*).
- [x] Rà Author Guidelines tạp chí mục tiêu để chuẩn hóa template `main.tex`, soạn **Highlights**, **Graphical Abstract**, **Cover Letter** & gợi ý Reviewers.
- [x] QA độc lập toàn bài: đối chiếu 100% số liệu `main.tex` với CSV `v2`, check đồng nhất ký hiệu, chạy `scripts/check_report_structure.py` và kiểm biên dịch sạch trên Overleaf.

## Done trước khi nộp
- [ ] Toàn bộ `pytest` + `npm test` + `npm run build` xanh; `v1` nguyên vẹn, `v2` đủ ledger/SHA256.
- [ ] UI sạch hết mùi AI, chạy mượt biểu đồ Monte Carlo tất cả lượt chạy; `main.tex` compile 0 lỗi trên Overleaf. *(Đã xong phần đại tu UI ở `3989514`; còn biểu đồ Monte Carlo và `main.tex`.)*
