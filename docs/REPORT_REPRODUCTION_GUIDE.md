# Hướng dẫn tái lập và đọc gói bằng chứng DS106

## Thứ tự đọc khuyến nghị

Cả hai campaign đã terminal: extended 3.172/3.172 và full-distance 5.976/5.976,
tổng 9.148/9.148; failed/invalid/DNF/missing đều 0. Gói cuối được phát hành sau
khi hai campaign terminal.

1. `README_EVIDENCE.md` tại gốc ZIP: kết luận đủ/chưa đủ, corrections, kế hoạch
   30 trang.
2. `PACKAGE_MANIFEST.json`: inventory/file SHA256, phiên bản Git, exclusions và
   kết quả quét mẫu secret. Manifest không tự hash chính nó để tránh circularity.
3. `repository/docs/report_review_claims.md`: đối chiếu 14 bảng báo cáo gốc.
4. `repository/docs/report_method_sufficiency.md`: công thức, DP/rules và SC đúng mã.
5. `repository/output/report_review/2026-12-04/FINAL_EVIDENCE_LEDGER.json`: kiểm
   tra requested/observed/successful, status/fingerprint và nguồn report.
6. `repository/output/report_review/2026-12-04/final_analysis/`: CSV đầy đủ và
   analysis.md; `final_primary_figures/`: PNG/SVG + dữ liệu companion + manifest.
7. `repository/docs/report_final_results_2026-12-05.md`: bảng kết quả cuối và
   cách viết an toàn cho báo cáo 30 trang.
8. `repository/docs/run_completion_2026-12-05.md`: nhật ký ngắt/resume và mẫu số.
9. `report/original/DS106_F1.zip` là bản gốc không sửa; `report/review/` cung cấp
   giải nén, data/history bổ sung và verification. Bản repo có thể chứa thêm một
   bản sao các file review vì yêu cầu snapshot đầy đủ; checksum trùng không tạo
   experiment mới.

## Khôi phục source và môi trường

```bash
git clone history/repository.bundle restored-repo
cd restored-repo
uv venv .venv --python 3.14
uv pip install --python .venv/bin/python -r requirements-lab.lock
uv pip install --python .venv/bin/python --no-deps -e .
```

Không có `uv` có thể dùng venv/pip chuẩn. Lock local đã chọn Python 3.14; chọn
Python khác cần resolve/test wheel riêng. Không dùng pickle cache ngoài nguồn
đã tin cậy. Không cần Kaggle, token hay tài khoản cho bất kỳ kiểm chứng nào.

Git bundle giữ commit history; snapshot `repository/` còn giữ output/figures/
SQLite và các file chưa tracked mà Git clone không khôi phục. Đừng chạy
`git clean -fdx` lên snapshot bằng chứng. Đừng đổi model/hệ số rồi resume vào
campaign cũ; dữ liệu mới phải có ID và provenance mới.

## Kiểm chứng kết quả không chạy lại 9.148 trial

Tại `repository/`, cài dependencies rồi:

```bash
OPENBLAS_NUM_THREADS=1 .venv/bin/python scripts/verify_campaign_evidence.py \
 output/mass_simulation/2026-12-04/campaigns/campaign-3ae9c08dd48a536ffdedf3fb \
 --output output/verification-extended.json

OPENBLAS_NUM_THREADS=1 .venv/bin/python scripts/verify_campaign_evidence.py \
 output/mass_simulation/2026-12-04/campaigns/campaign-940778c81bae4f7dc552df0f \
 --output output/verification-full-distance.json
```

Verifier từ chối campaign chưa terminal, duplicate/foreign IDs, sai mẫu số,
case/config hash hoặc source numerical trước/sau không khớp. Đây là consistency
verification, không là chữ ký xác thực độc lập hay chứng minh external validity.
SQLite được backup online vào ZIP để giữ committed transactions của WAL.

## Tái tạo kiểm chứng bảng báo cáo

```bash
OPENBLAS_NUM_THREADS=1 .venv/bin/python scripts/verify_report_evidence.py \
 --assets output/report_review/2026-12-04/historical_assets \
 --report-dir output/report_review/2026-12-04/report_original \
 --official output/report_review/2026-12-04/verification/official_italy_2023.json \
 --output output/verification-report.json
```

Đây là capsule kiểm chứng offline **không phải** file `reproduce/make_tables.py`
được bài cũ nhắc nhưng không cung cấp. Capsule không gọi GA.optimize, không tải
FastF1, không sửa TeX. Các số timing được đo lại là sanity check mới, không raw
7 repeat lịch sử. Official classification trong JSON có URL/ngày truy cập và số
51 vòng; verifier không ngụ ý đã fetch lại URL khi chạy offline.

## Tái tạo CSV và primary plots từ terminal report

```bash
OPENBLAS_NUM_THREADS=1 .venv/bin/python scripts/finalize_report_analysis.py
```

Orchestrator kiểm cả hai campaign terminal/source consistency trước khi dựng
CSV/plots và ledger cuối. Nó không chạy solvers và không sửa paper. Các plot
budget/ablation/sensitivity giữ riêng cohort, không chọn theo p-value. Biểu đồ
auto vẫn cần người viết chọn subset/caption/phông chữ phù hợp template; không
chèn tất cả 32 hình vào phần thân 30 trang.

## Numerical audit cùng kế hoạch

```bash
OPENBLAS_NUM_THREADS=1 .venv/bin/python scripts/check_mass_numerics.py \
 output/mass_simulation/2026-12-04/full-distance-result.json \
 --output output/timestep-audit-rerun.json --workers 2
```

Lệnh này chạy lại 12 plan trong các cell đã khai báo ở bước tích phân nhỏ hơn;
không tìm chiến thuật mới. Kết quả hiện lưu có max observed delta 4,374266 s,
không universal bound. Đây là compute bổ sung thực sự, không chỉ đọc CSV; nên
không tự chạy nếu chỉ muốn xem bằng chứng đã có. Không cộng audit vào sample
optimizer hoặc infer một quan hệ tuyến tính giữa timestep và sai số.

## Chạy lại nghiên cứu nếu thật sự cần

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -m f1lab campaign \
 --preset extended --preview

OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -m f1lab campaign \
 --spec output/mass_simulation/2026-12-04/full_distance_study.json --preview
```

Xem preview trước, dùng root output mới khi thay điều kiện. Muốn tái lập run gốc
phải dùng đúng source/config/seed; không tái sử dụng một ID với mã khác. Case có
nhiều membership stage không phải replicate độc lập. Nếu máy bị tắt, resume dùng
committed rows và giữ active wall budget đã tiêu thụ; process trạng thái nhãn
`running` cũ không chứng minh còn sống. Kiểm `/proc`/job manager trước.

## Chưa được làm trong bộ bằng chứng này

Không viết thay báo cáo, không chỉnh dữ liệu để cải thiện kết quả, không giả
trạng thái completed, không biến raw p-value thành Holm significance bằng cách
chọn lại family, không gộp raw race seconds giữa map, không suy calibration từ
synthetic fit R², không coi nominal 53 lap là actual Italian GP 2023 race length.
TeX/PDF cần compile riêng nếu môi trường chưa có compiler; không suy số trang
chính xác từ 615 dòng nguồn hoặc 5.000 từ. Tác giả cần duyệt sửa claim trước khi nộp.
