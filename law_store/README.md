# law_store/ — kho luật theo thời gian

Thư mục này tự đủ: file Word tải về nằm trong `raw/`, code đọc chúng và ghi kho vào `data/`.

```
raw/  (đầu vào)                         data/  (đầu ra)
  codes/         4 bộ luật gốc      ──►   1_original/    bộ luật đã cắt thành Điều, khoản, điểm
  amendments/    19 văn bản sửa đổi ──►   2_proposals/   lệnh sửa do agent đề xuất, kèm trạng thái duyệt
                                          3_store/       kho chính thức = 1_original + lệnh đã duyệt
  guidance/      26 nghị quyết HĐTP ──►   guidance/      văn bản hướng dẫn, gắn vào Điều nó hướng dẫn
  consolidated/  15 văn bản hợp nhất ──►  score.json     kết quả chấm kho với văn bản hợp nhất
```

Hai việc:

- **build**: dựng lại toàn bộ `data/` từ `raw/` và `2_proposals/`. Chỉ có code, không gọi API, chạy lại luôn ra cùng kết quả.
- **amend**: agent (Claude) đọc văn bản sửa đổi và ghi lệnh sửa vào `2_proposals/`. Gọi API nên tốn tiền, mỗi lần chạy có thể
  ra hơi khác, và phải có người duyệt trên web. Vì vậy `2_proposals/` là dữ liệu đã chốt, được lưu trong git; chỉ chạy lại khi
  có văn bản sửa đổi mới.

Phần còn lại của hệ thống chỉ đọc `3_store/` và `guidance/`.

| File | Việc |
|---|---|
| `document.py` | file .docx → dòng sạch → thông tin chung (số hiệu, tên, ngày hiệu lực) → cắt 7 cấp Phần / Chương / Mục / Tiểu mục / Điều / khoản / điểm |
| `store.py` | đọc ghi file JSON; 5 loại lệnh sửa; dựng lịch sử từng Điều; các hàm tra cứu cho truy xuất và agent trả lời (`lay_dieu`, `lich_su`, `cac_dieu`, `huong_dan`) |
| `agent.py` | agent LangGraph: lời dặn cho Claude, đề bài, đồ thị hai nút, tính tiền |
| `tools.py` | 6 công cụ `@tool` của agent và phần kiểm tra, áp thử từng lệnh |
| `guidance.py` | gắn nghị quyết HĐTP vào những Điều nó hướng dẫn, chỉ bằng code |
| `score.py` | đọc văn bản hợp nhất, so từng Điều với kho |
| `web.py` | trang xem kho, đối chiếu trước / sau và duyệt lệnh sửa |
| `__main__.py` | hai việc build và amend, và mở trang web |

## Một Điều trong kho

Mỗi Điều là danh sách các bản theo thời gian. Một bản có: `tu`, `den` (hiệu lực từ ngày nào tới ngày nào), `nguon` (văn bản
sinh ra nó), `tieu_de`, `phan`, `chuong`, `muc`, `tieu_muc`, `noi_dung`, `khoan[{so, noi_dung, diem[{so, noi_dung}]}]`.
Sửa luật không ghi đè: bản cũ được đóng ngày, bản mới thêm vào sau.

## Agent sửa đổi

Agent dựng bằng LangGraph, cùng kiểu với agent trả lời ở `agent/`: model lấy bằng `init_chat_model`, công cụ là hàm gắn
`@tool`, đồ thị có hai nút: `model` gọi Claude và `cong_cu` chạy các công cụ Claude vừa gọi, lặp tới khi Claude không gọi
nữa. Nút `cong_cu` chạy lần lượt theo thứ tự Claude gọi (nút dựng sẵn của LangGraph chạy song song), vì lệnh sau phải
thấy kết quả của lệnh trước trên cùng một Điều.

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
"quy chuẩn" thành "Quy chuẩn" ở Điều 236. 

Duyệt (19/12/2026): đã duyệt toàn bộ 814 lệnh. Kho chính thức: BLHS 428 Điều (409 còn hiệu lực), BLTTHS 511 (493),
BLTTDS 517 (516), BLDS 689 (689). Bản hiện hành giống kho của hệ cũ ở mọi Điều, trừ BLTTHS Điều 496 (tên Điều)
và 16 Điều BLDS đã hết bị lẫn dòng "Tiểu mục".

Văn bản hướng dẫn: 26 nghị quyết HĐTP, gắn vào 182 Điều. Tham chiếu tới bộ luật cũ ("Bộ luật Dân sự năm 2005") không được gắn.

Tầng truy xuất (`retrieval/chunk.py`), agent trả lời (`agent/tools.py`) và benchmark đều đọc kho này.
