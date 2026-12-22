"""Bước 1 - chuẩn bị, chạy một lần khi kho luật đổi (python -m retrieval index).

  chunk.py            cắt Điều hiện hành thành chunk
  doc2query.py        LLM viết sẵn câu hỏi đời thường cho từng Điều
  companion_table.py  bản án -> bảng "Điều đi kèm"
Vector của chunk và của câu doc2query do search/embedding.py mã hóa.
"""
