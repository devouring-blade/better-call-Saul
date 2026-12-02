# Hệ thống hỏi đáp luật có khả năng cập nhật theo thời gian — Module dữ liệu

Cài đặt *Đặc tả module dữ liệu nạp và cập nhật 4 bộ luật theo thời gian*: nạp BLHS, BLTTHS, BLDS, BLTTDS 2015; áp các văn bản sửa đổi thành phiên bản Điều có `valid_from / valid_to`; người duyệt duyệt từng đề xuất; đối chiếu kết quả với văn bản hợp nhất. Toàn bộ xử lý là code Python tất định, không dùng LLM.

- **Tự tay chạy từng bước:** [docs/HUONG_DAN.md](docs/HUONG_DAN.md)
- **Báo cáo (yêu cầu, thiết kế, kết quả benchmark):** [docs/Báo cáo hệ thống hỏi đáp luật theo thời gian.docx](docs/) · bản trực tuyến https://claude.ai/artifact/WbdSALJpnni9kDs3AD7yH5
- **Benchmark VBHN:** trang web → **Benchmark VBHN** (`/benchmark`): bấm *Đối chiếu* cho từng VBHN, mở từng Điều chưa khớp để xem bản kho và bản VBHN cạnh nhau

## Cài đặt nhanh

Cần Docker Desktop và Python 3.13 (môi trường `.venv` đã có sẵn; tạo lại bằng `uv venv .venv -p 3.13` rồi `uv pip install -p .venv/Scripts/python.exe -r requirements.txt`).

```powershell
docker compose up -d
```

```powershell
.venv\Scripts\python.exe -m lawdata.nen.quan_tri tao_bang
```

```powershell
.venv\Scripts\python.exe -m web.app
```

Trang web: http://127.0.0.1:8000 · Adminer: http://127.0.0.1:8081 (PostgreSQL, máy chủ `db`, user/pass `phapluat`).

## Hai cơ sở dữ liệu

| DB | Dùng để | Chọn bằng |
|---|---|---|
| `phapluat` (chính) | bạn tự nạp và duyệt | mặc định |
| `phapluat_test` (thử) | kiểm thử tích hợp tự động (tự duyệt) | thêm `--db thu` vào mọi lệnh |

```powershell
.venv\Scripts\python.exe -m lawdata.chay_thu
```

Lệnh trên reset DB thử rồi chạy toàn chuỗi: nạp 4 bộ luật → xử lý + tự duyệt 18 văn bản sửa đổi → nạp 26 nghị quyết HĐTP → đối chiếu 15 VBHN (khoảng 2 phút).

## Các lệnh

| Bước | Lệnh |
|---|---|
| Tạo bảng / xóa sạch | `python -m lawdata.nen.quan_tri tao_bang` · `reset --db thu --dong-y` (bắt buộc ghi rõ `--db`) · `trang_thai` |
| Sao lưu / khôi phục | `python -m lawdata.nen.sao_luu tao` · `ds` · `khoi_phuc --file ... --dong-y` (thư mục `sao_luu/`) |
| A. Nạp bộ luật gốc | `python -m lawdata.ingest.nap_bo_luat --so-hieu 100/2015/QH13 [--xem-truoc]` · `--tat-ca` |
| Thứ tự xử lý | `python -m lawdata.amendments.thu_tu` |
| B. Văn bản sửa đổi (B0–B8) | `python -m lawdata.amendments.xu_ly_sua_doi --so-hieu 12/2017/QH14 [--xem-truoc]` |
| Duyệt (B9–B10) | `python -m lawdata.amendments.duyet ds / xem --id N / duyet --id N --nguoi X / tu_choi ... / chi_dan ... / nhap_tay ... / tu_choi_chi_dan ...` |
| C. Nghị quyết HĐTP | `python -m lawdata.ingest.nap_hdtp --so-hieu 02/2018/NQ-HĐTP [--xem-truoc]` |
| E. Đối chiếu VBHN (benchmark) | `python -m lawdata.kiem_chung.doi_chieu_vbhn --so-hieu 135/VBHN-VPQH` · `--tat-ca`; xem: `python -m lawdata.kiem_chung.ra_soat [--chua]` hoặc trang `/benchmark` |
| Xác nhận quyết định tự duyệt (chay_thu) | `python -m lawdata.amendments.xac_nhan ds / xac_nhan --id N / khong_dong_y --id N --ly-do ...` hoặc trang `/xac-nhan` |
| Kiểm tra độ đầy đủ văn bản | `python -m lawdata.kiem_chung.do_day_du` (sổ tra tay: `lawdata/kiem_chung/kiem_tra_du.yaml`) |
| Chấm liên kết hướng dẫn → Điều | `python -m lawdata.kiem_chung.lien_ket [--mau]` hoặc trang `/lien-ket` |
| Dựng lại kho, giữ kết quả đã duyệt | `python -m lawdata.dung_lai --dong-y` · sau khi duyệt đề xuất mới: `--tiep` (hoặc trang Tổng quan) |
| Sửa lỗi gõ trong file nguồn | `python -m lawdata.kiem_chung.sua_chinh_ta [--ghi \| --xem]` (sổ ghi: `lawdata/kiem_chung/da_sua_chinh_ta.yaml`) |
| Truy vấn chuẩn | `python -m lawdata.truy_van.truy_van lay_dieu / lich_su / huong_dan / thay_doi_boi / sap_thay_doi` |
| Job hằng ngày | `python -m lawdata.truy_van.job_trang_thai [--ngay YYYY-MM-DD]` |
| Kiểm thử | `python -m pytest -q` |

(Viết tắt `python` = `.venv\Scripts\python.exe`.)

## Dữ liệu

`data_raw/` được khai báo trong `lawdata/nen/nguon.yaml`. Thêm văn bản mới = thêm một dòng vào `nguon.yaml`; module chỉ xử lý văn bản có trong file này. `data_raw/_sao_luu_truoc_sua_chinh_ta/` giữ bản gốc của các file đã sửa lỗi gõ.

## Cấu trúc thư mục

| Thư mục | Chứa gì |
|---|---|
| `lawdata/` | Module dữ liệu (tầng 1): cấu hình, kết nối DB, `schema.sql`, `nguon.yaml`, quản trị, chạy thử |
| `lawdata/parsing/` | Đọc file, chuẩn hóa, cây Điều, cụm vị trí, bộ bắt tham chiếu |
| `lawdata/ingest/` | Pipeline A (bộ luật gốc), C (nghị quyết HĐTP) |
| `lawdata/amendments/` | Pipeline B: luật sửa đổi, đề xuất, duyệt |
| `lawdata/benchmark/` | Pipeline E: đối chiếu VBHN, sổ kết luận, sửa lỗi gõ file nguồn |
| `lawdata/query/` | Truy vấn chuẩn cho tầng 2, job hằng ngày |
| `retrieval/` | Tầng 2: thí nghiệm truy xuất (BM25, embedding, kết hợp, chấm điểm) |
| `eval/` | Bộ đánh giá; kết quả và vector đệm (không đưa lên git) |
| `web/` | Giao diện web |
| `tests/` | Kiểm thử |
| `examples/` | Lệnh nhập tay mẫu, câu truy vấn mẫu |
| `docs/` | Báo cáo, hướng dẫn |
| `data_raw/` | File gốc các văn bản |
