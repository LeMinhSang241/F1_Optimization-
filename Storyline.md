# Storyline F1 Strategy Optimization

> [!info] Tóm tắt một dòng
> Bài báo được định vị là một **khung đối sánh phân tích có kiểm định, tái lập được** cho bài toán tối ưu chiến thuật pit-stop F1 trên dữ liệu telemetry FastF1 2023 (Monza và Silverstone). Trọng tâm là tách bạch hai việc: thuật toán tìm kiếm tốt đến đâu, và mô hình vật lý sai lệch với thực tế bao nhiêu.

---

## 1. Luận điểm cốt lõi

Bài báo không đề xuất một thuật toán tiến hóa mới để "thắng" mọi đối thủ. Thay vào đó, nó trả lời một câu hỏi cơ bản hơn: **khi so sánh các thuật toán tối ưu chiến thuật F1, ta đang đo cái gì, và đo có công bằng không?** Câu trả lời được xây dựng qua bốn đóng góp.

### 1.1. Nghiệm chuẩn toàn cục (Exact Ground Truth)
- Dùng **quy hoạch động ngược Bellman (Bellman DP)** để giải chính xác mô hình thời gian vòng chạy dạng đóng.
- Hàm đánh giá một stint được rút gọn về độ phức tạp $O(K)$ nhờ công thức tổng lũy thừa Faulhaber.
- Nghiệm DP đóng vai trò thước đo tuyệt đối để mọi thuật toán heuristic được chấm điểm theo khoảng cách tới tối ưu thật.

### 1.2. Kiểm định tính công bằng của phép so sánh (Protocol P1 và P2)
- **Protocol P1** (nhánh `main`): `DAGA-F1` thắng `SGA` có ý nghĩa thống kê, với $p = 9.77 \times 10^{-4}$.
- Tuy nhiên chiến thắng này chủ yếu đến từ việc `SGA` bị giới hạn cứng ở chiến thuật 1-stop, chứ không phải do `DAGA-F1` tìm kiếm tốt hơn.
- **Protocol P2** (nhánh `f1lab`): cả hai thuật toán được dùng cùng biểu diễn đa điểm dừng và cùng toán tử sửa lỗi vật lý. Kết quả là cả hai đều hội tụ về đúng nghiệm tối ưu toàn cục của DP trên **10/10 seed**.

### 1.3. Giá trị thực tiễn: tái lập kế hoạch thời gian thực
- Điểm mạnh thật sự của `DAGA-F1` nằm ở cơ chế **khởi động nóng (warm-start)** khi có Safety Car.
- Chiến thuật được tái tối ưu trong khoảng **$2.9\text{--}4.1\text{ ms}$**, đủ nhanh để cập nhật giữa hai vòng đua.

### 1.4. Kiểm định sai số thực tế (Objective Fidelity Audit)
So sánh thẳng thắn mô hình danh định với dữ liệu vòng chạy sạch của FastF1:
- Mô hình lệch hệ thống **$+2.21\text{--}2.33\text{ s}$/vòng** tại Monza.
- Chiến thuật tối ưu theo mô hình là 2-stop, trong khi top 3 tay đua thực tế chọn 1-stop.

Từ đó mở ra hai hướng tiếp theo: mô hình **đa xe (multi-car)** và **hiệu chuẩn bằng dữ liệu lớn**.

---

## 2. Cấu trúc bài báo và trọng tâm từng phần

| Phần | Trọng tâm |
| --- | --- |
| **Abstract và Section 1** (Introduction) | Viết theo bốn đóng góp ở trên; không tuyên bố thuật toán heuristic vượt trội tuyệt đối |
| **Section 2** (Related Work, `Table 2`) | Hệ thống 50 tài liệu tham khảo (đều có DOI/URL gốc) thành 4 nhánh phương pháp, đối chiếu qua ma trận so sánh 7 chiều |
| **Section 3–4** (Data và mô hình dạng đóng) | Chuẩn hóa quy trình lọc nhiễu FastF1 (`Table 3`, `Table 17`); dẫn xuất hàm đánh giá stint $O(K)$ |
| **Section 5–6** (Methodology và Experiments) | Kết quả Protocol P1 (`Table 6`), Protocol P2 (`Table 7`), tốc độ tái lập kế hoạch khi có SC (`Table 9`), độ nhạy nhiệt độ đường đua (`Table 10`), kiểm định sai số thực tế (`Table 11`) |
| **Section 7–8** (Discussion, Limitations, Conclusion) | Phân biệt rõ điều kết quả chứng minh được với những giới hạn mô hình chưa bao quát |

---

## 3. Thông điệp chốt

- [x] Có nghiệm chuẩn chính xác (DP) làm thước đo
- [x] Chỉ ra và sửa lỗi thiên lệch khi so sánh thuật toán (P1 so với P2)
- [x] Chỉ ra giá trị thực dụng của `DAGA-F1` ở tái lập kế hoạch thời gian thực
- [x] Thừa nhận sai số giữa mô hình và dữ liệu thực, kèm hướng khắc phục
