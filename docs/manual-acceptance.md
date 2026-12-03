# Nghiệm thu thủ công Tree-CBIR 108 chiều

## Mở ứng dụng

Trên máy đã chuẩn bị, mở [http://127.0.0.1:8518](http://127.0.0.1:8518). Header phải ghi gallery PostgreSQL `spatial-gradient-corpus-v1` có 505 ảnh. Profile tương ứng với `spatial-gradient-108-v1`, chuẩn hóa `natural-bounds-histogram-l1-v1`, xếp hạng `spatial-gradient-tv80-edge20-v1` và extractor `crown-structure-extractor-v1:opencv-4.14.0`.

Nếu cần khởi động lại, dùng PowerShell trên máy này:

```powershell
Set-Location D:/HCSDLDPT/tree-cbir/outputs/redesign-worktree
docker compose --project-directory ../audit/develop-161ee75 -p tree-cbir-audit-161ee75 ps
./scripts/run_spatial_acceptance.ps1
```

Nếu trạng thái PostgreSQL là stopped, khởi động lại dịch vụ hiện có bằng `docker compose --project-directory ../audit/develop-161ee75 -p tree-cbir-audit-161ee75 start postgres`. Script dùng venv và cấu hình DB cục bộ đã có, không cần cài lại phụ thuộc hoặc nạp lại gallery. Trên môi trường khác, cấp `DATABASE_URL` trong tiến trình hoặc chỉnh tham số `-DatabaseEnv`, `-DatabasePort` và `-Python`. Ảnh gốc đối chiếu được đọc từ `TREE_CBIR_ORIGINALS` nếu có bản khớp SHA, còn dữ liệu xếp hạng dùng ảnh chuẩn hóa đã nạp.

## Kịch bản

| Tệp trong `D:/HCSDLDPT/tree-cbir/data/standardized` | Kỳ vọng |
| --- | --- |
| 103.jpg | 505 ảnh được so sánh. Xếp 105.jpg, 334.jpg, 89.jpg, 115.jpg, 240.jpg. Điểm lần lượt 0,897364; 0,892341; 0,891944; 0,886377; 0,876367. |
| 113.jpg | Xếp 124.jpg, 305.jpg, 15.jpg, 395.jpg, 59.jpg. 124.jpg là ảnh gần trùng theo kiểm tra đăng ký ảnh. |
| 105.jpg | Tệp trùng chính xác với gallery. Hệ thống nhắc dùng ảnh ngoài kho và trả 0 kết quả. |
| JPEG nhỏ/nén mạnh hoặc ảnh cây mới do chủ dự án cung cấp | Nếu đạt điều kiện tín hiệu, được tiền xử lý về 768 × 1024 và trả tối đa năm ảnh khác nhau. Tệp mới cần xác nhận nguồn trước khi gọi là unseen. |
| PNG trắng, hoặc tệp JPEG bị hỏng | PNG trắng báo thiếu tín hiệu. Tệp hỏng báo lỗi đọc. Kết quả cũ biến mất khi thay ảnh. |

Hai ảnh 103 và 113 được tách khỏi gallery demo. Các truy vấn đánh giá đã khóa dùng gallery đối chứng 51 ảnh nên nhiều ảnh có mặt trong kho demo và bị chặn theo SHA khi tải nguyên tệp vào kho 505 ảnh.

## Đối chiếu trong chế độ phân tích

1. Tải 103.jpg và bấm **Tìm ảnh**. Kiểm tra đủ năm hạng, khoảng cách tăng dần và điểm giảm dần. Điểm là một thước đo tương đồng.
2. Bật **Hiện phân tích kỹ thuật**. Mở **Ảnh truy vấn** để xem ảnh gốc, ảnh chuẩn hóa, ảnh trung gian, lưới, gradient và vector. Chọn ô khác để xem tám bin và năng lượng đúng ô.
3. Mở **So sánh ảnh**, chọn 105.jpg rồi 334.jpg. Đối chiếu hai vector, sai khác từng chiều và chi phí từng ô. Với 105.jpg ở ô (1,1), TV hướng xấp xỉ 0,1366199292, sai khác năng lượng 0,0703750253 và chi phí ô 0,1233709484. Bảng dưới cùng phải cho tổng khoảng cách xấp xỉ 0,102636.
4. Mở **Giải thích thứ hạng**, chọn A = 105.jpg, B = 334.jpg. Tổng cột chênh lệch đóng góp là `D(A)-D(B)` khoảng −0,005023. Dấu âm giải thích 105.jpg đứng trước theo công thức.
5. Tải **CSV** vector và **JSON** trace. CSV có 108 hàng dữ liệu, theo thứ tự hàng–cột rồi đến tám bin và năng lượng của ô. JSON có version, checksum, vector chuẩn float32, số ảnh xét và 12 chi phí cho mỗi ứng viên.
6. Thay ảnh bằng 113.jpg; xác nhận các hạng đổi. Lặp với trường hợp trắng, lỗi định dạng và trùng gallery. Cuối cùng thử ảnh ngoài toàn bộ corpus nếu có ảnh được phép dùng.

## Diagnostics và đối soát

- Mục **Phiên bản và thời gian pipeline** hiển thị thời gian nạp snapshot và thời gian máy chủ. Xem console Streamlit khi có thông báo lỗi. Giữ cấu hình kết nối và thông tin xác thực riêng.
- Xem `GET /_stcore/health` của localhost hoặc chạy `./scripts/run_spatial_acceptance.ps1 -Verify`. Lệnh tạo thư mục evidence mới, đối soát SHA của manifest và replay trong giao dịch rollback, rồi chạy đối chứng và AppTest.
- Truy vấn đọc trong PostgreSQL: `SELECT gallery_id,image_count,feature_schema FROM tree_cbir_redesign.gallery WHERE gallery_id='spatial-gradient-corpus-v1';`. Đối chiếu `SELECT count(*),min(vector_dims(descriptor)),max(vector_dims(descriptor)) FROM tree_cbir_redesign.observation WHERE gallery_id='spatial-gradient-corpus-v1';`. Kỳ vọng 505, 108, 108.
- Mã nguồn: [tiền xử lý](../src/tree_cbir/preprocessing.py), [gradient và công thức](../src/tree_cbir/features/crown_structure.py), [đọc kho và truy vấn](../src/tree_cbir/services/structure_retrieval.py), [giao diện](../src/tree_cbir/structure_ui.py), [phân tích](../src/tree_cbir/structure_analysis.py), [migration](../sql/redesign/001_spatial_gradient.sql). Xem thêm [giải thích vấn đáp](algorithm-explanation.md).

Ghi lại giờ thử, tên tệp, tình trạng và trace nếu gặp sai khác. Việc chủ dự án xác nhận các kịch bản này mới là nghiệm thu thủ công.
