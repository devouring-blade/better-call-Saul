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

**Nạp văn bản: một lệnh cho mọi cổng** (`lawdata/cong/`). Văn bản phải khai báo trước một dòng trong `lawdata/nen/nguon.yaml`, lấy được chữ, và nạp theo thứ tự ngày hiệu lực.

| Cổng | Lệnh |
|---|---|
| Bộ luật gốc | `python -m lawdata.cong bo_luat --so-hieu 100/2015/QH13 [--xem-truoc]` · `--tat-ca` |
| Văn bản sửa đổi | `python -m lawdata.cong sua_doi --so-hieu 12/2017/QH14 [--xem-truoc] [--chi-tiet]` |
| Hướng dẫn (nghị quyết HĐTP, kể cả nghị quyết sửa nghị quyết) | `python -m lawdata.cong huong_dan --so-hieu 02/2018/NQ-HĐTP [--xem-truoc]` · `--tat-ca` |
| Văn bản hợp nhất (chấm kho) | `python -m lawdata.cong vbhn --so-hieu 135/VBHN-VPQH` · `--tat-ca` |
| Thứ tự nạp văn bản sửa đổi | `python -m lawdata.cong ds` |

**Các lệnh khác**

| Việc | Lệnh |
|---|---|
| Tạo bảng / xóa sạch | `python -m lawdata.nen.quan_tri tao_bang` · `reset --db thu --dong-y` (bắt buộc ghi rõ `--db`) · `trang_thai` |
| Sao lưu / khôi phục | `python -m lawdata.nen.sao_luu tao` · `ds` · `khoi_phuc --file ... --dong-y` (thư mục `sao_luu/`) |
| Duyệt | `python -m lawdata.duyet.duyet ds / xem --id N / duyet --id N --nguoi X / tu_choi ... / chi_dan ... / nhap_tay ... / tu_choi_chi_dan ...` |
| Xác nhận quyết định tự duyệt (chay_thu) | `python -m lawdata.duyet.xac_nhan ds / xac_nhan --id N / khong_dong_y --id N --ly-do ...` hoặc trang `/xac-nhan` |
| Rà soát hướng dẫn | `python -m lawdata.duyet.ra_soat_huong_dan` hoặc trang `/ra-soat-huong-dan` |
| Xem kết quả chấm VBHN | `python -m lawdata.kiem_chung.ra_soat [--chua]` hoặc trang `/benchmark` |
| Kiểm tra độ đầy đủ văn bản | `python -m lawdata.kiem_chung.do_day_du` (sổ tra tay: `lawdata/kiem_chung/kiem_tra_du.yaml`) |
| Chấm liên kết hướng dẫn → Điều | `python -m lawdata.kiem_chung.lien_ket [--mau]` hoặc trang `/lien-ket` |
| Sửa lỗi gõ trong file nguồn | `python -m lawdata.kiem_chung.sua_chinh_ta [--ghi \| --xem]` (sổ ghi: `lawdata/kiem_chung/da_sua_chinh_ta.yaml`) |
| Dựng lại kho, giữ kết quả đã duyệt | `python -m lawdata.dung_lai --dong-y` · sau khi duyệt đề xuất mới: `--tiep` (hoặc trang Tổng quan) |
| Truy vấn chuẩn | `python -m lawdata.truy_van.truy_van lay_dieu / lich_su / huong_dan / thay_doi_boi / sap_thay_doi` |
| Job hằng ngày | `python -m lawdata.truy_van.job_trang_thai [--ngay YYYY-MM-DD]` |
| Kiểm thử | `python -m pytest -q` |

(Viết tắt `python` = `.venv\Scripts\python.exe`.)

## Dữ liệu

`data_raw/` được khai báo trong `lawdata/nen/nguon.yaml`. Thêm văn bản mới = thêm một dòng vào `nguon.yaml`, rồi nạp qua đúng cổng; module chỉ xử lý văn bản có trong file này. `data_raw/_sao_luu_truoc_sua_chinh_ta/` giữ bản gốc của các file đã sửa lỗi gõ.

## Cấu trúc thư mục

Tầng 1 (`lawdata/`) chia theo câu hỏi mỗi phần trả lời. Thư mục ở hàng trên được dùng thư mục ở hàng dưới, không dùng ngược lại (`tests/test_phu_thuoc.py` kiểm tra). Mỗi thư mục có `README.md` riêng.

| Thư mục | Trả lời câu hỏi | Chứa |
|---|---|---|
| `lawdata/cong/` | Văn bản loại này vào kho thế nào? | 4 cổng nạp (`bo_luat`, `sua_doi`, `huong_dan`, `vbhn`) + `chung.py` (kiểm tra, lệnh nạp chung) |
| `lawdata/kiem_chung/` | Kho có đúng và đủ không? | Chấm VBHN, sổ kết luận, sửa lỗi gõ file nguồn, độ đầy đủ, chấm liên kết hướng dẫn |
| `lawdata/duyet/` | Ai đồng ý thay đổi này? | Đề xuất, duyệt / từ chối / nhập tay, lưu quyết định, xác nhận tự duyệt, rà soát hướng dẫn |
| `lawdata/ap_lenh/` | Câu dẫn nghĩa là gì, áp vào Điều ra sao? | Tách chỉ dẫn, đọc câu dẫn, ngày hiệu lực, áp lệnh lên cây Điều, lệnh thay thế |
| `lawdata/truy_van/` | Tầng 2 đọc kho bằng gì? | Hàm truy vấn chuẩn, job trạng thái hằng ngày |
| `lawdata/doc/` | Trong file viết gì? | Lấy chữ từ file, chuẩn hóa, cây Điều/khoản/điểm, cụm vị trí, bắt tham chiếu |
| `lawdata/nen/` | Chạy trên DB nào, hôm nay ngày mấy? | Kết nối DB, `nguon.yaml`, `schema.sql`, ngày giờ, quản trị bảng, sao lưu |
| `lawdata/dung_lai.py`, `chay_thu.py` | | Điều phối: nạp lại mọi cổng theo thứ tự |
| `retrieval/` | | Tầng 2: thí nghiệm truy xuất (BM25, embedding, kết hợp, chấm điểm) |
| `eval/` | | Bộ đánh giá; kết quả và vector đệm (không đưa lên git) |
| `web/` | | Giao diện web: `app.py`, `chung.py`, `trang/` (một file mỗi nhóm trang) |
| `tests/` | | Kiểm thử |
| `examples/` | | Lệnh nhập tay mẫu, câu truy vấn mẫu |
| `docs/` | | Báo cáo, hướng dẫn |
| `data_raw/` | | File gốc các văn bản |
