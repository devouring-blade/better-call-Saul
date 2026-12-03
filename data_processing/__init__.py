"""Tầng 1: dựng kho luật theo thời gian, 4 bước riêng.

  b1_goc        nạp bộ luật gốc: lấy thông tin, cắt Điều / khoản / điểm
  b2_sua_doi    nạp văn bản sửa đổi: đọc chỉ dẫn thành lệnh (câu khó thì LLM), áp vào bản gốc -> lịch sử từng Điều
  b3_huong_dan  nạp văn bản hướng dẫn: gắn vào các Điều nó hướng dẫn
  b4_doi_chieu  nạp văn bản hợp nhất: chấm kết quả bước 2 với bản hợp nhất chính thức

  doc.py, thong_tin.py, cat.py, van_ban.py, kho.py   đọc file, lấy thông tin, cắt Điều, kho JSON (dùng chung cho 4 bước)
  tra_cuu.py    hàm đọc kho cho tầng 2
"""
