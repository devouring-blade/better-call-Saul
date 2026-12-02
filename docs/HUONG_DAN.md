# Hướng dẫn tự tay chạy module dữ liệu — từng bước

Mục tiêu: bạn tự nạp dữ liệu vào **DB chính** (`phapluat`), nhìn thấy dữ liệu được tách, sửa, thêm mới như thế nào, và duyệt từng đề xuất. Kết quả phải giống hệt lần chạy thử tự động trên **DB thử** (`phapluat_test`) — đó cũng là cách kiểm chứng tính tất định.

Mọi lệnh chạy trong PowerShell tại thư mục dự án `E:\Work_Space\better-call-Saul`. Viết tắt `py` = `.venv\Scripts\python.exe`.

**Các cổng nạp.** Mọi văn bản vào kho qua một lệnh, mỗi loại văn bản một cổng (`lawdata/nap/`). Văn bản mới thì đưa
thẳng file vào, không phải khai báo: `py -m lawdata.nap <cổng> --file <file>` (hoặc trang web **Nạp văn bản**). Máy tự đọc
số hiệu, ngày, văn bản bị sửa và cất file vào thư mục của cổng trong `data_raw/`. Văn bản đã nằm trong cổng thì gọi bằng số hiệu:

| Loại văn bản | Lệnh |
|---|---|
| Bộ luật gốc | `py -m lawdata.nap bo_luat --so-hieu <số hiệu>` |
| Luật sửa đổi, luật khác sửa kèm | `py -m lawdata.nap sua_doi --so-hieu <số hiệu>` |
| Nghị quyết HĐTP (mới, hoặc sửa nghị quyết đã nạp) | `py -m lawdata.nap huong_dan --so-hieu <số hiệu>` |
| Văn bản hợp nhất | `py -m lawdata.nap vbhn --so-hieu <số hiệu>` |

Thêm `--xem-truoc` để chỉ đọc và in, không ghi. Cổng từ chối văn bản đưa nhầm cổng
và file không lấy được chữ. Văn bản sửa đổi phải nạp theo thứ tự ngày hiệu lực
(`py -m lawdata.nap ds` liệt kê thứ tự). Các bước dưới đây dùng đúng các lệnh này.

---

## Bước 0. Khởi động

```powershell
docker compose up -d
```

- Postgres chạy ở cổng **5433**, có 2 DB: `phapluat` (chính, bạn tự làm) và `phapluat_test` (thử, tôi đã chạy sẵn kết quả).
- **Adminer** (xem bảng trên trình duyệt): http://127.0.0.1:8081 — Hệ quản trị *PostgreSQL*, Máy chủ `db`, Tên `phapluat`, Mật khẩu `phapluat`, CSDL `phapluat`.

Mở trang web duyệt (để riêng một cửa sổ PowerShell):

```powershell
.venv\Scripts\python.exe -m web.app
```

Trang web: http://127.0.0.1:8000. Muốn xem DB thử: thêm `--db thu`. Cách nhanh nhất: trang **Nạp văn bản** → chọn cổng, chọn file → xem Điều nào đổi → **Đồng ý tất cả**. Các bước dưới đây là cách làm từng lệnh, kết quả như nhau.

## Bước 1. Tạo bảng (DDL mục 2 của đặc tả)

```powershell
.venv\Scripts\python.exe -m lawdata.kho.quan_tri tao_bang
```

**Xem:** Adminer → 10 bảng trống: `bo_luat, dieu_luat, van_ban_sua_doi, nghi_quyet_hdtp, huong_dan, an_le, van_ban_hop_nhat, chi_dan, de_xuat, su_kien`.

## Bước 2. Nạp bộ luật gốc (pipeline A)

Xem trước (chỉ tách và in, không ghi):

```powershell
.venv\Scripts\python.exe -m lawdata.nap bo_luat --so-hieu 100/2015/QH13 --xem-truoc --so-mau 3
```

Bạn sẽ thấy: 426 Điều, mỗi Điều được dựng thành cây (khoản, điểm), vị trí Phần/Chương/Mục, và `noi_dung` sẽ lưu (bản tuần tự hóa lại từ cây). Nạp thật:

```powershell
.venv\Scripts\python.exe -m lawdata.nap bo_luat --so-hieu 100/2015/QH13
```

**Xem:** bảng `dieu_luat` có 426 dòng, `loai = goc`, `valid_from = 2018-01-01`, `valid_to` rỗng, `nguon_thay_doi = [{loai_lenh: ban_goc}]`; bảng `su_kien` có 426 dòng `them_phien_ban`. Chạy lại lệnh trên → bị chặn `A04_DA_NAP` (chống nạp trùng).

Nạp nốt 3 bộ luật còn lại (cần cho chuỗi BLTTHS/BLTTDS):

```powershell
.venv\Scripts\python.exe -m lawdata.nap bo_luat --tat-ca
```

(Bộ đã nạp sẽ báo A04, bộ chưa nạp được nạp.)

## Bước 3. Xem thứ tự phải xử lý văn bản sửa đổi

```powershell
.venv\Scripts\python.exe -m lawdata.nap ds
```

19 văn bản xếp theo ngày hiệu lực sớm nhất. Văn bản sau chỉ chạy được khi mọi văn bản trước **cùng bộ luật đích** đã `da_xu_ly` (bước B0). Ví dụ Luật 59/2024 sửa cả BLHS và BLTTHS nên phải chờ cả chuỗi BLTTHS (02/2021, 34/2024, 99/2025), mà 34/2024 lại sửa BLTTDS nên kéo theo cả chuỗi BLTTDS.

## Bước 4. Xử lý văn bản sửa đổi đầu tiên: Luật 12/2017/QH14 (pipeline B)

Xem trước — thấy từng chỉ dẫn được tách, mẫu câu khớp, và lệnh sinh ra:

```powershell
.venv\Scripts\python.exe -m lawdata.nap sua_doi --so-hieu 12/2017/QH14 --xem-truoc
```

Xử lý thật (B1–B8: ghi `van_ban_sua_doi`, 246 dòng `chi_dan`, sinh 204 `de_xuat`):

```powershell
.venv\Scripts\python.exe -m lawdata.nap sua_doi --so-hieu 12/2017/QH14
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
.venv\Scripts\python.exe -m lawdata.duyet.duyet ds --so-hieu-nguon 12/2017/QH14
```

```powershell
.venv\Scripts\python.exe -m lawdata.duyet.duyet xem --id 6
```

```powershell
.venv\Scripts\python.exe -m lawdata.duyet.duyet duyet --id 6 --nguoi kien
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
.venv\Scripts\python.exe -m lawdata.nap sua_doi --so-hieu 59/2020/QH14
```

```powershell
.venv\Scripts\python.exe -m lawdata.duyet.duyet chi_dan --so-hieu-nguon 59/2020/QH14
```

Nhập tay bằng **web** (trang Chỉ dẫn → nút *Nhập tay*: chọn loại lệnh `thay_cum_tu`, đích `điểm b khoản 2 Điều 74`, cụm từ cũ/mới) hoặc bằng file mẫu có sẵn:

```powershell
.venv\Scripts\python.exe -m lawdata.duyet.duyet nhap_tay --chi-dan <id> --lenh-file lawdata/duyet/nhap_tay_59-2020-QH14__khoan-3-dieu-217.json --nguoi kien
```

Đề xuất sinh ra có cảnh báo `W01_NHAP_TAY`; duyệt như bước 5.

## Bước 7. Đi hết chuỗi

Lặp bước 4–6 theo thứ tự của `lawdata.nap ds` (19 văn bản). Các ca đáng xem:
- **86/2025/QH15**: bổ sung Điều 256a vào sau Điều 256; Điều 63 bị 2 chỉ dẫn con sửa → gộp thành 1 phiên bản; điều khoản chuyển tiếp (Điều 4) gắn vào mọi phiên bản mới.
- **59/2024/QH15**: “Bãi bỏ chương XII” → 18 đề xuất bãi bỏ Điều 90–107 (chương được mở rộng thành từng Điều).
- **99/2025/QH15**: cụm từ khớp nhờ bỏ qua hoa/thường (“Trung ương” ↔ “trung ương”) → cảnh báo `W05`; vị trí cấp “đoạn” (“đoạn 1 khoản 2 Điều 147”).
- Thử **tra cứu theo ngày**: Điều 256a tại 15/3/2025 → “chưa từng tồn tại”; tại hôm nay → có. Điều 292 → “bãi bỏ từ 01/01/2018”.

```powershell
.venv\Scripts\python.exe -m lawdata.kho.truy_van lay_dieu --so-hieu 100/2015/QH13 --dieu 63 --ngay 2025-03-15
```

```powershell
.venv\Scripts\python.exe -m lawdata.kho.truy_van lich_su --so-hieu 100/2015/QH13 --dieu 63
```

## Bước 8. Đối chiếu văn bản hợp nhất (pipeline E)

Sau khi mọi văn bản trong danh sách hợp nhất của một VBHN đã `da_xu_ly`:

```powershell
.venv\Scripts\python.exe -m lawdata.nap vbhn --so-hieu 135/VBHN-VPQH
```

Hoặc trên web → **Benchmark VBHN** → bấm **Đối chiếu** ở dòng VBHN đó. Kết quả lưu vào DB (`van_ban_hop_nhat.ket_qua`). Bấm số VBHN để xem danh sách "Điều X" chưa khớp; mở từng Điều thấy bản kho và bản VBHN cạnh nhau, chỗ khác được tô màu, và ghi kết luận (lưu ở `lawdata/kiem_chung/doi_chieu_da_xem.yaml`). Khớp nội dung = khớp nguyên văn + chỉ khác cách viết + cùng bãi bỏ.

**Khớp không nhờ sửa theo VBHN.** Một số lỗi chép trong file bộ luật / luật sửa đổi được sửa mà căn cứ duy nhất là chính
VBHN (đánh dấu `chi_theo_vbhn: true` trong `lawdata/kiem_chung/da_sua_chinh_ta.yaml`). Nếu chỉ báo "khớp nội dung" thì điểm
số tự nâng lên nhờ sửa nguồn theo đáp án. Cột *Khớp không nhờ sửa theo VBHN* hoàn lại các chỗ đó rồi so lại; đây là con số
nên đưa vào báo cáo. Lần chạy 01/12/2026: 7.434/7.447 khớp nội dung, 7.391/7.447 (99,25%) khớp không nhờ sửa theo VBHN.

## Bước 8b. Kiểm tra độ đầy đủ văn bản

```powershell
.venv\Scripts\python.exe -m lawdata.kiem_chung.do_day_du
```

Kho chỉ đúng khi các cổng có đủ mọi văn bản sửa 4 bộ luật. Lệnh dò: (1) luật VBHN đã gộp mà chưa đưa vào cổng,
(2) câu trong văn bản đã nạp nêu "… <bộ luật> đã được sửa đổi, bổ sung theo Luật số …" với số hiệu chưa đưa vào cổng (lưới phụ:
chỉ bắt được 6/18 luật đã biết, vì phần lớn là luật khác sửa kèm), (3) bộ luật chưa được tra lược đồ văn bản trong 30 ngày. Lưới (3) là lưới duy nhất cho văn bản ban hành sau
VBHN mới nhất và cho BLDS: tra lược đồ trên vbpl.vn / Công báo rồi ghi ngày tra vào `lawdata/kiem_chung/kiem_tra_du.yaml`
(mục `tra_cuu`); số hiệu đã xem và kết luận không cần nạp thì ghi vào mục `da_xem`. Trang **Nâng cao** hiện cảnh báo khi
còn mục chưa xử lý.

## Bước 9. Nghị quyết HĐTP (pipeline C)

```powershell
.venv\Scripts\python.exe -m lawdata.nap huong_dan --so-hieu 02/2018/NQ-HĐTP --xem-truoc
```

```powershell
.venv\Scripts\python.exe -m lawdata.nap huong_dan --so-hieu 02/2018/NQ-HĐTP
```

Mỗi Điều của nghị quyết thành một đề xuất `bang_dich = huong_dan` kèm `huong_dan_cho` (Điều luật được hướng dẫn) → duyệt như bước 5 → bảng `huong_dan`. Tra cứu Điều 65 BLHS trên web sẽ hiện các Điều hướng dẫn án treo.

**Nghị quyết sửa nghị quyết** (NQ 01/2022 và NQ 02/2025 sửa NQ 02/2018 về án treo, 04/2016, 03/2024): sau khi các
nghị quyết bị sửa đã nạp và duyệt xong, xử lý như văn bản sửa đổi (bước 4), kết quả ghi vào bảng `huong_dan`:

```powershell
.venv\Scripts\python.exe -m lawdata.nap huong_dan --so-hieu 01/2022/NQ-HĐTP
```

Chỉ dẫn chỉ sửa biểu mẫu kèm theo được từ chối sẵn (biểu mẫu không lưu trong hệ thống). Trên web: trang **Nạp văn bản**.

**Rà soát hướng dẫn.** Hướng dẫn không tự hết hiệu lực khi Điều luật bị sửa, nên hệ thống gắn cờ *cần rà soát* cho
Điều hướng dẫn nào có Điều luật được trỏ tới mang phiên bản sửa đổi bắt đầu sau ngày hướng dẫn có hiệu lực. Xem danh sách,
so bản Điều luật trước/sau lần sửa và bấm *Đã rà soát* ở trang **Rà soát hướng dẫn** (menu trên cùng), hoặc liệt kê bằng:

```powershell
.venv\Scripts\python.exe -m lawdata.duyet.ra_soat_huong_dan
```

**Chấm liên kết hướng dẫn → Điều luật.** VBHN không chấm được phần này. Liên kết có hai nguồn: Điều hướng dẫn *tự nêu*
Điều luật, hoặc *lấy theo phạm vi* cả nghị quyết khi Điều đó không nêu Điều luật nào (C04). Trang **Chấm liên kết HD** đưa
ra một mẫu cố định 30 liên kết mỗi nguồn; đọc hai bên rồi bấm Đúng/Sai (ghi vào `lawdata/kiem_chung/lien_ket_da_xem.yaml`).
Độ chính xác từng nguồn kèm khoảng tin cậy 95%:

```powershell
.venv\Scripts\python.exe -m lawdata.kiem_chung.lien_ket
```

## Bước 10. Job hằng ngày

```powershell
.venv\Scripts\python.exe -m lawdata.kho.job_trang_thai
```

Tính lại `trang_thai` từ `valid_from/valid_to` và ghi `su_kien(doi_hieu_luc)` cho dòng đổi. Thử giả lập: `--ngay 2028-01-01`.

Không lập lịch cũng không sao: trang web (lần mở đầu tiên mỗi ngày) và lệnh `truy_van` tự chạy job này khi sang ngày mới
(bảng `job_lan_chay` ghi ngày chạy gần nhất), nên nhãn *hiệu lực / hết hiệu lực* trên web không bị cũ. DB tạo từ trước
ngày 02/12/2026 cần chạy `python -m lawdata.kho.quan_tri --db chinh tao_bang` một lần để có bảng này.

---

## Lệnh thay thế cho câu dẫn hiểu được nhiều cách

Khi một câu dẫn máy hiểu đúng câu chữ nhưng người quản trị chọn một cách hiểu khác (ví dụ BLTTHS Điều 496 theo
Luật 103/2025: áp theo cách hiểu của văn bản hợp nhất), khai báo lệnh thay thế kèm căn cứ trong
`lawdata/doc/lenh_thay_the.yaml`. Pipeline B dùng lệnh đó thay cho lệnh máy hiểu (chỉ dẫn ghi là nhập tay,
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

Làm được ngay trên web: trang **Nâng cao** → *Dựng lại kho*. Mất khoảng 3 phút. Trên DB chính, lệnh tự sao lưu
trước khi xóa (mục *Sao lưu và khôi phục*); không sao lưu được thì dừng, không xóa gì.

## Làm lại từ đầu

```powershell
.venv\Scripts\python.exe -m lawdata.kho.quan_tri reset --db chinh --dong-y
```

Xóa sạch DB và tạo lại bảng trống. Phải ghi rõ `--db chinh` hoặc `--db thu` (không có mặc định, để không xóa nhầm DB
chính). Reset DB chính thì tự sao lưu trước.

## Sao lưu và khôi phục

```powershell
.venv\Scripts\python.exe -m lawdata.kho.sao_luu tao --ghi-chu "truoc khi duyet dot 2"
```

```powershell
.venv\Scripts\python.exe -m lawdata.kho.sao_luu ds
```

Bản sao lưu (pg_dump, khoảng 12 MB) nằm ở thư mục `sao_luu/`, không đưa lên git; mỗi DB giữ 10 bản mới nhất. Các lệnh
`quan_tri reset`, `dung_lai --dong-y`, `chay_thu --db chinh` tự sao lưu DB chính trước khi xóa. Khôi phục (ghi đè toàn bộ
DB đích, DB đích được sao lưu trước):

```powershell
.venv\Scripts\python.exe -m lawdata.kho.sao_luu --db chinh khoi_phuc --file sao_luu\phapluat_YYYYMMDD-HHMMSS.dump --dong-y
```

Thư mục `sao_luu/` vẫn nằm trên cùng ổ đĩa với dự án: thỉnh thoảng chép bản mới nhất sang nơi khác (USB, ổ mạng).

## So kết quả của bạn với lần chạy thử tự động

Lần chạy thử của tôi (tự duyệt hết, chỉ trên DB thử) tái tạo được bất cứ lúc nào:

```powershell
.venv\Scripts\python.exe -m lawdata.chay_thu
```

**Đã nạp DB chính bằng `chay_thu --db chinh`?** Khi đó mọi đề xuất do máy tự duyệt (người duyệt `chay_thu`), nên
nguyên tắc "mọi thay đổi qua người duyệt" chưa thành sự thật. Trang **Xác nhận tự duyệt** liệt kê từng quyết định đó; mở
đề xuất để xem bản cũ/mới cạnh nhau rồi bấm *Xác nhận* hoặc *Không đồng ý* (kèm lý do). Không đồng ý thì dữ liệu chưa đổi
ngay: quyết định ngược lại được lưu và áp ở lần dựng lại kho kế tiếp. Dòng lệnh:

```powershell
.venv\Scripts\python.exe -m lawdata.duyet.xac_nhan ds
```

Sau khi bạn tự làm xong trên DB chính, số dòng từng bảng và hash phiên bản phải trùng với DB thử (trừ cột `nguoi_duyet`, `ngay_duyet`). Kiểm tra nhanh:

```powershell
.venv\Scripts\python.exe -m lawdata.kho.quan_tri trang_thai
```

```powershell
.venv\Scripts\python.exe -m lawdata.kho.quan_tri --db thu trang_thai
```

## Thí nghiệm truy xuất (tầng 2, thư mục `retrieval/`)

Đo xem mỗi cách tìm (BM25, embedding của nhà cung cấp, kết hợp, sau này thêm model local và reranker) tìm đúng Điều luật đến đâu.

### Định dạng bộ đánh giá

Tệp `.jsonl` (mỗi dòng một câu) hoặc `.csv` UTF-8 (lưu từ Excel bằng "CSV UTF-8"). Mẫu: `retrieval/eval/bo_mau.jsonl`.

| Trường | Bắt buộc | Nội dung |
|---|---|---|
| `id` | có | Mã câu hỏi, không trùng |
| `cau_hoi` | có | Nguyên văn câu hỏi |
| `nhan` | có | Các Điều đúng. Mỗi nhãn dạng `BLDS Điều 623 khoản 1` (khoản, điểm có thể bỏ; nhiều khoản: `khoản 1,3`). Tên bộ luật: `BLHS`, `BLTTHS`, `BLDS`, `BLTTDS`. JSONL: một danh sách; CSV: ngăn bằng dấu `;` |
| `ngay` | bộ thời điểm: có | Ngày cần áp luật, `YYYY-MM-DD` hoặc `dd/mm/yyyy`. Bộ vàng nên ghi ngày trả lời. Bỏ trống = luật hiện hành |
| `loai` | không | `noi_dung` (mặc định) hoặc `thoi_diem` |
| `bo` | không | `vang` (mặc định) hoặc `tong_hop` |
| `tra_loi` | không | Câu trả lời của chuyên gia (giữ cho tầng 2 chấm câu trả lời) |
| `nguon` | không | Nguồn câu hỏi |
| `ngoai_kho` | không | Văn bản được trích nhưng ngoài 4 bộ luật (ví dụ nghị định), chỉ để thống kê |

Ví dụ CSV:

```
id,cau_hoi,nhan,ngay,loai,tra_loi,nguon
v001,"Ông bà mất không để lại di chúc...","BLDS Điều 623; BLDS Điều 236; BLDS Điều 651",2025-10-15,noi_dung,"Câu hỏi của độc giả...",Báo X
```

Khi chạy, mỗi nhãn được gắn với phiên bản Điều có hiệu lực tại `ngay`. Câu nào sai dạng, nhãn không có trong kho
hoặc Điều không có hiệu lực tại ngày đó thì bị loại và ghi lý do vào `loi.txt`; hệ thống không tự đoán thay.

### Bộ vàng

File thô (agent trích từ hỏi–đáp thật) giữ nguyên ở `data_raw/hoi_dap/HoiDap_PhapLuat_TongHop.csv`. Làm sạch ra
`retrieval/eval/bo_vang.csv` bằng:

```powershell
.venv\Scripts\python.exe -m retrieval.lam_sach_bo_vang --db thu
```

Các quy tắc (sửa nhãn đã kiểm tay, bỏ đề mục, bỏ câu trùng, bỏ câu quá 10 Điều, bỏ câu không khớp kho) nằm ở đầu
`retrieval/lam_sach_bo_vang.py`; lệnh in ra từng câu bị sửa hoặc bỏ kèm lý do.

### Chạy

```powershell
.venv\Scripts\python.exe -m retrieval.thi_nghiem --bo retrieval/eval/bo_mau.jsonl --db thu
```

Danh sách hệ thống ở `retrieval/cau_hinh.yaml`. Embedding cần khóa API đặt trong biến môi trường
(`OPENAI_API_KEY`, `GEMINI_API_KEY`, `COHERE_API_KEY`); thiếu khóa thì hệ thống đó bị bỏ qua. Vector được lưu đệm ở
`retrieval/eval/cache/`, chạy lại không tốn tiền. Kết quả ở `retrieval/eval/ket_qua/<bộ>_<thời điểm>/`: `tong_hop.md` (bảng theo bộ, loại
câu hỏi, bộ luật, kèm kiểm định so với hệ thống mốc), `chi_tiet.jsonl` (từng câu: nhãn, 10 Điều trả về, điểm).

Chỉ số (giải thích trong `retrieval/chi_so.py`): hit@k, recall@k, mrr@k, ndcg@k. Bộ thời điểm có thêm cột `PB …`:
phải đúng cả phiên bản Điều có hiệu lực tại ngày hỏi. Hệ thống `bm25_khong_loc` bỏ lọc thời gian để đo phần đóng góp
của việc lọc.

## Kiểm thử đơn vị

```powershell
.venv\Scripts\python.exe -m pytest -q
```

104 ca: T1–T12 của đặc tả + các mẫu mở rộng + áp lệnh (mỗi loại lệnh một ca đúng và ca lỗi) + cây Điều ổn định trên toàn bộ 4 bộ luật + 5 bài kiểm soát lỗi + benchmark toàn bộ 15 VBHN trên DB thử (cần chạy `lawdata.chay_thu` trước; mất vài phút) + khung thí nghiệm truy xuất (`tests/test_truy_xuat.py`) + chỉ số benchmark độc lập, xác nhận tự duyệt, độ đầy đủ, chấm liên kết hướng dẫn, vận hành an toàn (reset, sao lưu, job trạng thái).
