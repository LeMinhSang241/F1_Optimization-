Dữ liệu trong smoke-experiment.json là 24 lượt chạy analytical thật: DAGA và SGA, mỗi thuật toán 12 optimizer seeds, 30 vòng Monza, population 20, generations 25.

- monte_carlo_fan.svg và ecdf.svg: vector từ backend, mỗi file gồm GA và Lap Progression.
- monte_carlo_fan.png và ecdf.png: 3300 × 2220 pixel, 300 DPI.
- ui-*.svg: vector tải qua nút SVG của 4 biểu đồ UI.
- ui-*-300dpi.png: ảnh chụp UI với metadata 300 DPI, giữ nguyên pixel gốc, không nội suy phóng lớn. Chiều rộng 1217 pixel tương đương khoảng 4,06 inch ở 300 DPI.
- ui-*.jpg: ảnh chụp gốc từ trình duyệt.
- manifest.json: SHA256 của các file bàn giao.
- api-checks.json và ui-checks.json: kết quả kiểm tra tích hợp.
- store/: dữ liệu thực nghiệm kiểm tra được lưu riêng.

Cách đọc biểu đồ:

- Fan chart giữ tất cả đường chạy hợp lệ, Median, IQR p25–p75 và dải p5–p95. Mỗi mốc chỉ dùng các số liệu được ghi nhận tại mốc đó; không kéo dài history ngắn để lấp dữ liệu thiếu.
- ECDF GA dùng objective cuối được ghi nhận của mỗi lượt chạy. ECDF Lap Progression dùng thời gian vòng trung bình được ghi nhận của mỗi lượt chạy; mỗi run đóng góp một mẫu.
- Phân vị dùng nội suy tuyến tính, thống nhất giữa frontend và NumPy ở backend.
- Các cấu hình và cohort được tách riêng. Lượt chạy lỗi, có violations hoặc thiếu series không đóng góp mẫu.
- Bộ kiểm tra này hội tụ về cùng objective nên các ECDF có thể trùng nhau. Kết quả được giữ nguyên.

Chạy lại bộ dữ liệu/hình kiểm tra từ thư mục gốc repo:

    output/v2/khang_charts/.runtime/Scripts/python.exe output/v2/khang_charts/generate_evidence.py


Bản trình bày cho bài báo: chú giải dùng tên thuật toán và số mẫu; nhãn trục backend hiển thị số đầy đủ. Cấu hình chi tiết nằm trong metadata SVG/PNG và figure-captions.md. Dữ liệu gốc đã được kiểm tra bằng SHA256 trong data-integrity.json.
