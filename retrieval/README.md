# retrieval: tìm Điều luật cho một câu hỏi

Phần 2 của hệ thống. Đầu vào là kho luật ([kho_luat/](../kho_luat/README.md)), đầu ra là danh sách Điều luật liên quan
tới một câu hỏi, đã tính cả các Điều tòa hay áp dụng cùng.

## Bốn bước

1. **Cắt chunk** (`chunk.py`). Lấy bản đang có hiệu lực của mọi Điều. Điều ngắn là một chunk; Điều dài hơn 300 âm tiết
   thì gom các khoản liên tiếp thành nhóm vừa 300 âm tiết. Mỗi chunk mang tên Điều và dòng ngữ cảnh
   "Bộ luật > Phần > Chương > Mục".
2. **Tìm** (`search.py`). Chín tín hiệu, mỗi tín hiệu xếp hạng các Điều theo một cách, gộp bằng RRF có trọng số:
   - khớp chữ (`bm25.py`) và khớp nghĩa bằng hai model embedding (`embedding.py`) trên câu hỏi;
   - khái niệm pháp lý của câu hỏi và đoạn giả làm Điều luật (HyDE), do LLM viết (`llm.py`);
   - câu hỏi đời thường sinh sẵn cho từng Điều (doc2query, `llm.py`).
3. **Đề cử Điều đi kèm** (`companion.py`). Bảng tra thống kê từ 7.990 bản án: tòa áp dụng Điều u thì hay áp dụng kèm
   Điều v. Lấy 10 Điều đứng đầu làm neo; mỗi Điều khác được một điểm kéo, cộng từ các neo có cạnh tới nó. 15 Điều
   được kéo mạnh nhất, nằm ngoài 35 Điều đầu của bộ tìm, được đề cử thêm.
4. **Lọc** (`llm.py`). LLM đọc câu hỏi cùng 50 ứng viên (35 Điều tìm được, 15 Điều đề cử; mỗi Điều một dòng gồm mã,
   tên và đoạn đầu) rồi chọn các Điều câu trả lời cần viện dẫn, trung bình 7,5 Điều mỗi câu.

Bảng tra chỉ biết hai Điều hay đi cùng nhau, không biết Điều đó có hợp câu hỏi hay không: ngay cả Điều được kéo mạnh
nhất cũng chỉ đúng vài phần trăm. Vì vậy bảng tra chỉ đề cử, còn chọn là việc của bước lọc. Agent nhận các Điều được
chọn để viện dẫn, và dùng các Điều đề cử không được chọn để hỏi lại người dùng về tình tiết còn thiếu.

## Thí nghiệm từng thành phần

Thư mục `experiments/` có tám file, mỗi file chạy riêng và so các phương án của một thành phần trên cùng 1.114 câu hỏi.
Bảng in ra màn hình và cất ở `experiments/results/<tên>.json`. Không thí nghiệm nào gọi LLM: phần LLM viết đọc từ
`data/`. Phần lựa chọn cuối cùng (λ, TAU, trọng số ...) nằm ở các file của hệ thống; thí nghiệm chỉ đọc chúng.

| File | So cái gì | Hệ thống đang dùng |
|---|---|---|
| `bm25.py` | BM25 âm tiết, BM25 cặp âm tiết, comBM25 theo λ | λ = 0,4 |
| `chunking.py` | ngưỡng cắt chunk 150 / 300 / 600 / không cắt (chỉ đo tìm theo chữ) | 300 âm tiết |
| `embedding.py` | hai model embedding, riêng và gộp | cả hai |
| `hybrid.py` | gộp chữ và nghĩa bằng RRF; hằng số k | k = 60 |
| `query_expansion.py` | thêm khái niệm, HyDE, doc2query vào nền; từng tín hiệu một mình | cả ba |
| `fusion.py` | trọng số bằng nhau, trọng số đã chốt, bỏ từng tín hiệu | trọng số đã chốt |
| `companion.py` | bảng Điều đi kèm chưa có LLM: chèn hạng 11-20, đề cử 35 + 15 | đề cử 35 + 15 |
| `llm_filter.py` | LLM lọc trên 35 Điều đầu và trên 35 + 15 đề cử | 35 + 15 đề cử |
| `common.py` | phần dùng chung: nạp câu hỏi, tính tín hiệu một lần, chấm, in và cất bảng | |

## Các file

| File | Loại | Nội dung |
|---|---|---|
| `chunk.py` | bước 1 | cắt Điều hiện hành thành chunk |
| `bm25.py` | công cụ tìm | BM25 trên âm tiết và trên cặp âm tiết, cộng lại thành comBM25 |
| `embedding.py` | công cụ tìm | mã hóa văn bản thành vector, cất vector đã tính |
| `llm.py` | công cụ tìm, bước 4 | bốn lời nhắc cho LLM (khái niệm, HyDE, doc2query, lọc), cất câu trả lời |
| `search.py` | bước 2 | bộ tìm: chín tín hiệu, gộp RRF |
| `companion.py` | bước 3 | dựng bảng Điều đi kèm từ bản án, tính điểm kéo, đề cử |
| `graph.py` | cho agent | đồ thị dẫn chiếu giữa các Điều |
| `evaluate.py` | vận hành | đo bộ tìm trên benchmark |
| `__main__.py` | vận hành | dòng lệnh: lập chỉ mục, đo, thử tìm |

## Dữ liệu (`data/`)

| File | Nội dung | Từ đâu |
|---|---|---|
| `dieu.json`, `chunks.jsonl` | Điều hiện hành và chunk | dựng lại từ kho luật |
| `emb_<model>.npz` | vector đã tính | dựng lại bằng model trên máy |
| `companion.json` | bốn bảng Điều đi kèm | dựng lại từ `judgments.jsonl` |
| `judgments.jsonl` | 7.990 bản án, mỗi bản là tập Điều trong phần Quyết định và phần Nhận định | bộ đọc PDF trong `experiments/judgment_corpus/` |
| `doc2query.json` | 5 câu hỏi đời thường cho mỗi Điều | LLM, làm một lần |
| `khai_niem.json`, `hyde.json` | khái niệm và đoạn giả cho 1.114 câu hỏi benchmark | LLM, chỉ dùng khi đo |
| `loc.json`, `loc_khong_di_kem.json` | Điều LLM chọn cho 1.114 câu hỏi benchmark, có và không có Điều đề cử | LLM, chỉ dùng khi đo |
| `evaluate.json` | kết quả đo gần nhất | `evaluate.py` |

Trọng số gộp, λ của comBM25, ngưỡng và hệ số của bảng Điều đi kèm được chọn trong các thí nghiệm ở `experiments/`;
ở đây chúng là hằng số.

## Kết quả

Đo ngày 20/12/2026 trên 1114 câu hỏi thật của benchmark. Sáu dòng đầu cộng dồn tín hiệu, năm dòng đầu dùng trọng số bằng nhau.

| Cấu hình | MRR | P@1 | R@5 | R@10 | R@20 | R@25 |
|---|---|---|---|---|---|---|
| comBM25 | 0,595 | 0,496 | 0,492 | 0,556 | 0,634 | 0,656 |
| + embedding | 0,695 | 0,602 | 0,564 | 0,651 | 0,726 | 0,744 |
| + khái niệm | 0,727 | 0,618 | 0,623 | 0,710 | 0,778 | 0,792 |
| + HyDE | 0,742 | 0,637 | 0,623 | 0,711 | 0,777 | 0,797 |
| + doc2query | 0,739 | 0,634 | 0,625 | 0,712 | 0,780 | 0,798 |
| trọng số đã chốt | 0,739 | 0,627 | 0,625 | 0,711 | 0,775 | 0,794 |
| đi kèm: chèn hạng 11-20 | 0,739 | 0,627 | 0,625 | 0,711 | 0,786 | 0,807 |
| LLM lọc, không đi kèm | 0,839 | 0,767 | 0,716 | 0,770 | 0,804 | 0,809 |
| đi kèm đề cử + LLM lọc | 0,839 | 0,766 | 0,723 | 0,778 | 0,818 | 0,827 |

Ba dòng cuối dùng kết quả của dòng "trọng số đã chốt":

- **chèn hạng 11-20**: không có LLM; giữ 10 Điều đầu, phần sau xếp lại theo điểm tìm cộng điểm kéo.
- **LLM lọc, không đi kèm**: dòng đối chứng; LLM chọn trong 35 Điều đầu của bộ tìm, Điều được chọn xếp lên đầu.
- **đi kèm đề cử + LLM lọc**: cách hệ thống dùng; như dòng trên, thêm 15 Điều bảng tra đề cử vào danh sách ứng viên.

Phần lớn mức tăng là do LLM xếp lại (MRR 0,739 lên 0,839). Bảng Điều đi kèm thêm 0,014 ở R@20 và không đổi MRR. Câu trả
lời của LLM mỗi cách lấy một lần; chưa đo độ dao động giữa các lần gọi.

Riêng 148 câu có nhãn là Điều chung đã kiểm tay là thật (`benchmark/dieu_di_kem.csv`), chỉ chấm các Điều chung đó:

| Cấu hình | MRR | P@1 | R@5 | R@10 | R@20 | R@25 |
|---|---|---|---|---|---|---|
| trọng số đã chốt | 0,241 | 0,122 | 0,347 | 0,471 | 0,567 | 0,579 |
| đi kèm: chèn hạng 11-20 | 0,243 | 0,122 | 0,347 | 0,471 | 0,582 | 0,613 |
| LLM lọc, không đi kèm | 0,337 | 0,149 | 0,500 | 0,546 | 0,593 | 0,593 |
| đi kèm đề cử + LLM lọc | 0,347 | 0,142 | 0,540 | 0,608 | 0,669 | 0,672 |

Đây là chỗ bảng Điều đi kèm có tác dụng rõ: R@20 từ 0,593 lên 0,670 so với dòng đối chứng. Trong 188 nhãn Điều chung
của tập này, 50 nhãn nằm ngoài 20 Điều đầu mà bảng tra không với tới: 20 nhãn do bản án không viện dẫn Điều đó, 25 nhãn
chỉ có cạnh từ Điều không liên quan tới câu hỏi, 5 nhãn do Điều chính của câu không nằm trong 10 neo.

So với bản thí nghiệm (`experiments/level6_fusion`, `experiments/judgment_corpus`): bảng Điều đi kèm giống hệt. Trên 50
câu thử, 39 câu ra đúng 50 Điều đầu theo đúng thứ tự; 11 câu còn lại vẫn ra cùng 50 Điều, chỉ đổi thứ tự (10 câu từ hạng
21 trở xuống, 1 câu từ hạng 8). Chỉ mục mới dựng từ kho luật mới, có 8 Điều khác chữ so với kho cũ.
