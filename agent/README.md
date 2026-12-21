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

| File | Loại | Nội dung |
|---|---|---|
| `tools.py` | công cụ | 12 công cụ LangChain (hàm gắn `@cong_cu`, tức `@tool` có thêm bắt lỗi đầu vào; docstring là lời tả, kiểu tham số thành schema), cộng công cụ tìm web chạy phía Anthropic: tìm và đọc Điều luật, lịch sử và so sánh phiên bản, Điều liên quan, Điều đi kèm, mục lục, văn bản hướng dẫn, tính ngày, tính lãi, soạn văn bản |
| `lawyer.py` | agent | lời nhắc hệ thống; agent ReAct của LangGraph (`create_agent`), model lấy bằng `init_chat_model`, trí nhớ là checkpointer SQLite |
| `db.py` | lưu trữ | cơ sở dữ liệu SQLite: tài khoản, phiên đăng nhập, phần hiển thị của hội thoại |
| `__main__.py` | vận hành | server web: đăng ký, đăng nhập, đổi mật khẩu, chat, lịch sử hội thoại, tải file |
| `index.html` | giao diện | trang chat duy nhất |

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
