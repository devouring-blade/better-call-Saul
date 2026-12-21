# Hệ thống hỏi đáp luật có khả năng cập nhật theo thời gian

Hệ thống trả lời câu hỏi pháp luật trên 4 bộ luật năm 2015 (Hình sự, Tố tụng hình sự, Dân sự, Tố tụng dân sự), và biết
mỗi Điều luật đã thay đổi thế nào qua các lần sửa đổi. Gồm ba phần nối tiếp nhau:

| Phần | Thư mục | Làm gì |
|---|---|---|
| 1. Kho luật theo thời gian | [law_builder/](law_builder/README.md) | cắt bộ luật gốc thành Điều, khoản, điểm; một agent đọc văn bản sửa đổi và đề xuất thay đổi, người duyệt trên web; chấm bằng văn bản hợp nhất |
| 2. Truy xuất | [retrieval/](retrieval/README.md) | cắt Điều hiện hành thành chunk, tìm Điều luật bằng cách gộp nhiều tín hiệu, đề cử thêm Điều tòa hay áp dụng kèm, rồi LLM lọc lấy các Điều cần viện dẫn |
| 3. Agent trả lời | [agent/](agent/README.md) | ứng dụng chat có đăng nhập, lưu hội thoại bằng SQLite; luật sư ảo dựng bằng LangGraph: gọi bộ tìm, hỏi lại tình tiết còn thiếu, đọc Điều luật theo ngày, so các phiên bản, xem văn bản hướng dẫn, soạn văn bản |

Phần sau chỉ đọc kết quả của phần trước: truy xuất đọc kho luật, agent đọc cả hai.

## Thư mục khác

| Thư mục | Nội dung |
|---|---|
| `data/` | dữ liệu dùng chung: `input/` là file Word tải về (bộ luật, văn bản sửa đổi, hướng dẫn, hợp nhất), `law_store/` là kho luật do phần 1 dựng ra |
| `benchmark/` | 1.124 câu hỏi pháp luật thực tế, mỗi câu kèm các Điều luật đúng; dùng để đo truy xuất |
| `tests/` | kiểm thử |
| `experiments/` | các thí nghiệm của hệ cũ đã làm để chọn ra cấu hình truy xuất hiện tại, bộ đọc bản án PDF, và phần xử lý dữ liệu đời đầu; giữ làm minh chứng, ba phần trên không phụ thuộc vào thư mục này |
| `docs/`, `AI_benchmark/`, `benchmark_ban_an/` | tài liệu và hai bộ câu hỏi của hệ cũ, giữ làm minh chứng |
| `data_raw/` | án lệ và hỏi đáp thô (kho luật không dùng) |
