"""LLM chỉ ra dòng, code cắt chữ và kiểm (lawdata/nap/llm_doc.py). LLM giả, không gọi mạng."""
from datetime import date

from lawdata.nap import llm_doc as L

DONG = ["LUẬT", "SỬA ĐỔI, BỔ SUNG MỘT SỐ ĐIỀU CỦA BỘ LUẬT TỐ TỤNG HÌNH SỰ", "Điều 1. Sửa đổi Bộ luật Tố tụng hình sự",
        "1. Sửa đổi khoản 1 Điều 3 theo cách viết lạ:", "“1. Nội dung mới.”.", "2. Điều 5 không còn áp dụng nữa.",
        "Điều 2. Hiệu lực thi hành", "Luật này có hiệu lực thi hành từ ngày 01 tháng 7 năm 2027."]


def _lenh(**kw):
    return {"loai": "sua_doi", "bo_luat": "101/2015/QH13", "vi_tri": ["khoản 1 Điều 3"], "cau": "D4", "noi_dung": ["D5", "D5"],
            "neo": None, "cum_tu_cu": None, "cum_tu_moi": None, "ngu_canh": None, "ngay": "2027-07-01", "dong_ngay": "D8"} | kw


def test_llm_doc(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "THU_MUC_DA_DOC", tmp_path)
    monkeypatch.setattr(L, "cau_hinh", lambda: {"LLM_MODEL": "gia"})
    gui = []
    monkeypatch.setattr(L, "goi", lambda he, p: gui.append(p) or {"lenh": [
        _lenh(), _lenh(loai="bai_bo", vi_tri=["Điều 5"], cau="D6", noi_dung=None),
        _lenh(bo_luat="1/2000/QH10")]})
    L.doc_bang_llm("9/2027/QH16", DONG)
    L.doc_bang_llm("9/2027/QH16", DONG)
    assert len(gui) == 1, "đọc rồi thì không gọi lại"
    a, b = L.hang_tu_llm("9/2027/QH16", DONG)
    assert a["ngay_hieu_luc"] == date(2027, 7, 1) and a["tho"].vi_tri == "khoản 1 Điều 1"
    assert a["lenh"][0]["noi_dung"] == "1. Nội dung mới." and a["lenh"][0]["dich"][0]["so_dieu"] == "3"
    assert b["lenh"][0]["loai_lenh"] == "bai_bo"


def test_llm_bia_thi_bao_do(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "THU_MUC_DA_DOC", tmp_path)
    monkeypatch.setattr(L, "cau_hinh", lambda: {"LLM_MODEL": "gia"})
    for sai in ({"ngay": "2029-01-01"}, {"noi_dung": ["D50", "D51"]}, {"loai": "thay_cum_tu", "cum_tu_cu": "bịa", "cum_tu_moi": "x"}):
        monkeypatch.setattr(L, "goi", lambda he, p: {"lenh": [_lenh(**sai)]})
        L.tep_da_doc("9/2027/QH16").unlink(missing_ok=True)
        L.doc_bang_llm("9/2027/QH16", DONG)
        assert L.hang_tu_llm("9/2027/QH16", DONG)[0]["trang_thai"] == "khong_nhan_dien"
