# Hệ thống hỏi đáp luật có khả năng cập nhật theo thời gian

Đồ án gồm hai tầng.

**Tầng 1: kho luật theo thời gian** ([data_processing/](data_processing/README.md))

- Nạp 4 bộ luật gốc năm 2015: Bộ luật Hình sự, Bộ luật Tố tụng hình sự, Bộ luật Dân sự, Bộ luật Tố tụng dân sự.
- Áp dần các văn bản sửa đổi theo ngày hiệu lực, nên mỗi Điều có đủ các phiên bản qua thời gian. Chỉ dẫn sửa đổi nào
  quy tắc không đọc được thì dùng LLM.
- Gắn văn bản hướng dẫn vào từng Điều.
- Đối chiếu kết quả với văn bản hợp nhất để chấm chất lượng.
- Dữ liệu lưu dưới dạng file JSON, có giao diện web để xem.

**Tầng 2: truy xuất và hỏi đáp** (đang làm)

- Bộ benchmark đánh giá truy xuất ([benchmark/](benchmark/README.md)): 918 câu hỏi pháp luật thực tế, mỗi câu kèm
  các Điều luật đúng.

## Thư mục

| Thư mục | Nội dung |
|---|---|
| `data_raw/` | văn bản gốc: bộ luật, văn bản sửa đổi, văn bản hướng dẫn, văn bản hợp nhất, hỏi đáp, án lệ |
| `data_processing/` | tầng 1: bốn bước nạp gốc, sửa đổi, hướng dẫn, đối chiếu; kho JSON; giao diện web |
| `benchmark/` | bộ câu hỏi đánh giá truy xuất, thống kê và báo cáo |
| `retrieval/` | tầng 2: truy xuất |
| `docs/` | báo cáo đồ án |
| `tests/` | kiểm thử |
