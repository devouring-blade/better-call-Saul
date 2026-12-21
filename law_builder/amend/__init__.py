"""Bước 2: agent sửa đổi. Claude đọc một văn bản sửa đổi và gọi công cụ để tạo lệnh sửa 4 bộ luật.

  prompt.py   lời dặn cho Claude và cách soạn đề bài (văn bản đánh số dòng)
  tools.py    6 công cụ @tool mà Claude gọi
  session.py  một lần xử lý một văn bản: kiểm tra và áp thử từng lệnh Claude gọi
  graph.py    đồ thị LangGraph (model <-> công cụ), hàm chay() và tính tiền
"""
