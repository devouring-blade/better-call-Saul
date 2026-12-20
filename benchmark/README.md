# benchmark/: bộ câu hỏi đánh giá truy xuất

1.124 câu hỏi pháp luật thực tế. Mỗi câu kèm các Điều luật mà câu trả lời của cơ quan tư pháp, luật sư hoặc biên tập
viên Thư viện Pháp luật đã viện dẫn. 707 câu lấy từ 7 tuyển tập hỏi đáp (1.257 câu); câu nào không xác định được Điều
luật thì bị loại.
Sau đó loại thêm 171 câu có câu trả lời viện dẫn bộ luật bản cũ (1999, 2003, 2004, 2005), hoặc không ghi năm
bộ luật mà cũng không ghi ngày trả lời hay có ngày trả lời trước khi bộ luật 2015 có hiệu lực: nhãn của
những câu này có thể là số Điều bản cũ.
417 câu còn lại (`TV-`) lấy từ mục Hỏi đáp pháp luật của thuvienphapluat.vn, qua bộ dữ liệu
[tmquan/thuvienphapluat-vn-hdpl](https://huggingface.co/datasets/tmquan/thuvienphapluat-vn-hdpl): chỉ giữ câu đăng từ
2018 có trích Điều của 4 bộ luật và không nhắc bộ luật bản cũ (595 câu), rồi rút nhãn như các nguồn kia.
Lời luật chép nguyên văn trong câu trả lời không tính làm nhãn.
Khi rà soát các câu đáng ngờ của cả hai nhóm, loại thêm 121 câu (căn cứ chính ở luật khác, nhãn chép cả danh sách Điều,
không phải câu hỏi pháp lý) và sửa nhãn 17 câu bị gán nhầm bộ luật hoặc gõ nhầm số Điều.
Phương pháp và số liệu chi tiết: [bao_cao.md](bao_cao.md).

| File | Nội dung |
|---|---|
| `raw_data/` | 7 tuyển tập hỏi đáp gốc: dân sự, hình sự, giải đáp vướng mắc của TANDTC và VKSNDTC; `HoiDap_ThuVienPhapLuat.csv`: hỏi đáp Thư viện Pháp luật |
| `tach.py` | tách từng câu: câu hỏi, câu trả lời, nguồn, lĩnh vực, ngày, đường dẫn |
| `nhan.py` | rút các Điều được viện dẫn trong câu trả lời làm nhãn |
| `sua_nhan.py` | các nhãn sửa tay của 17 câu, kèm lý do |
| `cau_loai.csv` | 292 câu bị loại riêng (171 câu luật cũ, 121 câu khi rà soát), kèm lý do |
| `__main__.py` | ghép các bước trên, đối chiếu nhãn với kho luật, ghi `benchmark.csv` |
| `benchmark.csv` | bộ benchmark |
| `thong_ke.ipynb` | thống kê bộ benchmark, vẽ hình vào `hinh/` |
| `bao_cao.md` | báo cáo |

## benchmark.csv

| Cột | Nội dung |
|---|---|
| `id` | `DS-0001`: DS dân sự, HS hình sự, VM giải đáp vướng mắc, TV Thư viện Pháp luật, kèm số câu trong tài liệu gốc |
| `linh_vuc` | `dan_su`, `hinh_su`; với câu `TV-` suy từ nhãn: có nhãn BLHS hoặc BLTTHS thì `hinh_su` |
| `nguon` | `tandtc`, `vkstc`, `vksndtc`, `luatvietnam`, `luatsuhcm`, `thuvienphapluat` |
| `cau_hoi` | câu hỏi |
| `nhan` | các Điều luật đúng, ví dụ `BLTTDS - 138; BLTTDS - 139` |
| `tra_loi` | câu trả lời mẫu |
| `ngay` | ngày trả lời; chỉ có năm với công văn giải đáp; trống với luatsuhcm |
| `url` | bài gốc |

Mã bộ luật trong nhãn: `BLHS` 100/2015/QH13, `BLTTHS` 101/2015/QH13, `BLDS` 91/2015/QH13, `BLTTDS` 92/2015/QH13.
