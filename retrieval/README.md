# retrieval: tìm Điều luật cho một câu hỏi

Phần 2 của hệ thống. Đầu vào là kho luật ([law_builder/](../law_builder/README.md)), đầu ra là danh sách Điều luật cần viện
dẫn cho một câu hỏi, đã tính cả các Điều tòa hay áp dụng cùng.

## Bốn bước

`pipeline.py` nối bốn bước với nhau; đọc file này trước.

| Bước | File | Việc |
|---|---|---|
| 1. Chuẩn bị (một lần, khi kho luật đổi) | `index/chunk.py` | cắt Điều hiện hành thành chunk |
| | `index/doc2query.py` | LLM viết sẵn 5 câu hỏi đời thường cho từng Điều |
| | `index/companion_table.py` | 7.990 bản án → bảng "Điều đi kèm" |
| 2. Tìm | `search/bm25.py` | khớp chữ |
| | `search/embedding.py` | khớp nghĩa: mã hóa chunk và câu viết sẵn (cất lại), mã hóa câu hỏi (lúc tìm) |
| | `search/searcher.py` | 5 tín hiệu, gộp bằng RRF |
| | `search/concepts.py` | khái niệm pháp lý của câu hỏi do LLM viết; chỉ dùng khi đo, lúc trả lời thì agent tự viết |
| 3. Đề cử | `companion.py` | thêm các Điều tòa hay áp dụng kèm |
| 4. Lọc | `filter.py` | LLM chọn các Điều cần viện dẫn |

File dùng chung: `llm.py` gọi LLM qua LangChain và cất câu trả lời; `citation_graph.py` là đồ thị dẫn chiếu giữa các Điều,
cho agent; `evaluate.py` đo trên benchmark; `__main__.py` là dòng lệnh. Mỗi lời nhắc LLM nằm cạnh chỗ dùng nó, kèm một
schema tả JSON mà LLM phải trả.

### Đi theo một câu hỏi

"Tôi trộm xe máy trị giá 20 triệu thì bị xử thế nào", agent viết kèm khái niệm "tội trộm cắp tài sản".

1. **Đã chuẩn bị sẵn.** Điều 173 BLHS đã được cắt thành chunk; Điều ngắn là một chunk, Điều dài hơn 300 âm tiết thì gom các
   khoản liên tiếp thành nhóm vừa 300 âm tiết. Mỗi chunk mang tên Điều và dòng ngữ cảnh "Bộ luật > Phần > Chương > Mục".
2. **Tìm.** Năm tín hiệu, mỗi tín hiệu xếp hạng các Điều theo một cách, gộp lại lấy 50 Điều đầu:

   | Tín hiệu | So cái gì với cái gì | Trọng số |
   |---|---|---|
   | `q_bm25` | chữ của câu hỏi với chữ của chunk | 1 |
   | `q_vn_law` | nghĩa của câu hỏi với nghĩa của chunk | 1 |
   | `kn_bm25` | chữ của chuỗi khái niệm với chữ của chunk | 2 |
   | `kn_emb_rieng` | nghĩa của từng khái niệm với nghĩa của chunk | 1 |
   | `dq_emb` | nghĩa của câu hỏi với các câu hỏi đời thường viết sẵn cho từng Điều | 1 |

3. **Đề cử.** 10 Điều đứng đầu làm neo; mỗi Điều khác được một điểm kéo, cộng từ các neo có cạnh tới nó trong bảng tra. Giữ
   35 Điều đầu của bộ tìm, thêm 15 Điều được kéo mạnh nhất, thành 50 ứng viên.
4. **Lọc.** LLM đọc câu hỏi cùng 50 ứng viên (mỗi Điều một dòng gồm mã, tên và đoạn đầu) rồi chọn các Điều câu trả lời cần
   viện dẫn, trung bình 7,7 Điều mỗi câu.

Bảng tra chỉ biết hai Điều hay đi cùng nhau, không biết Điều đó có hợp câu hỏi hay không: ngay cả Điều được kéo mạnh
nhất cũng chỉ đúng vài phần trăm. Vì vậy bảng tra chỉ đề cử, còn chọn là việc của bước lọc. Agent nhận các Điều được
chọn để viện dẫn, và dùng các Điều đề cử không được chọn để hỏi lại người dùng về tình tiết còn thiếu.

## Dữ liệu (`data/`)

| File | Nội dung | Từ đâu |
|---|---|---|
| `dieu.json`, `chunks.jsonl` | Điều hiện hành và chunk | dựng lại từ kho luật |
| `emb_vn_law.npz` | vector đã tính | dựng lại bằng model trên máy |
| `companion.json` | bốn bảng Điều đi kèm | dựng lại từ `judgments.jsonl` |
| `judgments.jsonl` | 7.990 bản án, mỗi bản là tập Điều trong phần Quyết định và phần Nhận định | bộ đọc PDF của hệ cũ (đã bỏ khỏi dự án, còn trong lịch sử git) |
| `doc2query.json` | 5 câu hỏi đời thường cho mỗi Điều | LLM, làm một lần |
| `khai_niem.json` | khái niệm của các câu hỏi benchmark | LLM, chỉ dùng khi đo |
| `loc_5_tin_hieu.json` | Điều LLM chọn cho 1.037 câu hỏi benchmark, bộ tìm 5 tín hiệu | LLM, chỉ dùng khi đo |
| `evaluate.json` | kết quả đo gần nhất | `evaluate.py` |

Chỉ các thí nghiệm dùng: `hyde.json`, `emb_dek21.npz`, `emb_granularity.npz`, `signals.json` (tín hiệu đã tính cho cả bộ câu
hỏi), `loc.json` và các `loc_*.json` còn lại (câu trả lời của LLM lọc trên bộ tìm 9 tín hiệu), `evaluate_9_tin_hieu.json`
(kết quả đo ngày 21/12/2026, trước khi bỏ 4 tín hiệu).

## Kết quả

Đo ngày 22/12/2026 trên 1.037 câu hỏi thật của benchmark. Benchmark đã làm sạch hai lần:

- loại 64 câu trùng với dữ liệu huấn luyện của vn-law-embedding (`data/benchmark/leaked_questions.csv`);
- bỏ 304 nhãn phụ của 213 câu nguồn thuvienphapluat (`data/benchmark/real_questions_removed_labels.csv`). Nhãn được gán
  tự động từ mọi Điều bài trả lời dẫn, mà bài của nguồn này có thêm các mục câu hỏi phụ do biên tập viên tự đặt (thời
  hiệu, tình tiết giảm nhẹ ...). Nhãn bị bỏ khi mọi chỗ dẫn Điều đó nằm trong mục có tiêu đề khác câu người dùng hỏi;
  các mục bị xếp là phụ đã được đọc tay. 15 câu hết nhãn nên bị loại.

Bốn dòng đầu cộng dồn tín hiệu với trọng số bằng nhau. Dòng cuối là cách hệ thống dùng.

| Cấu hình | MRR | P@1 | R@5 | R@10 | R@20 | R@25 |
|---|---|---|---|---|---|---|
| comBM25 | 0,591 | 0,494 | 0,553 | 0,614 | 0,686 | 0,708 |
| + embedding | 0,676 | 0,582 | 0,618 | 0,691 | 0,771 | 0,790 |
| + khái niệm | 0,714 | 0,603 | 0,676 | 0,763 | 0,832 | 0,847 |
| + doc2query | 0,691 | 0,565 | 0,669 | 0,757 | 0,831 | 0,847 |
| trọng số đã chốt | 0,709 | 0,595 | 0,684 | 0,769 | 0,833 | 0,852 |
| đi kèm: chèn hạng 11-20 | 0,709 | 0,595 | 0,684 | 0,769 | 0,838 | 0,857 |
| đi kèm đề cử + LLM lọc | 0,834 | 0,759 | 0,784 | 0,837 | 0,872 | 0,879 |

"Chèn hạng 11-20" không có LLM: giữ 10 Điều đầu, phần sau xếp lại theo điểm tìm cộng điểm kéo. Phần lớn mức tăng ở dòng
cuối là do LLM xếp lại (MRR 0,709 lên 0,834). doc2query làm giảm thứ hạng đầu nhưng giúp danh sách ứng viên đầy đủ hơn,
xem bảng bỏ tín hiệu bên dưới.

Riêng 145 câu có nhãn là Điều chung đã kiểm tay là thật (`data/benchmark/real_questions_extra_labels.csv`), chỉ chấm các Điều
chung đó:

| Cấu hình | MRR | P@1 | R@5 | R@10 | R@20 | R@25 |
|---|---|---|---|---|---|---|
| trọng số đã chốt | 0,278 | 0,145 | 0,413 | 0,495 | 0,606 | 0,628 |
| đi kèm: chèn hạng 11-20 | 0,280 | 0,145 | 0,413 | 0,495 | 0,627 | 0,639 |
| đi kèm đề cử + LLM lọc | 0,339 | 0,097 | 0,583 | 0,652 | 0,694 | 0,698 |

### Vì sao còn 5 tín hiệu

Bộ tìm từng có 9 tín hiệu. Bốn tín hiệu đã bỏ ngày 22/12/2026: `q_dek21` (model embedding thứ hai), `hyde_bm25` và
`hyde_emb` (đoạn giả làm Điều luật do LLM viết), `kn_bm25_rieng` (khớp chữ từng khái niệm riêng). Thí nghiệm
`signal_pruning`; chênh so với đủ 9 tín hiệu, * = khoảng tin cậy 95% không chứa 0. R@ứng viên là phần nhãn nằm trong 50
ứng viên đưa cho LLM lọc; Điều không vào danh sách này thì LLM không thể chọn.

| Trước LLM lọc, cả bộ | MRR | R@10 | R@50 | R@ứng viên |
|---|---|---|---|---|
| đủ 9 tín hiệu (giá trị) | 0,729 | 0,768 | 0,893 | 0,892 |
| còn 6: bỏ dek21, 2 HyDE | −0,033* | +0,001 | −0,007 | −0,004 |
| **còn 5: bỏ thêm kn_bm25_rieng** | −0,019* | +0,002 | +0,000 | +0,003 |
| còn 5: bỏ thêm dq_emb | −0,026* | −0,006 | −0,012* | −0,008 |
| còn 5: bỏ thêm kn_emb_rieng | −0,030* | −0,010 | −0,016* | −0,009* |
| còn 3: q_bm25, q_vn_law, kn_bm25 | +0,001 | −0,020* | −0,012* | −0,014* |

| Sau LLM lọc, 5 so với 9 tín hiệu | MRR | P@1 | R@5 | R@10 | R@20 | R@chọn |
|---|---|---|---|---|---|---|
| cả bộ | −0,004 | −0,008 | +0,002 | −0,001 | +0,003 | +0,001 |
| Điều chung | −0,006 | −0,034* | +0,055* | +0,037 | +0,023 | +0,036 |

Bỏ bốn tín hiệu làm thứ hạng đầu của bộ tìm kém đi, nhưng danh sách ứng viên không kém, và sau khi LLM xếp lại thì cả bộ
không chênh có ý nghĩa ở chỉ số nào. Tín hiệu để bỏ được chọn trên chính bộ câu hỏi này, và bộ 5 tín hiệu mới gọi LLM một
lần (bộ 9 là trung bình ba lần), nên kết luận chỉ là "bỏ đi không kém hơn".

### Bảng Điều đi kèm có giúp ở 5-10 Điều đầu không

Đo trên bộ tìm 9 tín hiệu, trước khi bỏ 4 tín hiệu.

Agent chỉ nhận các Điều LLM chọn (khoảng 7 Điều), nên câu hỏi đúng là R@5, R@10 sau bước lọc. Thí nghiệm `llm_filter`
gọi LLM 3 lần cho mỗi cách, lấy điểm trung bình mỗi câu, khoảng tin cậy 95% bằng bootstrap ghép cặp trên các câu
(21/12/2026, ~7,5 USD):

| So với đối chứng 50 Điều bộ tìm | R@5 | R@10 | R@20 | R@chọn |
|---|---|---|---|---|
| cả bộ, đề cử | −0,002 [−0,010; +0,006] | −0,001 [−0,009; +0,006] | +0,001 [−0,006; +0,007] | +0,002 [−0,006; +0,010] |
| Điều chung, đề cử | +0,016 [−0,030; +0,063] | +0,025 [−0,026; +0,077] | +0,030 [−0,021; +0,082] | +0,035 [−0,017; +0,088] |

Không chênh lệch nào có ý nghĩa thống kê. Bản đo trước (đối chứng chỉ có 35 ứng viên) cho R@10 Điều chung +0,063 có ý
nghĩa; phần lớn mức đó là do LLM được xem thêm 15 Điều, không riêng do bảng tra. Ghi thêm lý do đề cử vào dòng ứng viên
("tòa áp dụng X thì 64% áp dụng kèm Điều này") không giúp (R@10 Điều chung +0,000, 1 lần gọi).

Vì sao mức chênh nhỏ: trong 184 nhãn Điều chung của 145 câu, 109 nhãn đã nằm trong 35 Điều đầu của bộ tìm; 15 Điều bảng
tra đề cử chứa 20 nhãn (hạng 36-50 của bộ tìm chứa 11), và LLM giữ được trung bình 13,3 trong 20 nhãn đó (9 trong 11).
Bảng tra thêm được khoảng 4 nhãn đúng trên 145 câu, quá ít để phân biệt với dao động. Ở mức danh sách ứng viên, bảng tra
đưa R@50 Điều chung từ 0,662 lên 0,714 (+0,052 [−0,004; +0,109]), sát ngưỡng có ý nghĩa. Phần lớn nhãn Điều chung còn
lọt thì bảng tra không với tới: bản án không viện dẫn Điều đó, hoặc chỉ có cạnh từ Điều không liên quan tới câu hỏi.

## Thí nghiệm từng thành phần

Thư mục `experiments/` có mười thí nghiệm, mỗi file chạy riêng và so các phương án của một thành phần trên cùng bộ câu hỏi
thật (1.037 câu). Bảng in ra màn hình và cất ở `experiments/results/<tên>.json`. Mặc định không thí nghiệm nào gọi LLM: phần
LLM viết đọc từ `data/`. Các thí nghiệm 1-9 làm khi bộ tìm có 9 tín hiệu và vẫn chạy trên đủ 9 tín hiệu đó.

| | File | So cái gì | Hệ thống đang dùng |
|---|---|---|---|
| 1 | `bm25.py` | BM25 âm tiết, BM25 cặp âm tiết, comBM25 theo λ | λ = 0,4 |
| 2 | `chunking.py` | ngưỡng cắt chunk 150 / 300 / 600 / không cắt (chỉ đo khớp chữ) | 300 âm tiết |
| 3 | `embedding.py` | hai model embedding, riêng và gộp | vn_law |
| 4 | `hybrid.py` | gộp chữ và nghĩa bằng RRF; hằng số k | k = 60 |
| 5 | `query_expansion.py` | thêm khái niệm, HyDE, doc2query vào nền; từng tín hiệu một mình | khái niệm, doc2query |
| 6 | `fusion.py` | trọng số bằng nhau, trọng số đã chốt, bỏ từng tín hiệu | trọng số đã chốt |
| 7 | `companion.py` | bảng Điều đi kèm chưa có LLM: chèn hạng 11-20, đề cử 35 + 15 | đề cử 35 + 15 |
| 8 | `llm_filter.py` | LLM lọc trên 50 Điều bộ tìm, 35 + 15 đề cử, 35 + 15 đề cử có lý do; 3 lần gọi | 35 + 15 đề cử |
| 9 | `granularity.py` | chỉ mục có đủ khoản, điểm hay chỉ tên Điều | đủ khoản, điểm |
| 10 | `signal_pruning.py` | bỏ bớt tín hiệu, từ 9 xuống 5, trước và sau LLM lọc | 5 tín hiệu |

`common.py` là phần dùng chung (nạp câu hỏi, tính tín hiệu một lần, chấm, in và cất bảng); `extra_signals.py` giữ code của
bốn tín hiệu đã bỏ.

So với bản thí nghiệm của hệ cũ (đo khi bộ tìm còn 9 tín hiệu): bảng Điều đi kèm giống hệt. Trên 50
câu thử, 39 câu ra đúng 50 Điều đầu theo đúng thứ tự; 11 câu còn lại vẫn ra cùng 50 Điều, chỉ đổi thứ tự (10 câu từ hạng
21 trở xuống, 1 câu từ hạng 8). Chỉ mục mới dựng từ kho luật mới, có 8 Điều khác chữ so với kho cũ.
