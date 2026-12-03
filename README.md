# Hệ thống hỏi đáp luật có khả năng cập nhật theo thời gian

Đồ án gồm hai tầng:

- **Tầng 1 — xử lý dữ liệu, kho luật theo thời gian** ([data_processing/](data_processing/README.md)): nạp 4 bộ luật gốc (BLHS, BLTTHS, BLDS, BLTTDS 2015),
  áp dần các văn bản sửa đổi (câu khó thì nhờ LLM), gắn văn bản hướng dẫn vào từng Điều, dùng văn bản hợp nhất để chấm
  chất lượng. Dữ liệu là các file JSON trong `data_processing/kho/`, không cần database.
- **Tầng 2 — truy xuất, hỏi đáp** (`retrieval/`, `benchmark/`): đang làm.

## Chạy

Cần Python 3.13 (môi trường `.venv` có sẵn; tạo lại: `uv venv .venv -p 3.13` rồi
`uv pip install -p .venv/Scripts/python.exe -r requirements.txt`).

Dựng lại toàn bộ kho từ `data_raw/` (khoảng 30 giây):

```powershell
.venv\Scripts\python.exe -m data_processing tat_ca
```

Mở giao diện xem dữ liệu, nạp văn bản mới: http://127.0.0.1:8001

```powershell
.venv\Scripts\python.exe -m data_processing.web
```

Kiểm thử:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

LLM (chỉ dùng cho chỉ dẫn sửa đổi mà code không hiểu) cấu hình trong `.env`: `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`.

## Thư mục

| Thư mục | Nội dung |
|---|---|
| `data_raw/` | văn bản gốc: `bo_luat/`, `sua_doi/`, `huong_dan/`, `vbhn/<bộ luật>/`, `hoi_dap/`, `an_le/` |
| `data_processing/` | tầng 1: `b1_goc/`, `b2_sua_doi/`, `b3_huong_dan/`, `b4_doi_chieu/`, các file dùng chung (`doc.py`, `thong_tin.py`, `cat.py`, `van_ban.py`, `kho.py`), `web/`, `kho/` (sinh ra) |
| `benchmark/` | bộ câu hỏi đánh giá truy xuất: `python -m benchmark` → `benchmark/benchmark.csv` (câu hỏi + các Điều phải tìm ra), xem [benchmark/README.md](benchmark/README.md) |
| `retrieval/` | tầng 2 |
| `docs/` | báo cáo |
| `tests/` | kiểm thử |
