# Việc của bạn: chạy nốt thí nghiệm bộ AI và bảng 2×2

Bạn ở thư mục gốc dự án `better-call-Saul` (Windows). Python: `.venv\Scripts\python.exe`.
Mọi thứ đã có sẵn trong `retrieval/ai_signals/`; các bước trước (viết lại, tách ý) đã chạy xong và **đã lưu cache**
trong `retrieval/ai_signals/data/`, nên chạy lại chỉ làm nốt phần còn thiếu. KHÔNG sửa code trừ khi bị lỗi thật.

## Bước 1 — tín hiệu + reranking Haiku cho 5.421 câu AI

```
.venv\Scripts\python.exe -W ignore -m retrieval.ai_signals > retrieval\ai_signals\data\log_b1.txt 2>&1
```

- Cần biến môi trường `ANTHROPIC_API_KEY` như các lần trước (script gọi Haiku qua API, có tiền).
- Script tự giữ trần **$8 cho cả việc** (đã tiêu khoảng $2,3; bước reranking ước khoảng $4,4). Nếu log báo vượt trần
  và dừng thì DỪNG, báo lại, không tự nâng trần.
- Bước mã hóa embedding chạy CPU, mất 10–20 phút mỗi lượt; cứ để chạy, đừng chạy hai lần song song.
- Xong khi có `retrieval/ai_signals/data/buoc_a.json` và `muc_ai.json`.

## Bước 2 — dò trọng số và bảng 2×2

```
.venv\Scripts\python.exe -W ignore -m retrieval.ai_signals.cross_check > retrieval\ai_signals\data\log_b2.txt 2>&1
```

- Không gọi API, không tốn tiền.
- Xong khi có `data/params_real.json`, `data/params_ai.json`, `data/bang_2x2.json`.

## Báo lại

Chi phí thật (từ `data/usage.json`), số câu lỗi, và nội dung `data/bang_2x2.json` (hàng: dò trên bộ nào; cột: chấm
trên bộ nào; các chỉ số P@1, P@3, P@5, R@3, R@5, R@10, R@20, R@50, MRR). Không commit, không sửa file nào ngoài
`retrieval/ai_signals/data/`.
