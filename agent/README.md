# agent: luật sư ảo trả lời người dùng

Phần 3 của hệ thống. Một ứng dụng chat trên web: người dùng đăng ký, đăng nhập, kể vụ việc; agent (dựng bằng LangGraph,
model Claude) tra kho luật
([law_builder/](../law_builder/README.md)) và bộ tìm ([retrieval/](../retrieval/README.md)) rồi tư vấn kèm căn cứ pháp lý.

## Một lượt trả lời

1. Agent tách vụ việc thành các vấn đề pháp lý và gọi công cụ tìm cho từng vấn đề. Công cụ tìm chạy đủ bốn bước của phần
   truy xuất và trả hai danh sách: các Điều cần viện dẫn, và các Điều tòa hay áp dụng kèm nhưng vụ việc chưa đủ tình tiết.
2. Agent đọc toàn văn từng Điều trước khi viện dẫn, đúng bản có hiệu lực vào ngày xảy ra vụ việc; Điều đã sửa đổi thì
   so bản cũ với bản mới.
3. Với Điều hay đi kèm mà thiếu tình tiết quyết định (tuổi, tiền án, giá trị tài sản ...), agent hỏi lại người dùng
   thay vì viện dẫn.
4. Trả lời: kết luận, căn cứ pháp lý, phân tích, hướng xử lý; soạn đơn từ ra file Word khi được nhờ.

## Các file

`lawyer.py` là nơi dựng agent và chạy một lượt trả lời; đọc file này trước.

| File | Việc |
|---|---|
| `lawyer.py` | agent ReAct của LangGraph (`create_agent`): model, công cụ, trí nhớ (checkpointer SQLite); đổi tin nhắn của agent thành sự kiện cho giao diện |
| `prompt.py` | lời nhắc hệ thống |
| `tools/` | công cụ của agent |
| `web/` | ứng dụng web |
| `db.py` | cơ sở dữ liệu SQLite: tài khoản, phiên đăng nhập, phần hiển thị của hội thoại |
| `__main__.py` | khởi động server |

### Công cụ (`tools/`)

Mỗi công cụ là một hàm gắn `@tool` của LangChain. Tên hàm và docstring là thứ model đọc để biết khi nào nên gọi.

| File | Công cụ |
|---|---|
| `search.py` | `tim_dieu_luat`: tìm Điều luật cho một vấn đề |
| `articles.py` | `doc_dieu_luat`, `lich_su_dieu_luat`, `so_sanh_dieu`, `muc_luc`: đọc kho luật theo thời gian |
| `related.py` | `dieu_lien_quan` (theo dẫn chiếu trong luật), `dieu_di_kem` (theo thống kê bản án) |
| `guidance.py` | `tim_van_ban_huong_dan`, `doc_van_ban_huong_dan`: nghị quyết hướng dẫn |
| `calculate.py` | `tinh_ngay`, `tinh_lai` |
| `document.py` | `soan_van_ban`: xuất file Word |
| `schemas.py` | đầu vào của cả 12 công cụ |
| `shared.py` | tên bộ luật, đồ thị dẫn chiếu, hàm cắt chữ |
| `__init__.py` | danh sách công cụ đưa cho agent, thêm công cụ tìm web chạy phía Anthropic |

Đầu vào của mỗi công cụ là một schema pydantic trong `schemas.py`. Schema được gửi cho model để biết phải điền gì, và được
dùng để kiểm trước khi công cụ chạy: `"Điều 173"` được đọc thành `173`, còn mã bộ luật lạ, ngày sai dạng hay ngày không có
thật thì model nhận câu báo lỗi và tự gọi lại.

### Ứng dụng web (`web/`)

| File | Việc |
|---|---|
| `app.py` | ghép các phần dưới thành một ứng dụng, trả trang chủ |
| `accounts.py` | đăng ký, đăng nhập, đổi mật khẩu; kiểm người gọi đã đăng nhập chưa |
| `conversations.py` | xem, xóa hội thoại; tải file Word |
| `chat.py` | nhận câu hỏi, gửi từng bước của câu trả lời về trình duyệt, rồi lưu cả lượt |
| `schemas.py` | dữ liệu trình duyệt gửi lên |
| `index.html` | giao diện |

## Dữ liệu (`data/`)

| File | Nội dung |
|---|---|
| `app.db` | SQLite. Bốn bảng của ứng dụng: `nguoi_dung` (tên, mật khẩu đã băm PBKDF2 kèm muối riêng), `phien_dang_nhap` (mã phiên trong cookie, hạn 30 ngày), `hoi_thoai`, `tin_nhan`. Cùng file còn các bảng checkpoint của LangGraph, mỗi cuộc trò chuyện một thread |
| `*.docx` | văn bản agent đã soạn; chỉ người có hội thoại chứa file mới tải được |

Mỗi tin nhắn của agent lưu nguyên các bước của lượt trả lời (công cụ đã gọi, câu trả lời, file), nên mở lại hội thoại cũ
thấy đúng như lúc trả lời. Kho luật và chỉ mục tìm kiếm không nằm trong database: chúng chỉ đọc, vẫn là file ở hai phần
trước.

## Giới hạn

- Nếu một lượt trả lời bị lỗi giữa chừng, trí nhớ của cuộc trò chuyện đó bị xóa; lượt sau agent được nhắc lại các câu hỏi
  và câu trả lời cũ từ phần hiển thị, nên nhớ nội dung nhưng phải đọc lại Điều luật.
- Chưa có khôi phục mật khẩu khi quên, giới hạn số lần đăng nhập sai, phân quyền quản trị. Server chạy trên máy cục
  bộ, chưa có HTTPS.
