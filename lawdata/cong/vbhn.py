"""Cổng văn bản hợp nhất (VBHN): nạp VBHN để chấm kho, không đổi Điều luật nào.

  python -m lawdata.cong vbhn --so-hieu 135/VBHN-VPQH
  python -m lawdata.cong vbhn --tat-ca

Việc đọc và chấm nằm ở lawdata/kiem_chung/doi_chieu_vbhn.py; cổng này chỉ là lối vào cùng khuôn với các cổng khác.
"""
from lawdata.kiem_chung.doi_chieu_vbhn import main  # noqa: F401
