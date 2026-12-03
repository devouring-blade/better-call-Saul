# benchmark/: bộ câu hỏi đánh giá truy xuất

918 câu hỏi pháp luật thực tế. Mỗi câu kèm các Điều luật mà câu trả lời của cơ quan tư pháp hoặc luật sư đã viện
dẫn. Bộ dữ liệu lấy từ 7 tuyển tập hỏi đáp (1.257 câu); câu nào không xác định được Điều luật thì bị loại.
Phương pháp và số liệu chi tiết: [bao_cao.md](bao_cao.md).

| File | Nội dung |
|---|---|
| `raw_data/` | 7 tuyển tập hỏi đáp gốc: dân sự, hình sự, giải đáp vướng mắc của TANDTC và VKSNDTC |
| `tach.py` | tách từng câu: câu hỏi, câu trả lời, nguồn, lĩnh vực, ngày, đường dẫn |
| `nhan.py` | rút các Điều được viện dẫn trong câu trả lời làm nhãn |
| `__main__.py` | ghép hai bước trên, đối chiếu nhãn với kho luật, ghi `benchmark.csv` |
| `benchmark.csv` | bộ benchmark |
| `thong_ke.ipynb` | thống kê bộ benchmark, vẽ hình vào `hinh/` |
| `bao_cao.md` | báo cáo |

## benchmark.csv

| Cột | Nội dung |
|---|---|
| `id` | `DS-0001`: DS dân sự, HS hình sự, VM giải đáp vướng mắc, kèm số câu trong tài liệu gốc |
| `linh_vuc` | `dan_su`, `hinh_su` |
| `nguon` | `tandtc`, `vkstc`, `vksndtc`, `luatvietnam`, `luatsuhcm` |
| `cau_hoi` | câu hỏi |
| `nhan` | các Điều luật đúng, ví dụ `BLTTDS - 138; BLTTDS - 139` |
| `tra_loi` | câu trả lời mẫu |
| `ngay` | ngày trả lời; chỉ có năm với công văn giải đáp; trống với luatsuhcm |
| `url` | bài gốc |

Mã bộ luật trong nhãn: `BLHS` 100/2015/QH13, `BLTTHS` 101/2015/QH13, `BLDS` 91/2015/QH13, `BLTTDS` 92/2015/QH13.
