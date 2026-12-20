# Việc của bạn

Bạn đang ở thư mục gốc dự án `better-call-Saul`. Hãy xử lý lần lượt các lô sau:

- `retrieval/cau_thanh/dau_vao/lo_01.txt` → `retrieval/cau_thanh/ket_qua/sol/lo_01.jsonl`
- `retrieval/cau_thanh/dau_vao/lo_02.txt` → `retrieval/cau_thanh/ket_qua/sol/lo_02.jsonl`
- `retrieval/cau_thanh/dau_vao/lo_03.txt` → `retrieval/cau_thanh/ket_qua/sol/lo_03.jsonl`
- `retrieval/cau_thanh/dau_vao/lo_04.txt` → `retrieval/cau_thanh/ket_qua/sol/lo_04.jsonl`

Với MỖI lô:

1. Đọc TOÀN BỘ file đầu vào. Đầu file là đề bài (tiếng Việt), phía sau là dữ liệu: một lô Điều của Bộ luật Hình sự.
2. **Tự bạn làm đúng đề bài đó** (không gọi API hay viết chương trình để làm thay): mỗi Điều trong lô một dòng JSON, đúng thứ tự, không bỏ Điều nào, theo đúng mẫu và quy tắc trong đề bài. JSON phải hợp lệ: không chú thích `//`, không bọc trong ```.
3. Ghi kết quả ra file đầu ra tương ứng ở trên (mỗi dòng một Điều). Lô dài thì có thể ghi làm nhiều phần rồi nối lại, nhưng file cuối cùng phải đủ mỗi Điều một dòng.
4. Kiểm tra lại: mọi dòng đọc được bằng JSON, và tập mã `"dieu"` trùng đúng với các dòng `### BLHS_D…` trong file đầu vào. Thiếu thì bổ sung.

Không sửa bất kỳ file nào khác. Xong thì báo: mỗi lô có bao nhiêu Điều đầu vào, ghi được bao nhiêu dòng, có vấn đề gì không.
