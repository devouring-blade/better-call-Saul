"""Bước 3: kho luật theo thời gian. Bên ngoài dùng `from law_builder import store` rồi gọi store.<tên>.

  files.py     đọc, ghi file JSON; đường dẫn dữ liệu
  commands.py  5 loại lệnh sửa và cách áp một lệnh vào một Điều
  builder.py   áp lệnh theo ngày hiệu lực, dựng các bản của từng Điều
  lookup.py    tra cứu: Điều tại một ngày, lịch sử, văn bản hướng dẫn
"""
from law_builder.store.builder import _mo, dung, dung_kho, trang_thai
from law_builder.store.commands import LoiLenh, ap_lenh, thu_tu
from law_builder.store.files import CHO, DAU_VAO, DE_XUAT, DUYET, GOC, HUONG_DAN, KHO, THU_MUC, TU_CHOI, doc, ghi, tat_ca
from law_builder.store.lookup import cac_dieu, hom_nay, huong_dan, lay_dieu, lich_su, tai_ngay
