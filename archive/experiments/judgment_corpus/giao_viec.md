# Giao việc: tải 1.000 bản án hình sự + 1.000 bản án dân sự có lớp chữ

Dự án E:/Work_Space/better-call-Saul, Python trong .venv (đã có pymupdf). Script đã viết và thử xong:
`retrieval/judgment_corpus/download.py` (đọc docstring đầu file). Không sửa script trừ khi lỗi; không sửa gì ngoài thư mục
`retrieval/judgment_corpus/`. Không commit.

## Mục tiêu
Mỗi loại ≥ 1.000 bản án **có lớp chữ** (co_chu = true). Tỉ lệ có chữ khoảng 50%, nên cần lướt ~100 trang danh sách
(20 mục/trang) mỗi loại. Chia 4 tiến trình song song, mỗi tiến trình 30 trang, tổng 120 trang/loại (~1.200 có chữ, dư để bù).

## Lệnh (chạy nền, 8 tiến trình cùng lúc, mỗi lệnh ~10 phút)
Hình sự (mã 50):
```
.venv/Scripts/python.exe -m retrieval.judgment_corpus.download --loai 50 --tu 1   --den 30
.venv/Scripts/python.exe -m retrieval.judgment_corpus.download --loai 50 --tu 31  --den 60
.venv/Scripts/python.exe -m retrieval.judgment_corpus.download --loai 50 --tu 61  --den 90
.venv/Scripts/python.exe -m retrieval.judgment_corpus.download --loai 50 --tu 91  --den 120
```
Dân sự (mã 0): bốn lệnh y hệt, thay `--loai 0`.

Mặc định 3 luồng tải PDF/tiến trình và nghỉ 1 giây giữa hai trang: giữ nguyên, không tăng, đây là máy chủ công của Tòa án.
Trang 1–2 hình sự đã tải trước (index_hinh_su_1-2.jsonl); tiến trình 1–30 sẽ tự bỏ qua 40 id đó.

## Đầu ra
- PDF: `retrieval/judgment_corpus/raw/hinh_su/<id>.pdf`, `raw/dan_su/<id>.pdf` (chỉ file có chữ).
- Index: `raw/index_<loai>_<tu>-<den>.jsonl`, mỗi dòng một mục đã gặp (kể cả không có chữ).

## Kiểm tra khi xong
1. Số file PDF mỗi thư mục ≥ 1.000. Nếu thiếu, chạy thêm khoảng trang tiếp theo (121–150, ...) cho loại thiếu.
2. Không id trùng giữa các index; số dòng index = số id duy nhất.
3. Mở ngẫu nhiên 5 PDF mỗi loại bằng pymupdf: text có đủ "NỘI DUNG VỤ ÁN" (hoặc "NỘI DUNG VỤ VIỆC"), "NHẬN ĐỊNH CỦA TÒA ÁN", "QUYẾT ĐỊNH".
   Ghi lại tiêu đề đúng của bản án dân sự nếu khác hình sự.
4. Nếu một tiến trình chết giữa chừng (lỗi mạng), chạy lại đúng lệnh đó; nó bỏ qua id đã có.

## Báo cáo về (ngắn)
Bảng: loại | số mục đã lướt | số có chữ | số không chữ | dung lượng. Kết quả kiểm tra mục 3 (tỉ lệ tách được 3 phần,
tiêu đề phần của án dân sự). Lỗi gặp phải nếu có.
