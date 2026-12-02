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
.venv\Scripts\python.exe -m lawdata.kho.quan_tri tao_bang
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

Lệnh trên reset DB thử rồi chạy toàn chuỗi: nạp 4 bộ luật → xử lý + tự duyệt 19 văn bản sửa đổi → nạp 26 nghị quyết HĐTP → đối chiếu 15 VBHN (khoảng 2 phút).

## Các lệnh

**Cổng nạp** (`lawdata/nap/`): chọn cổng rồi đưa file vào, không phải khai báo gì. Máy tự đọc số hiệu, ngày, văn bản bị sửa, rồi cất file vào thư mục của cổng. Trên web: trang **Nạp văn bản**: chọn cổng, chọn file, máy hiện luôn Điều nào đổi và từ ngày nào, bấm **Đồng ý tất cả**.

| Cổng | Đưa file mới vào | File nằm ở |
|---|---|---|
| Bộ luật gốc | `python -m lawdata.nap bo_luat --file <file>` | `data_raw/bo_luat/` |
| Văn bản sửa đổi | `python -m lawdata.nap sua_doi --file <file>` | `data_raw/sua_doi/` |
| Hướng dẫn (nghị quyết HĐTP) | `python -m lawdata.nap huong_dan --file <file>` | `data_raw/huong_dan/` |
| Văn bản hợp nhất | `python -m lawdata.nap vbhn --file <file>` | `data_raw/vbhn/<bộ luật>/` |

**Bốn việc một văn bản có thể làm với kho:**

| Văn bản viết | Kho làm |
|---|---|
| Sửa đổi Điều X | Bản cũ của Điều X đóng lại, bản mới mở ra từ ngày hiệu lực |
| Bổ sung Điều Xa | Thêm Điều Xa từ ngày hiệu lực |
| Bãi bỏ Điều X | Điều X đóng lại từ ngày hiệu lực |
| Bộ luật mới, bộ luật cũ hết hiệu lực (cổng `bo_luat`) | Mọi Điều của bộ luật cũ đóng lại, mọi Điều của bộ luật mới mở ra cùng ngày |

Bản cũ không bị xóa nên hỏi ngày nào ra bản của ngày đó: `python -m lawdata.kho.truy_van lay_dieu --so-hieu BLTTHS --dieu 3 --ngay 2027-03-01`.

Thêm `--xem-truoc` để chỉ xem, không ghi kho. Hai văn bản hợp nhất trùng số (số đánh lại mỗi năm) thì ghi thêm `--so-hieu "24/VBHN-VPQH (2022)"`.

**Nạp văn bản đã nằm trong cổng** (văn bản sửa đổi: theo thứ tự ngày hiệu lực):

| Cổng | Lệnh |
|---|---|
| Bộ luật gốc | `python -m lawdata.nap bo_luat --so-hieu 100/2015/QH13 [--xem-truoc]` · `--tat-ca` |
| Văn bản sửa đổi | `python -m lawdata.nap sua_doi --so-hieu 12/2017/QH14 [--xem-truoc] [--chi-tiet]` |
| Hướng dẫn (nghị quyết HĐTP, kể cả nghị quyết sửa nghị quyết) | `python -m lawdata.nap huong_dan --so-hieu 02/2018/NQ-HĐTP [--xem-truoc]` · `--tat-ca` |
| Văn bản hợp nhất (chấm kho) | `python -m lawdata.nap vbhn --so-hieu 135/VBHN-VPQH` · `--tat-ca` |
| Thứ tự nạp văn bản sửa đổi | `python -m lawdata.nap ds` |

**Các lệnh khác**

| Việc | Lệnh |
|---|---|
| Tạo bảng / xóa sạch | `python -m lawdata.kho.quan_tri tao_bang` · `reset --db thu --dong-y` (bắt buộc ghi rõ `--db`) · `trang_thai` |
| Sao lưu / khôi phục | `python -m lawdata.kho.sao_luu tao` · `ds` · `khoi_phuc --file ... --dong-y` (thư mục `sao_luu/`) |
| Duyệt | `python -m lawdata.duyet.duyet ds / xem --id N / duyet --id N --nguoi X / tu_choi ... / chi_dan ... / nhap_tay ... / tu_choi_chi_dan ...` |
| Xác nhận quyết định tự duyệt (chay_thu) | `python -m lawdata.duyet.xac_nhan ds / xac_nhan --id N / khong_dong_y --id N --ly-do ...` hoặc trang `/xac-nhan` |
| Rà soát hướng dẫn | `python -m lawdata.duyet.ra_soat_huong_dan` hoặc trang `/ra-soat-huong-dan` |
| Xem kết quả chấm VBHN | `python -m lawdata.kiem_chung.ra_soat [--chua]` hoặc trang `/benchmark` |
| Kiểm tra độ đầy đủ văn bản | `python -m lawdata.kiem_chung.do_day_du` (sổ tra tay: `lawdata/kiem_chung/kiem_tra_du.yaml`) |
| Chấm liên kết hướng dẫn → Điều | `python -m lawdata.kiem_chung.lien_ket [--mau]` hoặc trang `/lien-ket` |
| Sửa lỗi gõ trong file nguồn | `python -m lawdata.kiem_chung.sua_chinh_ta [--ghi \| --xem]` (sổ ghi: `lawdata/kiem_chung/da_sua_chinh_ta.yaml`) |
| Dựng lại kho, giữ kết quả đã duyệt | `python -m lawdata.dung_lai --dong-y` · sau khi duyệt đề xuất mới: `--tiep` (hoặc trang Nâng cao) |
| Truy vấn chuẩn | `python -m lawdata.kho.truy_van lay_dieu / lich_su / huong_dan / thay_doi_boi / sap_thay_doi` |
| Job hằng ngày | `python -m lawdata.kho.job_trang_thai [--ngay YYYY-MM-DD]` |
| Kiểm thử | `python -m pytest -q` |

(Viết tắt `python` = `.venv\Scripts\python.exe`.)

## Dữ liệu

Trong `data_raw/`: `bo_luat/`, `sua_doi/`, `huong_dan/`, `vbhn/` là 4 cổng (hệ thống chỉ xử lý văn bản trong đó); `an_le/`, `hoi_dap/` dành cho tầng 2 (hệ thống tầng 1 không đọc).

## Cấu trúc thư mục

```
data_raw/      File gốc các văn bản luật
lawdata/       TẦNG 1: dựng kho luật theo thời gian
retrieval/     TẦNG 2: thí nghiệm tìm kiếm (retrieval/eval/ = bộ câu hỏi đánh giá)
web/           Trang web duyệt và tra cứu
tests/         Kiểm thử
docs/          Hướng dẫn, báo cáo
sao_luu/       Bản sao lưu DB (không đưa lên git)
```

**Tầng 1 đi theo một dòng:** file gốc → `doc` (hiểu chữ) → `nap` (tạo đề xuất) → `duyet` (người đồng ý) → `kho` (DB) → `kiem_chung` (chấm lại).

| Thư mục | Làm gì | File |
|---|---|---|
| `lawdata/doc/` | Hiểu chữ trong văn bản, không đụng DB | `doc_file` lấy chữ từ Word · `chuan_hoa` chuẩn hóa dòng · `cay_dieu` dựng cây Điều/khoản/điểm · `vi_tri` đọc "điểm a khoản 2 Điều 51" · `tham_chieu` bắt tham chiếu · `tach_chi_dan` tách chỉ dẫn sửa đổi · `cau_dan` câu dẫn → lệnh · `hieu_luc` ngày hiệu lực · `ten_bo_luat` tên bộ luật → số hiệu (bộ luật cũ và mới cùng tên) · `ap_vao_cay` áp lệnh lên cây Điều · `lenh_thay_the.yaml` lệnh người quản trị chọn thay máy |
| `lawdata/nap/` | Nạp từng loại văn bản | `bo_luat` · `sua_doi` · `huong_dan` · `llm_doc` LLM đọc hộ câu code không hiểu (khóa trong `.env`) · `chung` (nhận file, kiểm tra, gọi đúng cổng; cổng `vbhn` gọi `kiem_chung/doi_chieu_vbhn`) |
| `lawdata/duyet/` | Người duyệt thay đổi | `de_xuat` tạo đề xuất · `duyet` duyệt / từ chối / nhập tay · `xac_nhan` xác nhận quyết định tự duyệt · `luu_quyet_dinh` giữ quyết định để dựng lại · `ra_soat_huong_dan` gắn cờ hướng dẫn cần xem lại · `nhap_tay_*.json` lệnh nhập tay sẵn |
| `lawdata/kho/` | DB và đọc DB | `config` danh sách văn bản trong các cổng · `db` kết nối · `schema.sql` bảng · `quan_tri` tạo / xóa bảng · `sao_luu` · `thoi_gian` · `truy_van` hàm đọc cho tầng 2 và web · `job_trang_thai` cập nhật trạng thái hằng ngày · `tao_db_thu.sql` (Docker dùng) |
| `lawdata/kiem_chung/` | Kho có đúng, đủ không | `doi_chieu_vbhn` chấm theo VBHN · `ra_soat` xem kết quả chấm · `do_day_du` dò văn bản sót · `lien_ket` chấm liên kết hướng dẫn · `sua_chinh_ta` sửa lỗi gõ file nguồn · 4 file `.yaml` là sổ người ghi kết luận |
| `lawdata/dung_lai.py` | Dựng lại kho, giữ kết quả đã duyệt | |
| `lawdata/chay_thu.py` | Chạy cả chuỗi trên DB thử | |

Thứ tự phụ thuộc: `nap` → `kiem_chung` → `duyet` → `doc` → `kho`; không import ngược (`tests/test_phu_thuoc.py` kiểm tra).

Trang web: `web/app.py` khởi động, `web/chung.py` phần dùng chung, mỗi nhóm trang một file (`tong_quan`, `duyet`, `kiem_chung`, `tra_cuu`), `web/van_ban_goc.py` hiện file Word gốc.
