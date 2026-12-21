# data_processing/ — xử lý dữ liệu (tầng 1): kho luật theo thời gian

Bốn bước riêng, chạy lần lượt. Mỗi bước một thư mục, một lệnh:

| Bước | Thư mục | Làm gì |
|---|---|---|
| 1. Nạp gốc | `b1_goc/` | Bộ luật gốc → số hiệu, tên, ngày hiệu lực, bộ luật cũ bị thay → cắt Phần / Chương / Mục / Điều / khoản / điểm |
| 2. Nạp sửa đổi | `b2_sua_doi/` | Văn bản sửa đổi → đọc từng chỉ dẫn thành lệnh (`doc_lenh.py`; câu code không hiểu thì `llm.py`) → áp vào bản gốc (`ap_dung.py`) → lịch sử từng Điều |
| 3. Gắn hướng dẫn | `b3_huong_dan/` | Nghị quyết HĐTP, nghị định… → đọc nó hướng dẫn Điều nào của bộ luật nào (`lien_ket.py`) |
| 4. Đối chiếu | `b4_doi_chieu/` | Văn bản hợp nhất (VBHN) → chỉ áp đúng những văn bản VBHN đã gộp → so từng Điều (`cham.py`). VBHN chỉ dùng để chấm, không sửa kho |

`doc.py` đọc file, `thong_tin.py` lấy thông tin, `cat.py` cắt Điều, `van_ban.py` gộp ba bước đó, `kho.py` kho JSON (dùng chung cho 4 bước). `tra_cuu.py`: hàm đọc kho cho tầng 2. `web/`: giao diện.

**Thời điểm thi hành dùng chung:** mỗi văn bản một ngày hiệu lực, đọc từ câu "… này có hiệu lực thi hành từ ngày …". Mọi Điều của
bộ luật gốc có hiệu lực từ ngày đó; phần do văn bản sửa đổi viết lại có hiệu lực từ ngày của văn bản sửa đổi. Ngoại lệ
"trừ các quy định sau đây…" cố ý bỏ qua. Văn bản đổi ngày hiệu lực của bộ luật (NQ 41/2017/QH14 lùi BLHS, BLTTHS 2015 tới
01/01/2018) thì bản gốc mở từ ngày mới.

## Lệnh

```powershell
.venv\Scripts\python.exe -m data_processing tat_ca
```

Chạy đủ 4 bước với `data_raw/` (khoảng 30 giây), cuối cùng in bảng chấm. Từng bước:

| Việc | Lệnh |
|---|---|
| Bước 1 | `python -m data_processing goc data_raw\bo_luat` |
| Bước 2 | `python -m data_processing sua_doi data_raw\sua_doi` (cả thư mục: tự nạp theo thứ tự ngày hiệu lực) · `--khong-llm` |
| Bước 3 | `python -m data_processing huong_dan data_raw\huong_dan` |
| Bước 4 | `python -m data_processing doi_chieu data_raw\vbhn\101-2015-QH13` · `--chi-tiet` in đúng những chữ còn lệch |
| Chỉ xem, không lưu | thêm `--xem-truoc` vào lệnh của bước nào cũng được |
| Kho có gì | `python -m data_processing ds` |
| Một Điều: lịch sử, bản ngày X, hướng dẫn | `python -m data_processing dieu 101/2015/QH13 35 --ngay 2027-06-01` |

Đưa một file mới: chọn đúng bước rồi đưa file, ví dụ `python -m data_processing sua_doi duong\dan\luat_moi.docx`.
Bước 2 chỉ áp chỉ dẫn sửa bộ luật. Nghị quyết HĐTP sửa nghị quyết HĐTP không xử lý (thư mục `data_raw/huong_dan/sua_nghi_quyet/`
không được nạp); văn bản hướng dẫn dùng nguyên bản.

## Giao diện (`web/`)

```powershell
.venv\Scripts\python.exe -m data_processing.web
```

http://127.0.0.1:8001 — **Tổng quan** (4 bước, bảng chấm VBHN) · **Nạp văn bản** (chọn bước, đưa file; có chế độ xem trước) ·
**Tra cứu Điều luật** (chọn bộ luật + ngày: bản có hiệu lực, lịch sử từng bản và chỗ thay đổi, văn bản hướng dẫn) ·
trang từng văn bản (lệnh sửa theo Điều) và từng VBHN (chỗ lệch).

## LLM

Chỉ gọi cho chỉ dẫn code không hiểu. LLM chỉ nói loại lệnh, vị trí, cụm từ; chữ luật mới vẫn do code lấy trong ngoặc kép, và code kiểm
cụm từ có thật trong câu. Gọi thẳng API Anthropic, khóa `ANTHROPIC_API_KEY` trong `.env` (model đổi bằng `LLM_MODEL`). Câu trả lời cất ở `data_processing/llm_da_doc/`,
nạp lại không gọi lần nữa. Hiện chỉ 1 chỉ dẫn cần LLM (Luật 59/2020/QH14 thay cụm từ tại điểm b khoản 2 Điều 74 BLTTDS).

## Dữ liệu (`data_processing/data/`, sinh ra, không đưa lên git)

| Thư mục | Nội dung |
|---|---|
| `b1_goc/` | bộ luật gốc: thông tin + các Điều |
| `b2_sua_doi/` | văn bản sửa đổi: thông tin + lệnh + chỉ dẫn không hiểu |
| `b3_huong_dan/` | văn bản hướng dẫn: thông tin + các Điều + `huong_dan_cho` {bộ luật: [Điều]} |
| `b4_doi_chieu/` | kết quả chấm từng VBHN (tên file: bộ luật + số VBHN): khớp / lệch / thiếu / thừa + chỗ lệch |
| `lich_su/` | mỗi bộ luật: {số Điều: [phiên bản: tu, den, nguon, cau_dan, bai_bo, noi_dung, khoan…]} |

## Cho tầng 2 (`data_processing/tra_cuu.py`)

```python
from data_processing import tra_cuu
tra_cuu.lay_dieu("100/2015/QH13", "51", "2020-01-01")   # bản Điều có hiệu lực ngày đó
tra_cuu.lich_su("101/2015/QH13", "35")                   # mọi bản theo thời gian
tra_cuu.cac_dieu("2026-12-03")                           # mọi Điều đang có hiệu lực ngày đó (lập chỉ mục)
tra_cuu.huong_dan("100/2015/QH13", "65")                 # văn bản hướng dẫn Điều đó còn hiệu lực
tra_cuu.van_ban("12/2017/QH14")
```

## Kết quả trên `data_raw/` (03/12/2026)

- Bước 1: 4 bộ luật, 426 / 510 / 689 / 517 Điều.
- Bước 2: 19 văn bản của Quốc hội, 460 lệnh, 0 chỉ dẫn không hiểu (1 nhờ LLM), 0 lỗi áp; 274 Điều có từ 2 phiên bản trở lên.
- Bước 3: 26 nghị quyết HĐTP, gắn vào 211 Điều.
- Bước 4, tỷ lệ Điều khớp VBHN:

| Bộ luật | VBHN | Khớp |
|---|---|---|
| BLTTHS 101/2015/QH13 | 05, 10, 46, 104, 17, 172/2026 | 100% cả 6 |
| BLTTDS 92/2015/QH13 | 24 (2022), 24, 11, 12, 21 | 100% |
| BLTTDS | 99 | 99,8% (VBHN gõ nhầm "Điếu") |
| BLHS 100/2015/QH13 | 11 / 135 | 99,8% / 99,5% (VBHN biên tập "hàng"→"hằng"; VBHN 135 lẫn câu chú thích vào Điều 235) |
| BLHS | 01 | 98,8% (file VBHN cũ còn số chú thích dính vào chữ: "Điều 134403") |

Mọi chỗ còn lệch đều do chính file VBHN, không do bước áp sửa đổi.

Kiểm thử: `python -m pytest -q tests/test_data_processing.py`.

## Bộ đọc chỉ dẫn (`b2_sua_doi/hieu_cau/`)

Tách chỉ dẫn, hiểu câu dẫn thành lệnh, đọc vị trí, áp lệnh vào cây Điều, đọc văn bản đổi ngày hiệu lực. Chỉ xử lý chữ.
`lenh_thay_the.yaml`: lệnh người viết sẵn cho chỗ máy hiểu sai.
