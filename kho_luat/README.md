# kho_luat/ — kho luật theo thời gian

Bộ luật gốc được cắt bằng code. Văn bản sửa đổi do một agent đọc và đề xuất cách sửa; người duyệt xem đối chiếu
trước / sau rồi mới cho vào kho. Chất lượng agent được chấm bằng văn bản hợp nhất.

| File | Nhóm | Việc |
|---|---|---|
| `van_ban.py` | đọc văn bản | file .docx → dòng sạch → thông tin chung (số hiệu, tên, ngày hiệu lực) → cắt 7 cấp Phần / Chương / Mục / Tiểu mục / Điều / khoản / điểm |
| `kho.py` | lưu và áp sửa đổi | file JSON; 5 loại lệnh sửa; dựng lịch sử từng Điều; các hàm tra cứu cho tầng truy xuất và agent trả lời (`lay_dieu`, `lich_su`, `cac_dieu`, `huong_dan`) |
| `agent.py` | agent sửa đổi | Claude đọc văn bản sửa đổi, gọi công cụ để tạo đề xuất |
| `cham.py` | chấm | đọc văn bản hợp nhất, so từng Điều với kho |
| `web.py` | giao diện | xem kho, đối chiếu và duyệt đề xuất |
| `huong_dan.py` | văn bản hướng dẫn | gắn nghị quyết HĐTP vào những Điều nó hướng dẫn, chỉ bằng code |
| `__main__.py` | vận hành | gọi từng module |

## Dữ liệu

**Chunk** = một phiên bản của một Điều: `tu`, `den`, `nguon` (văn bản sinh ra nó), `tieu_de`, `phan`, `chuong`, `muc`, `tieu_muc`,
`noi_dung`, `khoan[{so, noi_dung, diem[{so, noi_dung}]}]`. Sửa luật không ghi đè: chunk cũ được đóng ngày, chunk mới thêm vào.

| Thư mục trong `data/` | Nội dung |
|---|---|
| `goc/` | bộ luật gốc đã cắt, không bao giờ sửa |
| `de_xuat/` | mỗi văn bản sửa đổi: các lệnh agent đề xuất và trạng thái duyệt từng Điều (chờ / duyệt / từ chối) |
| `kho/` | kho chính thức = gốc + đề xuất đã duyệt, dựng lại sau mỗi lần duyệt |
| `huong_dan/` | văn bản hướng dẫn: các Điều của nó và `huong_dan_cho` {bộ luật: [số Điều]} |
| `cham.json` | kết quả chấm với từng văn bản hợp nhất |

## Agent sửa đổi

Agent nhận văn bản đã đánh số dòng, chỉ gồm các Điều có nhắc tới việc sửa 4 bộ luật. Nó có 6 công cụ:
`doc_dieu`, `thay`, `chen`, `bai_bo`, `thay_cum_tu`, `doi_ngay`. Code chặn ba điều:

- chữ luật mới là các dòng của chính văn bản sửa đổi, agent chỉ đưa số dòng, code tự chép;
- cụm từ mới phải có thật trong văn bản sửa đổi;
- khoản, điểm, cụm từ cũ phải có thật trong Điều đang có hiệu lực, không thì công cụ báo lỗi để agent xem lại.

Sau khi áp lệnh, Điều được cắt lại khoản / điểm bằng chính bộ cắt.

## Chấm

Mỗi văn bản hợp nhất là bộ luật tại một thời điểm: bản gốc đã gộp một số văn bản sửa đổi nhất định. Bộ chấm dựng bộ luật
từ kho với đúng những văn bản đó rồi so từng Điều: khớp / lệch / thiếu / thừa. Điều lệch được gắn nhãn trên trang duyệt.
Chấm tính cả đề xuất đang chờ duyệt, để biết agent đúng sai trước khi duyệt.

## Kết quả

Module cắt (18/12/2026), không cảnh báo:

| Bộ luật | Phần | Chương | Mục | Tiểu mục | Điều | khoản | điểm |
|---|---|---|---|---|---|---|---|
| BLHS 100/2015/QH13 | 3 | 26 | 16 | 0 | 426 | 1.398 | 2.942 |
| BLTTHS 101/2015/QH13 | 9 | 36 | 10 | 0 | 510 | 1.331 | 992 |
| BLDS 91/2015/QH13 | 6 | 27 | 39 | 23 | 689 | 1.418 | 312 |
| BLTTDS 92/2015/QH13 | 10 | 42 | 16 | 0 | 517 | 1.362 | 712 |

Agent (19/12/2026, Claude Sonnet 5.5): 19 văn bản sửa đổi, 814 lệnh. Tiền API: 5,18 USD lần chạy đầu, thêm 1,00 USD chạy lại
ba văn bản (59/2024, 99/2025, 103/2025) sau khi sửa công cụ. Nếu duyệt hết thì 443 Điều có từ 2 chunk trở lên
(BLHS 226, BLTTHS 158, BLTTDS 59, BLDS 0). Tỷ lệ Điều khớp văn bản hợp nhất, tính cả đề xuất chờ duyệt:

| Bộ luật | VBHN | Khớp |
|---|---|---|
| BLTTDS 92/2015/QH13 | 24 (2022), 24, 11, 12, 21 | 100% |
| BLTTDS | 99 | 99,8% |
| BLTTHS 101/2015/QH13 | 05, 10, 46, 104 | 100% |
| BLTTHS | 17 / 172 | 99,8% |
| BLHS 100/2015/QH13 | 01 / 11 / 135 | 98,8% / 99,8% / 99,5% |

Chỗ lệch còn lại do agent (1 Điều): BLTTHS Điều 496. Tên Điều có hai chỗ "người giám định,"; agent thêm cụm từ
"người đang bị tạm giam," vào cả hai, văn bản hợp nhất chỉ thêm một.

Chỗ lệch do chính file văn bản hợp nhất (7 Điều): BLHS 36 ("hàng" / "hằng"), 169, 219, 358, 398 (số chú thích dính vào chữ),
235 (câu chú thích lẫn vào Điều), BLTTDS 517 (gõ nhầm "Điếu").

Lần chạy đầu agent sai 3 chỗ, hết sau khi chạy lại: tự đoán dải Điều của "chương XXVIII" (sót Điều 427–430; công cụ nay nhận
số chương), sót vị trí "đoạn 2 khoản 2 Điều 147" trong một chỉ dẫn liệt kê nhiều vị trí, và Điều 496 ở trên.

Bộ chấm bỏ qua hoa thường nên không thấy 3 chỗ agent tự báo sai chữ hoa ở Luật 12/2017 (BLHS Điều 29, 342, 374) và chỗ đổi
"quy chuẩn" thành "Quy chuẩn" ở Điều 236. `data/de_xuat_agent_goc/` giữ bản agent trả về ở lần chạy đầu.

Duyệt (19/12/2026): đã duyệt toàn bộ 814 lệnh. Kho chính thức: BLHS 428 Điều (409 còn hiệu lực), BLTTHS 511 (493),
BLTTDS 517 (516), BLDS 689 (689). Bản hiện hành giống kho cũ `data_processing/` ở mọi Điều, trừ BLTTHS Điều 496 (tên Điều)
và 16 Điều BLDS đã hết bị lẫn dòng "Tiểu mục".

Văn bản hướng dẫn: 26 nghị quyết HĐTP, gắn vào 182 Điều. Tham chiếu tới bộ luật cũ ("Bộ luật Dân sự năm 2005") không được gắn.

Tầng truy xuất (`retrieval/chunk.py`), agent trả lời (`agent/tools.py`) và benchmark đều đọc kho này.
