# Phạm vi gói ZIP bằng chứng

Gói cuối giữ toàn bộ nội dung hữu ích của checkout, không chỉ các file Gittracked:
source, toán/tài liệu, tests, configs/maps/models, frontend build, mọi output
thực nghiệm/log/CSV/plot/SQLite và artifact được sinh. Báo cáo ZIP gốc được giữ
byte-for-byte, kèm giải nén và đánh giá độc lập. Nguồn bổ sung origin/main có
manifest revision/checksum riêng, không bị nhập nhầm vào frozen implementation.

## Các loại trừ có chủ ý

- `.git/` không sao chép trực tiếp; `history/repository.bundle`, log và status giữ
  full reachable refs/history để khôi phục bằng Git. Bundle cũng được quét decoded
  object content; nếu thấy secret thì từ chối, không phát hành có điều kiện.
- `.venv`, `node_modules`, môi trường Conda/Python phát hiện được ở mọi độ sâu,
  bytecode và cache công cụ là dependency dựng lại từ lockfile, không bằng chứng.
- Secret filenames, private credential folders, environment/private key files,
  symlinks, special files không đưa vào ZIP. Manifest ghi đường dẫn/lý do loại;
  không theo symlink ra ngoài repo hoặc home.
- SQLite WAL/SHM không copy mù; dùng online backup chứa các transaction đã commit,
  quick_check và checksum. Chưa terminal thì package từ chối; lock coordinator
  giữ trong quá trình snapshot để tránh tranh chấp writer.
- Cache download lịch sử/pickle không cần cho báo cáo không thêm từ nhánh khác.
  Raw/clean parquet, weather/GT, code collector và replay lịch sử đã phục hồi có
  manifest; không execute pickle không tin cậy.

Các kết quả trong `output/` **không bị loại toàn bộ vì Gitignore**. Điều này quan
trọng vì trial/report/SQLite hầu hết là output chưa commit. Gói có thể chứa một
số bản sao cùng nội dung dưới đường dẫn repo và review cho tiện tra cứu; manifest
SHA256 cho phép nhận diện, không coi chúng là sample mới.

## Điều kiện phát hành

Không có campaign/experiment đang queued/running/cancelling; đọc snapshot không
thay đổi trong quá trình đóng gói. ZIP stream có path an toàn, không duplicate
casefold names, không symlink. Từng file có SHA256/size, ZIP CRC và manifest được
đối chiếu lại sau khi hoàn tất. Report original giữ nguyên checksum. File ZIP
cuối nằm ngoài repo để không tự đóng gói chính nó và không ghi đè bản đã có.
Pattern secret scan là lớp phòng ngừa, không chứng minh ảnh/encryption hoặc định
dạng secret chưa biết không có thông tin nhạy cảm; không public gói chứa dữ liệu
cá nhân/tác giả nếu người sở hữu chưa đồng ý.

## Khôi phục phiên bản

```bash
git clone history/repository.bundle restored-repo
```

Bản repo snapshot trong ZIP là trạng thái cuối ở thời điểm đóng gói (có status
manifest), còn run manifests giữ revision/fingerprint lúc tính toán. Commit
checkpoint tài liệu không tự làm nguồn numerical đổi; không viết lại lịch sử
commit để đổi provenance của run cũ.
