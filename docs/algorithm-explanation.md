# Giải thích thuật toán tìm ảnh cây

## Từ 38 phép đo hình thái đến gradient không gian

Thiết kế đối chứng đo thân, tán, cành, rễ và bối cảnh sau khi xác định từng bộ phận. Với ảnh chụp ở nhiều tỷ lệ, góc, mức sáng và độ che khuất, điều kiện đo thường không đạt. Trong 505 ảnh, 484 mặt nạ thân chưa đủ tin cậy, 486 ảnh cần ROI tán ước lượng, 21 ảnh có ít nhất một đặc trưng hợp lệ và 12/38 chiều có biến thiên. Đối chứng không trả đủ năm ảnh cho cả 12 truy vấn đánh giá. Lưới gradient cho phép đo cấu trúc ảnh khi không thể phân vùng đáng tin cậy. Mỗi ô mô tả phân bố hướng và mật độ tín hiệu biên tại một vị trí tương đối. Các phần nền, bóng đổ và vật che cũng tạo biên và có thể ảnh hưởng kết quả.

## Từ ảnh đến 108 giá trị

1. [`preprocess_image`](../src/tree_cbir/preprocessing.py) sửa hướng theo EXIF, chuyển RGB, ghép alpha lên nền đen nếu ảnh RGBA, cắt giữa về tỷ lệ 3:4 và đổi kích thước Lanczos đến 768 × 1024 px khi cần. Truy vấn nhận JPEG và PNG.
2. [`_gradient`, `extract_structure`](../src/tree_cbir/features/crown_structure.py) thu nhỏ RGB bằng nội suy diện tích đến 96 × 128, chuyển xám trong [0,1] và làm trơn Gaussian 3 × 3. Sobel 3 × 3, hệ số 1/8, ước lượng tốc độ đổi mức xám theo trục ngang `dx` và dọc `dy`. Độ lớn `m = hypot(dx,dy)`; hướng không dấu `theta = atan2(dy,dx) mod pi`. Hướng gradient vuông góc với đường biên, và chuyển tiếp sáng–tối đảo cực vẫn mô tả cùng hướng không dấu.
3. Mỗi pixel có trọng số `v = min(m / max(P90(m), 0.006), 1) * exp(-0.5*((x-47.5)/33)^2)`. Co thang theo P90 giảm ảnh hưởng của mức tương phản chung, với sàn để hạn chế khuếch đại tín hiệu yếu. Gaussian ngang ưu tiên phần giữa ảnh. Lưới 4 hàng × 3 cột, ô 32 × 32 px, giữ thông tin biên nằm ở phần nào của ảnh.
4. Đặt `b = 8*theta/pi`, `k = floor(b)`, `a = b-k`. Pixel đóng `v*(1-a)` vào bin `k mod 8` và `v*a` vào bin `(k+1) mod 8`. Tâm tám bin cách nhau 22,5°. Tổng phiếu từng bin là cột trước L1 trong giao diện. Chia tám tổng cho tổng phiếu của ô. Nếu tổng bằng 0, giữ tám số 0. Năng lượng biên là trung bình `v` của 1.024 pixel trong ô, đã thuộc [0,1].
5. Ghép hàng từ trên xuống, cột từ trái sang phải. Trong từng ô, đặt tám histogram theo thứ tự bin 0–7 rồi đến năng lượng. Với hàng `r=1..4`, cột `c=1..3`, index bắt đầu từ 0 là `9*(3*(r-1)+c-1)`, năng lượng lệch 8. Do đó `12*9=108`. Các đoạn 0–26, 27–53, 54–80 và 81–107 lần lượt mô tả bốn dải ngang, mỗi dải chứa ba ô. `FEATURE_NAMES` sinh tên cùng thứ tự.
6. `P95(gray)-P05(gray) >= 0,055` và tỷ lệ pixel có `m > 0,018` trong các cột `[16,80)` phải đạt ít nhất 0,006. Đây là điều kiện cần về tín hiệu của cả ảnh. Giá trị 0 trong ô là phép đo có thể xảy ra. Histogram được chuẩn hóa trong từng ô, năng lượng được chuẩn hóa theo công thức trên. Bộ 108 chiều dùng miền tự nhiên [0,1], không fit Min–Max theo gallery.

## Từ 108 giá trị đến Top 5

[`StructureGallery.search`](../src/tree_cbir/services/structure_retrieval.py) từ chối tệp trùng SHA-256 với ảnh đã đăng ký hoặc ảnh tín hiệu thấp, lấy nhóm ảnh gallery đạt ngưỡng và chuyển truy vấn về float32 cùng độ chính xác lưu trữ với ứng viên. Phép cộng khoảng cách dùng float64.

- [`cell_distances`](../src/tree_cbir/features/crown_structure.py) tính `TV(j) = 0,5 * sum(abs(hq(j,k)-hg(j,k)))` trên tám bin và `E(j) = abs(eq(j)-eg(j))`.
- `d(j) = 0,8*TV(j)+0,2*E(j)`. `D = sum(d(j))/12`. Điểm `s = clip(1-D,0,1)` là thang tương đồng của phép đo.
- Lấy tối đa năm ảnh theo `(D tăng dần, ID tăng dần)`. Khi ứng viên A và B hoán đổi thứ hạng, có thể đọc từng giá trị `(dA(j)-dB(j))/12` để biết ô nào cải thiện hoặc làm xấu khoảng cách của A. Khoảng cách bằng nhau dùng thứ tự từ điển của ID.
- [`publish_gallery`, `read_gallery`](../src/tree_cbir/redesign_database.py) công bố, xác minh checksum, số dòng và bốn version của snapshot. PostgreSQL/pgvector lưu vector `vector(108)` float32, ID, đường dẫn, SHA, cờ tín hiệu và diagnostics. `load_structure_gallery` đọc trong một giao dịch chỉ đọc với snapshot nhất quán. Xếp hạng exact chạy trong RAM vì công thức sử dụng hai loại thành phần với trọng số riêng.
- [`render_analysis`](../src/tree_cbir/structure_analysis.py) đọc đúng trace, hiển thị các toán hạng và ảnh trung gian lấy từ extractor. Bản đồ màu, thang hiển thị độ lớn và lưới vẽ là trực quan hóa. Ảnh ứng viên được tái lập từ tệp đã kiểm tra SHA và so khớp toàn bộ vector float32 với PostgreSQL.

## Ví dụ 103.jpg

Ô hàng 1 cột 1 khi so với 105.jpg có `TV = 0,1366199292` và `E = 0,0703750253`, nên `d = 0,1233709484`. Cộng đủ 12 ô được khoảng 1,231637, suy ra `D = 0,102636` và `s = 0,897364`. 334.jpg có điểm 0,892341 và `D = 0,107659`. Tại ô (1,1), 105.jpg có chi phí lớn hơn 334.jpg 0,051848, nhưng tại ô (1,3), chi phí nhỏ hơn khoảng 0,089035. Tổng cả 12 ô cho 105.jpg khoảng cách nhỏ hơn khoảng 0,005023. Phần Giải thích thứ hạng cho phép cộng các chênh lệch có dấu. Top 5 là 105.jpg, 334.jpg, 89.jpg, 115.jpg và 240.jpg.

## Đánh giá và câu hỏi vấn đáp

Thiết kế được chọn bằng development và validation, sau đó khóa trước khi đánh giá. Phương pháp mới trả đủ năm ảnh cho 12/12 truy vấn đối chứng trên 51 ảnh tham chiếu có nhãn dáng trội. Precision@5 = 0,400 lấy trung bình số ảnh cùng nhãn trong năm hạng chia 5. Recall@5 = 0,223 lấy trung bình số ảnh cùng nhãn trong năm hạng chia tổng số ảnh cùng nhãn trong 51 ảnh cho mỗi truy vấn. Việc chấm một lượt và phạm vi 51 ảnh giới hạn khả năng suy rộng. 430.jpg có 0/5 kết quả cùng nhãn. 113.jpg và 124.jpg gần trùng dù SHA khác. Chưa xác nhận 500 ảnh đáp ứng toàn bộ tiêu chí học thuật.

| Câu hỏi | Câu trả lời kỹ thuật |
| --- | --- |
| Tại sao xóa dấu của hướng? | Một đường biên vẫn có cùng phương khi bên sáng và tối đổi chỗ. Histogram chu kỳ 180° và hai bin nhận phiếu nội suy để tránh nhảy đột ngột tại ranh giới. |
| Vì sao giữ thêm năng lượng? | Hai ô có thể có histogram tỷ lệ giống nhau nhưng một ô hầu như phẳng. Năng lượng giữ thông tin về mức biên sau khi histogram chia tổng. |
| Ảnh 0,90 giống nhau 90%? | 0,90 là một trừ khoảng cách theo vector và trọng số. Độ đúng hình thái được đánh giá bằng nhãn riêng. |
| Tại sao ảnh hạng nhất có vài ô kém hơn hạng hai? | Quy tắc dùng trung bình 12 chi phí. Chênh lệch đóng góp có dấu có thể bù qua các vị trí. |
| Có nhận dạng loài hoặc cây cụ thể không? | Phương pháp đo cấu trúc biên theo vị trí ảnh. Hai loài cùng dáng hoặc ảnh có nền tương đồng vẫn có thể được xếp gần nhau. |
| Vì sao khóa version và dùng float32? | pgvector lưu float32. Ép truy vấn cùng biểu diễn với ứng viên làm rõ các toán hạng, còn checksum và bốn version ngăn ghép dữ liệu không tương thích. |
| Có thể tái lập một con số? | Tải CSV truy vấn/cặp và JSON. Chọn cùng một ô, tính nửa tổng tám chênh lệch hướng, tính chênh năng lượng rồi áp trọng số và lấy trung bình 12 ô. |
