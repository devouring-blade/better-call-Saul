"""Các công cụ của agent luật sư (LangChain). Mỗi công cụ là một hàm gắn @tool: tên hàm là tên công cụ, docstring là lời
tả gửi cho model, đầu vào theo schema ở schemas.py.

  schemas.py    đầu vào của cả 12 công cụ
  search.py     tìm Điều luật cho một vấn đề                      (retrieval/)
  articles.py   đọc Điều tại một ngày, lịch sử, so hai bản, mục lục   (law_builder/)
  related.py    Điều dẫn chiếu, Điều tòa hay áp dụng kèm          (retrieval/)
  guidance.py   tìm và đọc nghị quyết hướng dẫn                   (law_builder/)
  calculate.py  tính ngày, tính lãi
  document.py   xuất văn bản ra Word
  shared.py     phần dùng chung

Tìm trên web (WEB) là công cụ chạy phía Anthropic, LangChain chuyển nguyên mô tả cho model; chỉ tìm trong vài trang pháp
luật chính thống, dùng cho văn bản ngoài bốn bộ luật.
"""
from agent.tools.articles import doc_dieu_luat, lich_su_dieu_luat, muc_luc, so_sanh_dieu
from agent.tools.calculate import tinh_lai, tinh_ngay
from agent.tools.document import soan_van_ban
from agent.tools.guidance import doc_van_ban_huong_dan, tim_van_ban_huong_dan
from agent.tools.related import dieu_di_kem, dieu_lien_quan
from agent.tools.search import tim_dieu_luat

TRANG_WEB = ["thuvienphapluat.vn", "vbpl.vn", "luatvietnam.vn", "chinhphu.vn", "anle.toaan.gov.vn", "toaan.gov.vn",
             "quochoi.vn", "moj.gov.vn"]
WEB = {"type": "web_search_20260318", "name": "web_search", "max_uses": 5, "allowed_domains": TRANG_WEB}

CONG_CU = [tim_dieu_luat, doc_dieu_luat, lich_su_dieu_luat, so_sanh_dieu, dieu_lien_quan, dieu_di_kem, muc_luc,
           tim_van_ban_huong_dan, doc_van_ban_huong_dan, tinh_ngay, tinh_lai, soan_van_ban, WEB]
