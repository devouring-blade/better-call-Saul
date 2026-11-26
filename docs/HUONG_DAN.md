# Hướng dẫn tự tay chạy module dữ liệu — từng bước

Mục tiêu: bạn tự nạp dữ liệu vào **DB chính** (`phapluat`), nhìn thấy dữ liệu được tách, sửa, thêm mới như thế nào, và duyệt từng đề xuất. Kết quả phải giống hệt lần chạy thử tự động trên **DB thử** (`phapluat_test`) — đó cũng là cách kiểm chứng tính tất định.

Mọi lệnh chạy trong PowerShell tại thư mục dự án `E:\Work_Space\better-call-Saul`. Viết tắt `py` = `.venv\Scripts\python.exe`.

---

## Bước 0. Khởi động

```powershell
docker compose up -d
```

- Postgres chạy ở cổng **5433**, có 2 DB: `phapluat` (chính, bạn tự làm) và `phapluat_test` (thử, tôi đã chạy sẵn kết quả).
- **Adminer** (xem bảng trên trình duyệt): http://127.0.0.1:8081 — Hệ quản trị *PostgreSQL*, Máy chủ `db`, Tên `phapluat`, Mật khẩu `phapluat`, CSDL `phapluat`. SQL mẫu: `vi_du/truy_van_adminer.sql`.

Mở trang web duyệt (để riêng một cửa sổ PowerShell):

```powershell
.venv\Scripts\python.exe -m web.app
```

Trang web: http://127.0.0.1:8000. Muốn xem DB thử: thêm `--db thu`. Mọi nút trên web gọi đúng các lệnh dòng lệnh dưới đây — bạn chọn cách nào cũng được.

## Bước 1. Tạo bảng (DDL mục 2 của đặc tả)

```powershell
.venv\Scripts\python.exe -m lawdata.quan_tri tao_bang
```

**Xem:** Adminer → 10 bảng trống: `bo_luat, dieu_luat, van_ban_sua_doi, nghi_quyet_hdtp, huong_dan, an_le, van_ban_hop_nhat, chi_dan, de_xuat, su_kien`.

## Bước 2. Nạp bộ luật gốc (pipeline A)

Xem trước (chỉ tách và in, không ghi):

```powershell
.venv\Scripts\python.exe -m lawdata.ingest.nap_bo_luat --so-hieu 100/2015/QH13 --xem-truoc --so-mau 3
```

Bạn sẽ thấy: 426 Điều, mỗi Điều được dựng thành cây (khoản, điểm), vị trí Phần/Chương/Mục, và `noi_dung` sẽ lưu (bản tuần tự hóa lại từ cây). Nạp thật:

```powershell
.venv\Scripts\python.exe -m lawdata.ingest.nap_bo_luat --so-hieu 100/2015/QH13
```

**Xem:** bảng `dieu_luat` có 426 dòng, `loai = goc`, `valid_from = 2018-01-01`, `valid_to` rỗng, `nguon_thay_doi = [{loai_lenh: ban_goc}]`; bảng `su_kien` có 426 dòng `them_phien_ban`. Chạy lại lệnh trên → bị chặn `A04_DA_NAP` (chống nạp trùng).

Nạp nốt 3 bộ luật còn lại (cần cho chuỗi BLTTHS/BLTTDS):

```powershell
.venv\Scripts\python.exe -m lawdata.ingest.nap_bo_luat --tat-ca
```

(Bộ đã nạp sẽ báo A04, bộ chưa nạp được nạp.)

## Bước 3. Xem thứ tự phải xử lý văn bản sửa đổi

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.thu_tu
```

18 văn bản xếp theo ngày hiệu lực sớm nhất. Văn bản sau chỉ chạy được khi mọi văn bản trước **cùng bộ luật đích** đã `da_xu_ly` (bước B0). Ví dụ Luật 59/2024 sửa cả BLHS và BLTTHS nên phải chờ cả chuỗi BLTTHS (02/2021, 34/2024, 99/2025), mà 34/2024 lại sửa BLTTDS nên kéo theo cả chuỗi BLTTDS.

## Bước 4. Xử lý văn bản sửa đổi đầu tiên: Luật 12/2017/QH14 (pipeline B)

Xem trước — thấy từng chỉ dẫn được tách, mẫu câu khớp, và lệnh sinh ra:

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.xu_ly_sua_doi --so-hieu 12/2017/QH14 --xem-truoc
```

Xử lý thật (B1–B8: ghi `van_ban_sua_doi`, 246 dòng `chi_dan`, sinh 204 `de_xuat`):

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.xu_ly_sua_doi --so-hieu 12/2017/QH14
```

**Xem trong Adminer:**
- `chi_dan`: mỗi khoản/điểm sửa đổi là một dòng; `cau_dan` nguyên văn, `noi_dung_trich` (nội dung trong ngoặc kép), `lenh` (JSON), `trang_thai = da_nhan_dien`; chỉ dẫn cha (`la_cha = true`) chỉ cung cấp Điều cho chỉ dẫn con.
- `de_xuat`: mỗi Điều một đề xuất `cho_duyet`, có `noi_dung_cu` / `noi_dung_de_xuat`, `cac_lenh` (căn cứ), `hash_phien_ban_hien_tai`.
- `dieu_luat` **chưa đổi gì** — tầng 1 chỉ đổi sau khi duyệt.

## Bước 5. Duyệt (B9, B10)

**Trên web** (dễ nhìn nhất): http://127.0.0.1:8000/hang-cho?nguon=12/2017/QH14 → mở một đề xuất → diff hai cột (đỏ: bị bỏ, xanh: thêm) + nguyên văn câu dẫn làm căn cứ → nhập tên → **Duyệt & sang đề xuất kế tiếp**. Đề xuất nên thử xem trước khi duyệt:
- **Điều 29**: chèn “Trước khi hành vi phạm tội bị phát giác,” vào đầu điểm c khoản 2 (chữ “Người” tự viết thường thành “người”), thay + chèn cụm từ ở khoản 3.
- **Điều 217a**: Điều mới (không có bản gốc).
- **Điều 292**: bãi bỏ cả Điều.
- **Điều 426**: thay “ngày 01 tháng 7 năm 2016” → “ngày 01 tháng 01 năm 2018”.

**Hoặc dòng lệnh:**

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.duyet ds --so-hieu-nguon 12/2017/QH14
```

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.duyet xem --id 6
```

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.duyet duyet --id 6 --nguoi kien
```

Từ chối thì bắt buộc nhập lý do: `... duyet tu_choi --id 6 --nguoi kien --ly-do "..."`.

**Xem sau khi duyệt một đề xuất** (ví dụ Điều 29):
- `dieu_luat` của Điều 29 giờ có **2 dòng**: bản gốc bị đóng (`valid_to = 2018-01-01`, `lenh_ket_thuc` = lệnh của 12/2017) và bản mới (`loai = sua_doi`, `valid_from = 2018-01-01`, `nguon_thay_doi` = các lệnh). Bản gốc có khoảng `[2018-01-01, 2018-01-01)` — **khoảng rỗng** vì luật sửa đổi có hiệu lực cùng ngày với bộ luật (đúng ví dụ 6.5 của báo cáo thiết kế).
- `su_kien`: thêm 1 `doi_hieu_luc` (bản cũ) + 1 `them_phien_ban` (bản mới).
- Web → **Tra cứu Điều** → Điều 29: dòng thời gian 2 phiên bản, diff giữa chúng, trích dẫn tự ghép.

Duyệt hết 204 đề xuất (bằng web hoặc lặp lệnh `duyet`). Khi mọi chỉ dẫn đã `da_ap_dung`/`tu_choi`, văn bản tự chuyển `da_xu_ly` (B10) và văn bản kế tiếp mới chạy được.

> Duyệt hàng loạt (chỉ nên dùng khi đã xem kỹ): `... duyet duyet_tat_ca --so-hieu-nguon 12/2017/QH14 --nguoi kien`

## Bước 6. Câu dẫn parser không hiểu → nhập tay

Luật 59/2020/QH14 có một câu thay cụm từ “doanh nghiệp nhà nước” ở **7 luật khác nhau trong một câu**; chỉ một phần thuộc BLTTDS. Parser dừng lại với `khong_nhan_dien` (đúng thiết kế: không đoán). Khi tới lượt văn bản này:

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.xu_ly_sua_doi --so-hieu 59/2020/QH14
```

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.duyet chi_dan --so-hieu-nguon 59/2020/QH14
```

Nhập tay bằng **web** (trang Chỉ dẫn → nút *Nhập tay*: chọn loại lệnh `thay_cum_tu`, đích `điểm b khoản 2 Điều 74`, cụm từ cũ/mới) hoặc bằng file mẫu có sẵn:

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.duyet nhap_tay --chi-dan <id> --lenh-file examples/nhap_tay/59-2020-QH14__khoan-3-dieu-217.json --nguoi kien
```

Đề xuất sinh ra có cảnh báo `W01_NHAP_TAY`; duyệt như bước 5.

## Bước 7. Đi hết chuỗi

Lặp bước 4–6 theo thứ tự của `lawdata.amendments.thu_tu` (18 văn bản). Các ca đáng xem:
- **86/2025/QH15**: bổ sung Điều 256a vào sau Điều 256; Điều 63 bị 2 chỉ dẫn con sửa → gộp thành 1 phiên bản; điều khoản chuyển tiếp (Điều 4) gắn vào mọi phiên bản mới.
- **59/2024/QH15**: “Bãi bỏ chương XII” → 18 đề xuất bãi bỏ Điều 90–107 (chương được mở rộng thành từng Điều).
- **99/2025/QH15**: cụm từ khớp nhờ bỏ qua hoa/thường (“Trung ương” ↔ “trung ương”) → cảnh báo `W05`; vị trí cấp “đoạn” (“đoạn 1 khoản 2 Điều 147”).
- Thử **tra cứu theo ngày**: Điều 256a tại 15/3/2025 → “chưa từng tồn tại”; tại hôm nay → có. Điều 292 → “bãi bỏ từ 01/01/2018”.

```powershell
.venv\Scripts\python.exe -m lawdata.query.truy_van lay_dieu --so-hieu 100/2015/QH13 --dieu 63 --ngay 2025-03-15
```

```powershell
.venv\Scripts\python.exe -m lawdata.query.truy_van lich_su --so-hieu 100/2015/QH13 --dieu 63
```

## Bước 8. Đối chiếu văn bản hợp nhất (pipeline E)

Sau khi mọi văn bản trong danh sách hợp nhất của một VBHN đã `da_xu_ly`:

```powershell
.venv\Scripts\python.exe -m lawdata.benchmark.doi_chieu_vbhn --so-hieu 135/VBHN-VPQH
```

Hoặc trên web → **Benchmark VBHN** → bấm **Đối chiếu** ở dòng VBHN đó. Kết quả lưu vào DB (`van_ban_hop_nhat.ket_qua`). Bấm số VBHN để xem danh sách "Điều X" chưa khớp; mở từng Điều thấy bản kho và bản VBHN cạnh nhau, chỗ khác được tô màu, và ghi kết luận (lưu ở `lawdata/benchmark/doi_chieu_da_xem.yaml`). Khớp nội dung = khớp nguyên văn + chỉ khác cách viết + cùng bãi bỏ.

## Bước 9. Nghị quyết HĐTP (pipeline C)

```powershell
.venv\Scripts\python.exe -m lawdata.ingest.nap_hdtp --so-hieu 02/2018/NQ-HĐTP --xem-truoc
```

```powershell
.venv\Scripts\python.exe -m lawdata.ingest.nap_hdtp --so-hieu 02/2018/NQ-HĐTP
```

Mỗi Điều của nghị quyết thành một đề xuất `bang_dich = huong_dan` kèm `huong_dan_cho` (Điều luật được hướng dẫn) → duyệt như bước 5 → bảng `huong_dan`. Tra cứu Điều 65 BLHS trên web sẽ hiện các Điều hướng dẫn án treo.

**Nghị quyết sửa nghị quyết** (NQ 01/2022 và NQ 02/2025 sửa NQ 02/2018 về án treo, 04/2016, 03/2024): sau khi các
nghị quyết bị sửa đã nạp và duyệt xong, xử lý như văn bản sửa đổi (bước 4), kết quả ghi vào bảng `huong_dan`:

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.xu_ly_sua_doi --so-hieu 01/2022/NQ-HĐTP
```

Chỉ dẫn chỉ sửa biểu mẫu kèm theo được từ chối sẵn (biểu mẫu không lưu trong hệ thống). Trên web: Tổng quan → *Bước 3b*.

**Rà soát hướng dẫn.** Hướng dẫn không tự hết hiệu lực khi Điều luật bị sửa, nên hệ thống gắn cờ *cần rà soát* cho
Điều hướng dẫn nào có Điều luật được trỏ tới mang phiên bản sửa đổi bắt đầu sau ngày hướng dẫn có hiệu lực. Xem danh sách,
so bản Điều luật trước/sau lần sửa và bấm *Đã rà soát* ở trang **Rà soát hướng dẫn** (menu trên cùng), hoặc liệt kê bằng:

```powershell
.venv\Scripts\python.exe -m lawdata.amendments.ra_soat_huong_dan
```

## Bước 10. Job hằng ngày

```powershell
.venv\Scripts\python.exe -m lawdata.query.job_trang_thai
```

Tính lại `trang_thai` từ `valid_from/valid_to` và ghi `su_kien(doi_hieu_luc)` cho dòng đổi. Thử giả lập: `--ngay 2028-01-01`.

---

## Lệnh thay thế cho câu dẫn hiểu được nhiều cách

Khi một câu dẫn máy hiểu đúng câu chữ nhưng người quản trị chọn một cách hiểu khác (ví dụ BLTTHS Điều 496 theo
Luật 103/2025: áp theo cách hiểu của văn bản hợp nhất), khai báo lệnh thay thế kèm căn cứ trong
`lawdata/amendments/lenh_thay_the.yaml`. Pipeline B dùng lệnh đó thay cho lệnh máy hiểu (chỉ dẫn ghi là nhập tay,
đề xuất có cảnh báo W01), chỉ khi nguyên văn câu dẫn trong văn bản vẫn đúng như đã khai báo. Sau khi thêm, dựng lại kho
(mục dưới) để đề xuất mới vào hàng chờ.

## Dựng lại kho mà không phải duyệt lại (sau khi sửa code hoặc sửa file nguồn)

```powershell
.venv\Scripts\python.exe -m lawdata.dung_lai --dong-y
```

Lệnh này lưu mọi quyết định duyệt (bảng `duyet_da_luu`), xóa tầng 1, rồi nạp và xử lý lại toàn bộ. Đề xuất nào có nội dung
y hệt lần trước thì tự áp lại đúng quyết định cũ, giữ người duyệt và ngày duyệt; lệnh nhập tay và chỉ dẫn bị từ chối cũng
được áp lại nếu câu dẫn không đổi. Chỉ đề xuất có nội dung khác mới vào **Hàng chờ duyệt**. Duyệt xong thì chạy tiếp:

```powershell
.venv\Scripts\python.exe -m lawdata.dung_lai --tiep
```

Làm được ngay trên web: trang **Tổng quan** → mục *Dựng lại kho*. Mất khoảng 3 phút.

## Làm lại từ đầu

```powershell
.venv\Scripts\python.exe -m lawdata.quan_tri reset --dong-y
```

Xóa sạch DB chính và tạo lại bảng trống. (Thêm `--db thu` để reset DB thử.)

## So kết quả của bạn với lần chạy thử tự động

Lần chạy thử của tôi (tự duyệt hết, chỉ trên DB thử) tái tạo được bất cứ lúc nào:

```powershell
.venv\Scripts\python.exe -m lawdata.chay_thu
```

Sau khi bạn tự làm xong trên DB chính, số dòng từng bảng và hash phiên bản phải trùng với DB thử (trừ cột `nguoi_duyet`, `ngay_duyet`). Kiểm tra nhanh:

```powershell
.venv\Scripts\python.exe -m lawdata.quan_tri trang_thai
```

```powershell
.venv\Scripts\python.exe -m lawdata.quan_tri --db thu trang_thai
```

## Kiểm thử đơn vị

```powershell
.venv\Scripts\python.exe -m pytest -q
```

61 ca: T1–T12 của đặc tả + các mẫu mở rộng + áp lệnh (mỗi loại lệnh một ca đúng và ca lỗi) + cây Điều ổn định trên toàn bộ 4 bộ luật + 5 bài kiểm soát lỗi + benchmark toàn bộ 15 VBHN trên DB thử (cần chạy `lawdata.chay_thu` trước; mất vài phút).
