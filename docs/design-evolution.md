# Thay đổi thiết kế Tree-CBIR

Điểm đối chiếu phần mềm là `d8ef9db` của `codex/final-integration`. Chủ dự án cho phép thay đổi đặc trưng, phân vùng, chuẩn hóa và xếp hạng trong phiên cải tiến. Nhánh `codex/data-driven-redesign` giữ được đường chạy baseline và thêm đường tích hợp mới. Bộ ảnh P02, gallery baseline, ảnh, báo cáo và bằng chứng cũ giữ nguyên.

## Nguồn thiết kế ban đầu

Chưa tìm thấy tệp mang tên `version.md` trong cây tệp tại `d8ef9db`, refs Git cục bộ hoặc các bản sao workspace đã kiểm tra. Nguồn lịch sử được xác nhận là tệp [Báo cáo môn HCSDLDPT - D23 Lớp 1 Nhóm 24.md](../../../Báo%20cáo%20môn%20HCSDLDPT%20-%20D23%20Lớp%201%20Nhóm%2024.md) tại workspace gốc, có tiêu đề “Báo cáo 1: yêu cầu 1 và 2”, mục **YÊU CẦU** chép đề bài và các mục 2.1–2.5 mô tả đủ X0–X37. SHA-256 đọc được là `59ba705a54ea9467900285209f05381d1c07142208ef11788f014ac492ded1b3`. Bảng dưới đây đối chiếu hồ sơ đã xác minh này. Tệp nguồn được giữ nguyên.

## Tín hiệu từ dữ liệu

Danh mục gồm 507 ảnh, 470 ảnh đã đúng kích thước, 15 ảnh resize và 22 ảnh cắt giữa rồi resize. Khảo sát 48 ảnh theo thứ tự băm cho thấy tán tròn, tán cột/tháp, tán rủ, tán xòe không đều, cành trơ và thân phình. Các ảnh có góc chụp, khoảng cách, ánh sáng, nền và mức cắt khung khác nhau. Chẳng hạn, 137.jpg chỉ cho thấy một đoạn thân, còn 497.jpg có phản xạ nước. Median độ bão hòa ảnh là 0,328 và mức sáng là 0,462 trên thang [0,1]. Khoảng P10–P90 của mật độ biên Canny là 0,188–0,354 trên ảnh thu nhỏ. Độ chênh sáng trung tâm–mép trải từ 0,020 đến 0,228 qua P10–P90. Các đại lượng này mô tả ảnh và có thể chịu ảnh hưởng của nền. [Khảo sát và sheet ảnh](../../redesign/survey/).

Trong 505 ảnh baseline, 484 mask thân được đánh dấu uncertain. Chẩn đoán cho 392 trường hợp trong số này cho biết tương phản hai biên, đáy hoặc tính nhất quán của tiền cảnh thiếu bằng chứng. 486 ảnh dùng ROI tán ước lượng. Rễ không đạt điều kiện reliability và bối cảnh thiếu bằng chứng loại trừ. X0–X3 chưa được bật trong cấu hình. X13–X16 mỗi chiều chỉ có một quan sát nên không active. Do đó chỉ 21 ảnh có phép đo hợp lệ và 12 chiều phân biệt. Dữ liệu này hỗ trợ kết luận về quy tắc validity và phụ thuộc quan sát. Nó chưa chỉ ra nguyên nhân vật lý cho từng mặt nạ sai. Không có lỗi thực thi các callback trong batch và sự cố PostgreSQL trong audit đã được khắc phục trước đó. [Diagnostics baseline](../../report-2/final-evidence/corpus-coverage.json).

## Đối chiếu biểu diễn

| Báo cáo 1 / baseline | Quyết định cho bộ mới | Giá trị giữ được và thông tin mất đi |
| --- | --- | --- |
| X0–X3, tỷ lệ chiều cao thân kỳ vọng và màu vỏ | Bỏ khỏi đường xếp hạng mới. Phép đo cần mốc đầy đủ hoặc mask vỏ, trong khi corpus baseline không tạo giá trị dùng được | Chấp nhận mất chiều cao toàn thân và màu vỏ đo trực tiếp. Cấu trúc biên ở ô dưới là tín hiệu bổ trợ |
| X4–X8, bề rộng, nghiêng, độ cong, số thân và nút giao | Dùng phân bố hướng biên ở các vị trí ảnh, không dùng phép đếm hoặc nối mốc thân | Hướng đứng, xiên và độ mạnh tương đối còn được biểu diễn. Không diễn giải một bin thành độ rộng, độ cong hoặc số thân |
| X9–X16, tỷ lệ lá, HSV và hình dáng tán | Giữ tín hiệu đường biên, độ dày chi tiết và vị trí tán qua các ô trên. Bỏ HSV khỏi profile đã chọn | Histogram có thể phân biệt một phần dáng và mức chi tiết. Không đo độ tròn, diện tích, sắc độ lá hay vòm tán một cách trực tiếp |
| X17–X19, diện tích, chiều dài skeleton và số nút cành | Giữ hướng biên xiên/ngang và mật độ chi tiết quan sát được. Bỏ skeleton và số nút thành phần | Có tín hiệu tri giác về mạng cành, nhưng không đo được topology |
| X20–X25, rễ | Bỏ bộ đo rễ khỏi profile mới vì baseline 0/505 quan sát hợp lệ | Không suy ra độ lan, độ dày, số rễ hoặc rằng rễ vắng mặt |
| X26–X37, màu, phương sai, biên và đường thẳng nền | Không dùng một nhóm màu/kết cấu nền riêng. Hạ ảnh hưởng biên gần mép qua Gaussian theo chiều ngang | Bối cảnh còn có thể ảnh hưởng qua các ô ảnh, đặc biệt ở nền rừng, vật thể và chân trời |

Bộ đặc trưng được chọn gồm **4 hàng × 3 cột × (8 bin hướng + 1 năng lượng biên) = 108**. Thứ tự theo hàng rồi cột. Cả SP-G108 và các chỉ số X0–X37 được định danh riêng. Không ánh xạ một chiều mới thành phép đo ngữ nghĩa cũ.

## So sánh và quyết định

| Phương án | P@5 development | P@5 validation |
| --- | ---: | ---: |
| Baseline X0–X37 | 0,000 | 0,000 |
| Gradient | 0,400 | 0,383 |
| Contrast Lab so với mép | 0,273 | 0,300 |
| Histogram HSV theo hàng | 0,327 | 0,267 |
| Gradient + contrast (50/50) | 0,345 | 0,317 |
| Contrast 70% + gradient 30% | 0,255 | 0,350 |
| Gradient/contrast/HSV (50/40/10) | 0,364 | 0,317 |
| Gradient + thống kê mặt nạ GrabCut (thử 35% và 65% mặt nạ) | 0,400 | 0,383 |

GrabCut khởi tạo bằng ellipse trung tâm và biên khung ở ảnh 96×128, chạy hai vòng. Chỉ có 76/493 ứng viên thỏa bộ lọc hình học. Các phép đo so sánh không cải thiện trên development và validation. Gradient được chọn theo P@5 của cả hai tập, chi phí thấp và không cần điều kiện phân vùng. Bản thân biểu diễn dựa trên histogram hướng gradient là một phương pháp cổ điển. Lưới, bin, trọng số trung tâm và khoảng cách ở đây là cấu hình riêng của bài toán, không chạy detector được huấn luyện sẵn. [Dalal và Triggs](https://lear.inrialpes.fr/people/triggs/pubs/Dalal-cvpr05.pdf) · [Rother, Kolmogorov và Blake](https://www.microsoft.com/en-us/research/publication/grabcut-interactive-foreground-extraction-using-iterated-graph-cuts/).

Ở đánh giá sau khi khóa cấu hình, gradient trả đủ 5 cho 12/12 ảnh so với 0/12 của baseline trên cùng tập đối chiếu 51 ảnh đã gán nhãn rõ. P@5/R@5 hình thái là 0,400/0,223 so với 0/0. Baseline có thể trả 5 cho truy vấn biểu diễn 103.jpg trên gallery đầy đủ, nên 0/12 chỉ áp dụng cho split so sánh này. Ground truth ở đây là nhãn dáng trội từ một lượt đọc contact sheet trước xếp hạng. Những truy vấn đánh giá được tách khỏi vòng chọn phương án. Một số ảnh từng xuất hiện trong nghiên cứu lịch sử của nhóm, nên đây không phải tuyên bố về corpus mới hoàn toàn. Cần reviewer thứ hai và relevance bổ sung để suy rộng sang cả gallery. [Giao thức](../../redesign/survey/protocol.md) · [Kết quả đánh giá](../../redesign/assessment-v1.json).

## Công thức mới và ảnh hưởng đến hệ thống

P02 vẫn đưa ảnh về RGB 768×1024. Ảnh thu nhỏ thành 96×128 để đo gradient Sobel sau Gaussian 3×3. Độ mạnh chuẩn hóa bằng `g = min(|∇I| / max(P90(|∇I|), 0.006), 1)`. Mỗi pixel được nhân trọng số `exp(-0.5 ((x − 47.5)/33)^2)`. Hướng modulo π được chia 8 bin, nội suy phiếu giữa hai bin kề. Histogram chuẩn hóa tổng L1 trong ô, còn năng lượng là trung bình trọng số gradient của ô. Histogram rỗng lưu dãy 0 vì ô quan sát không có biên. Tất cả đại lượng có giới hạn tự nhiên [0,1], nên bỏ Min–Max theo corpus.

Với mỗi ô, `d = 0.8 × (Σ|h_q − h_g|/2) + 0.2 × |e_q − e_g|`. Điểm `s = clip(1 − mean(d), 0, 1)`. Quét exact và sắp theo điểm giảm dần, rồi ID tăng dần. Kiểm tra chênh lệch P95–P05 mức xám ≥ 0,055 và tỷ phần gradient > 0,018 ở vùng giữa ≥ 0,006 giúp từ chối ảnh gần phẳng. Đây là kiểm tra mức tín hiệu của ảnh, không phải nhận diện cây hay chứng nhận nguồn ảnh.

PostgreSQL dùng schema riêng, phiên bản schema/vector, extractor, normalization và ranker được kiểm tra khi đọc. Dữ liệu được ghi toàn bộ trong giao dịch với SHA-256 và khóa snapshot. Vector(108) lưu phiếu đã chuẩn hóa và năng lượng dạng float32. Query áp cùng biểu diễn trước khi cộng khoảng cách bằng float64. Streamlit tải kho thật và xuất trace theo 12 ô. Không chạy lẫn dữ liệu pgvector 38 chiều và 108 chiều.

Lượt ingestion xử lý 507 ảnh, ghi và đọc lại 505 ảnh, 0 lỗi. 505/505 ảnh gallery qua ngưỡng tín hiệu và cả 108 chiều biến thiên thực nghiệm. Query 103.jpg trả 105, 334, 89, 115 và 240 theo thứ tự giảm dần. Query 113.jpg cũng trả năm ảnh, với 124.jpg gần trùng ảnh đứng đầu. Phép kiểm ORB có 216/238 đối sánh inlier, phù hợp biến đổi crop/rescale giữa hai ảnh. Đây là trường hợp ngoại lệ quan trọng khi diễn giải chất lượng truy xuất trên 505 ảnh. Không phát hiện cặp gần trùng giữa query đánh giá và các ảnh gallery chấm nhãn hoặc dùng chọn phương án theo hai phép kiểm đã thực hiện. [Bằng chứng tích hợp](../../redesign/README.md).

## Nội dung báo cáo cần thay đổi

- Báo cáo 1 giữ nguyên bản gốc. Trong phần cập nhật trình bày lý do chuyển từ đo từng bộ phận sang đặc trưng biên phân bố theo vị trí. Tách chỉ tiêu P02 khỏi điều kiện ảnh hoàn chỉnh và đủ tiêu chí đề bài.
- Báo cáo 2 cập nhật Chương 1–4 với pipeline, 108 chiều, điều kiện chất lượng đầu vào, cơ sở dữ liệu riêng và công thức khoảng cách. Giữ kết quả Hybrid/V2/V3 như đối chiếu lịch sử.
- Chương 5 dùng cùng split cho bảng đánh giá, có mẫu số 51 ảnh đã gán nhãn. Thêm trace 103.jpg và 113.jpg, Top 5 có ảnh, một ca ảnh phẳng bị từ chối và các trường hợp gần về bố cục nhưng xa về dáng. Chương 6 ghi rõ giới hạn nhãn, nền ảnh, góc chụp và tỷ lệ hợp lệ theo tiêu chí học thuật chưa xác nhận.
