# benchmark/ — bộ câu hỏi để đánh giá truy xuất (tầng 2)

```powershell
.venv\Scripts\python.exe -m benchmark
```

`raw_data/*.docx` (7 tập hỏi đáp: Dân sự, Hình sự, Giải đáp vướng mắc TANDTC/VKSNDTC) → `benchmark.csv`, mất khoảng 3 giây.
Cần có kho trước (`python -m data_processing tat_ca`) để kiểm nhãn: nhãn trỏ tới Điều không có trong kho thì bị bỏ và in ra.

| File | Làm gì |
|---|---|
| `tach.py` | docx → từng câu: câu hỏi, câu trả lời, nguồn, lĩnh vực, ngày, url (bỏ quảng cáo, chữ ký) |
| `nhan.py` | câu trả lời mẫu → các Điều được trích (nhãn) |
| `thong_ke.ipynb` | tính thông số của `benchmark.csv`, vẽ hình vào `hinh/` |
| `bao_cao.md` | báo cáo về bộ benchmark, viết từ số liệu của notebook |
| `__main__.py` | chạy hai bước trên rồi kiểm nhãn với kho. Câu không rút được nhãn, hoặc nhãn không có trong kho, bị vứt luôn, không ghi vào CSV |

## benchmark.csv

Cách dùng: embed `cau_hoi` → truy xuất top-k Điều → so với `nhan` (Recall@k, MRR).

| Cột | Ví dụ |
|---|---|
| `id` | `DS-0001` (DS dân sự, HS hình sự, VM giải đáp vướng mắc + số câu trong file gốc) |
| `linh_vuc` | `dan_su` / `hinh_su` |
| `nguon` | `vksndtc` / `luatvietnam` / `luatsuhcm` / `tandtc` / `vkstc` |
| `cau_hoi` | đầu vào cho hệ truy xuất |
| `nhan` | các Điều phải truy xuất ra: `BLTTDS - 138; BLTTDS - 139`. Câu không có nhãn thì không có trong file |
| `tra_loi` | câu trả lời mẫu |
| `ngay` | `2026-04-09`; chỉ có năm thì `2026`; luatsuhcm không có ngày |
| `url` | bài gốc |

Tên bộ luật trong nhãn: `BLHS` = 100/2015/QH13, `BLTTHS` = 101/2015/QH13, `BLDS` = 91/2015/QH13, `BLTTDS` = 92/2015/QH13
(`benchmark.nhan.SO_HIEU`, dùng để gọi `data_processing.tra_cuu`).

## Cách rút nhãn (`nhan.py`)

- `Điều N [và / , / hoặc Điều M] [của] <tên văn bản>` → các Điều đó thuộc văn bản đứng ngay sau.
- `Điều N` không có tên văn bản đi kèm, hoặc `Bộ luật này` → văn bản được nhắc gần nhất phía trước.
  `Điều 134: Tội ...`, `Tội ... (Điều 251)` → BLHS.
- Chỉ giữ 4 bộ luật bản 2015. Bộ luật cũ (năm < 2015: BLDS 2005, BLHS 1999) và văn bản khác (nghị quyết, nghị định,
  luật sửa đổi...) thì bỏ.
- Chữ trong ngoặc kép “...” là lời trích luật, không tính.
- Chỉ lấy đến Điều, gộp trùng.

## Kết quả (03/12/2026)

Đọc 1.257 câu → ghi 918 câu (dân sự 419, hình sự 499). Vứt 337 câu không trích Điều nào của 4 bộ luật, 2 câu trích Điều không có trong kho. Theo nguồn: tandtc 137, vkstc 44, vksndtc 152, luatvietnam 412, luatsuhcm 173.

Hạn chế: bài trích bộ luật cũ mà không ghi năm (hay gặp ở luatsuhcm, ví dụ "Điều 202 Bộ luật Hình sự" theo số Điều
của BLHS 1999) sẽ bị gán nhầm sang bản 2015. Khi đánh giá nên báo kết quả riêng cho nhóm `tandtc` + `vkstc` + `vksndtc`
(nguồn chính thống, ít lỗi này).
