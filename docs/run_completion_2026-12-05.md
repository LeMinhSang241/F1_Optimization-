# Nhật ký hoàn tất campaign full-distance — 2026-12-05

Tài liệu này ghi lại các lần ngắt/resume và cách chốt mẫu số. Mục đích là để
người đọc gói bằng chứng phân biệt **thời gian chạy thực** với **thời gian theo
lịch**, và không nhầm checkpoint dở dang với kết quả cuối.

## 1. Danh tính campaign

- Campaign: `campaign-940778c81bae4f7dc552df0f`
- Tên: Full-distance relevance and robustness study 2026-12-04
- Bắt đầu: `2026-12-04T04:08:35.950322+00:00`
- Kết thúc: `2026-12-05T02:26:36.363233+00:00`
- Trạng thái cuối: `completed`
- Source fingerprint:
  `47fc93604531202d91205d3b723be59078c1399e5e56bed1817cb241fced685d`
- Numerical implementation fingerprint:
  `a48604d57fc02cc42d5af5e186588599a030d4162528553087a94e9aa50018d8`
- Plan hash:
  `940778c81bae4f7dc552df0f7fa1937ebd677c4272a7bba139c76f6e51d9b9d7`
- Active wall time ghi trong report: `14.133,295960123001` giây (≈3 giờ 56 phút)
- Thời gian theo lịch: khoảng 22,3 giờ (có các khoảng dừng/resume)

## 2. Các mốc ngắt và resume

| Mốc | Quan sát | Xử lý |
|---|---:|---|
| 2026-12-04 ~05:00 UTC | 1.627/5.976, stage `distance_budget_response` | Tiếp tục chạy |
| Checkpoint giữa | 5.303/5.976 | Máy/tiến trình bị ngắt; resume từ SQLite, giữ nguyên 5.303 case |
| Checkpoint sau | 5.466/5.976 | Tiến trình lại bị ngắt; resume từ SQLite |
| Checkpoint sau | 5.612/5.976 | Chuyển sang SC/VSC, Arena, holdout; resume |
| 2026-12-05 02:26 UTC | 5.976/5.976, 0 failed/invalid/DNF/missing | Campaign terminal |

Các file log resume:

- `output/mass_simulation/2026-12-04/full-distance-resume.log`
- `output/mass_simulation/2026-12-04/full-distance-resume-2.log`
- `output/mass_simulation/2026-12-04/full-distance-resume-3.log`

Hai log đầu chỉ còn cảnh báo `resource_tracker` về semaphore bị leak lúc process
kết thúc; không phải lỗi case. Log thứ ba ghi `Saved ... full-distance-result.json`.
Không có case nào bị chạy lại hoặc ghi đè bởi một nguồn khác.

## 3. Vì sao manifest có nhiều code revision?

Mỗi lần resume chạy trên checkout hiện hành, sau các commit tài liệu/tooling.
Vì vậy `recorded_code_revisions` trong ledger liệt kê nhiều commit. Đây là
revision của **lớp tài liệu/tooling**, không phải thay đổi numerical source:

- `source_fingerprint` giống nhau cho mọi run.
- `implementation_fingerprint` trước/sau giống nhau cho mọi run completed.
- `configuration_hash` khớp manifest.
- Verifier kiểm tra case identity, plan membership, source hash và summary
  denominator; kết quả `verified=true`, `integrity_violations=[]`.

Không được viết “campaign chạy liên tục không gián đoạn”. Cũng không được viết
“checkpoint 5.303 là kết quả cuối”. Chỉ 5.976 case terminal mới là mẫu cuối.

## 4. Chốt mẫu số

| Stage | Yêu cầu | Thành công | Failed | Invalid | DNF | Missing |
|---|---:|---:|---:|---:|---:|---:|
| `distance_exact_reference` | 36 | 36 | 0 | 0 | 0 | 0 |
| `distance_budget_response` | 2.160 | 2.160 | 0 | 0 | 0 | 0 |
| `distance_component_ablation` | 300 | 300 | 0 | 0 | 0 | 0 |
| `long_track_pace_sensitivity` | 2.160 | 2.160 | 0 | 0 | 0 | 0 |
| `long_physics_validation` | 864 | 864 | 0 | 0 | 0 | 0 |
| `long_observed_sc_policy` | 32 | 32 | 0 | 0 | 0 | 0 |
| `late_sc_vsc_stress` | 64 | 64 | 0 | 0 | 0 | 0 |
| `long_fixed_field_arena` | 72 | 72 | 0 | 0 | 0 | 0 |
| `long_unseen_map_holdout` | 288 | 288 | 0 | 0 | 0 | 0 |
| **Tổng** | **5.976** | **5.976** | **0** | **0** | **0** | **0** |

Tổng hai campaign là 9.148/9.148. Không có case nào bị loại khỏi mẫu số.

## 5. Kiểm chứng sau khi terminal

- `scripts/finalize_report_analysis.py` chạy thành công, tạo:
  - `output/report_review/2026-12-04/final_analysis/` (CSV + `analysis.md`)
  - `output/report_review/2026-12-04/final_primary_figures/` (32 hình + manifest)
  - `output/report_review/2026-12-04/FINAL_EVIDENCE_LEDGER.json`
  - `output/report_review/2026-12-04/verification/` (integrity JSON)
- Ledger: `requested_total=9148`, `successful_total=9148`,
  `all_trials_successful=true`.
- Timestep audit: 12 case cùng plan, dt .05 so với .025; max |delta| 4,374266 s.
- Test cuối (chạy lại trên cây tài liệu cuối):
  - algorithm package: 48 passed (11,00 s)
  - root suite: 188 passed, 1 warning, 110 subtests passed (97,27 s)

## 6. Bài học vận hành

- Không dựa vào nhãn `running` còn sót trong file state; kiểm tra process và
  `summary.complete`.
- Resume phải dùng đúng campaign ID, plan hash và store; không tạo campaign mới
  rồi gộp kết quả.
- Active wall time và thời gian theo lịch là hai đại lượng khác nhau; báo cáo
  không nên dùng “22 giờ” như thời gian tính toán thuần.
- Các log cảnh báo semaphore không phải failure; failure thật nằm ở status case
  và summary.
