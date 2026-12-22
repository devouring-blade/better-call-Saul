"""Bước 2 - tìm Điều luật khớp câu hỏi.

  bm25.py       khớp chữ
  embedding.py  khớp nghĩa: mã hóa chunk (cất sẵn) và câu hỏi (lúc tìm)
  searcher.py   5 tín hiệu, gộp bằng RRF
  concepts.py   khái niệm pháp lý của câu hỏi do LLM viết (chỉ dùng khi đo; khi trả lời, agent tự viết)
"""
