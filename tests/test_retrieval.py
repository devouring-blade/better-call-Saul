"""Tầng truy xuất: gọi LLM qua LangChain, bước lọc và cách pipeline xử lý khi LLM hỏng. Model giả, không gọi API."""
import json
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from retrieval import filter, llm, pipeline
from retrieval.search import embedding
from retrieval.search.searcher import rrf

DIEU = {m: {"tieu_de": f"Tên {m}", "noi_dung": "chữ " * 60} for m in ("BLHS - 173", "BLHS - 51", "BLDS - 584")}


def llm_tra(monkeypatch, *cau_tra_loi: str, ly_do_dung: str = "end_turn") -> None:
    tin = [AIMessage(x, response_metadata={"stop_reason": ly_do_dung},
                     usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}) for x in cau_tra_loi]
    monkeypatch.setattr(llm, "_model", lambda: GenericFakeChatModel(messages=iter(tin)))


def test_loc_giu_thu_tu_va_bo_ma_la(monkeypatch):
    llm_tra(monkeypatch, 'Đây: {"chon": ["BLHS - 51", " BLHS - 173 ", "BLHS - 999", "BLHS - 51"]}')
    assert filter.loc("Tôi trộm xe", list(DIEU), DIEU) == ["BLHS - 51", "BLHS - 173"]


@pytest.mark.parametrize("tra_loi, ly_do_dung", [('{"chon": "BLHS - 173"}', "end_turn"), ("không có JSON", "end_turn"),
                                                 ("{hỏng}", "end_turn"), ('{"chon": ["BLHS - 173"]}', "refusal")])
def test_tra_loi_sai_dang_hoac_tu_choi_thi_khong_chon_gi(monkeypatch, tra_loi, ly_do_dung):
    llm_tra(monkeypatch, tra_loi, ly_do_dung=ly_do_dung)
    assert filter.loc("Tôi trộm xe", list(DIEU), DIEU) == []


def test_chay_chi_goi_llm_cho_khoa_con_thieu(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "DATA", tmp_path)
    (tmp_path / "thu.json").write_text('{"a": {"chon": ["1"]}}', encoding="utf-8")
    viec = {"a": "đã có", "b": "còn thiếu"}
    assert list(llm.chay("thu", "nhắc", filter.TraLoi, viec)) == ["a"]                        # mặc định không gọi LLM
    llm_tra(monkeypatch, '{"chon": ["2"]}')                                                   # chỉ một câu trả lời
    kq = llm.chay("thu", "nhắc", filter.TraLoi, viec, goi=True)
    assert {k: x.chon for k, x in kq.items()} == {"a": ["1"], "b": ["2"]}
    assert json.loads((tmp_path / "thu.json").read_text(encoding="utf-8"))["b"] == {"chon": ["2"]}


def test_pipeline_khong_loc_duoc_thi_dung_ket_qua_tim(monkeypatch):
    tim_duoc = [f"BLHS - {i}" for i in range(168, 218)]                  # nhóm Điều có nhiều bản án

    class BoTimGia:
        def tim(self, cau_hoi, khai_niem=None):
            return [(m, 1 / i) for i, m in enumerate(tim_duoc, 1)]

    def loi(*a):
        raise ConnectionError

    monkeypatch.setattr(pipeline, "bo_tim", BoTimGia)
    monkeypatch.setattr(pipeline, "dieu_hien_hanh", dict)
    monkeypatch.setattr(filter, "loc", loi)
    kq = pipeline.truy_xuat("Tôi trộm xe")
    assert not kq.da_loc and kq.chon == tim_duoc[:10]
    assert len(kq.ung_vien) == 50 and [x["nguon"] for x in kq.ung_vien[35:]] == ["di_kem"] * 15
    monkeypatch.setattr(filter, "loc", lambda cau, ung_vien, dieu: ung_vien[3:5])
    assert pipeline.truy_xuat("Tôi trộm xe").chon == tim_duoc[3:5]


def test_rrf_cong_diem_theo_hang_va_trong_so():
    diem = rrf({"a": [2, 0], "b": [0], "la": [1]}, {"a": 1, "b": 2}, so_dieu=3)
    assert diem.tolist() == pytest.approx([1 / 62 + 2 / 61, 0, 1 / 61])


def test_hai_luong_cung_tim_khong_ma_hoa_lai_vector_da_cat(monkeypatch, tmp_path):
    """Agent hay gọi hai lệnh tìm song song: lệnh thứ hai phải chờ đọc xong file vector, không được tưởng là chưa có."""
    monkeypatch.setattr(embedding, "DATA", tmp_path)
    da_chay, doc_file = [], np.load
    monkeypatch.setattr(embedding.MoHinh, "chay", lambda self, van_ban: da_chay.append(van_ban) or np.ones((len(van_ban), 2)))
    embedding.MoHinh("thu", "", 512).ma_hoa(["điều một", "điều hai"])                               # cất hai vector ra file
    da_chay.clear()
    monkeypatch.setattr(embedding.np, "load", lambda f: time.sleep(0.3) or doc_file(f))        # đọc file mất một lúc
    m = embedding.MoHinh("thu", "", 512)
    with ThreadPoolExecutor(2) as hai_luong:
        kq = list(hai_luong.map(m.ma_hoa, [["điều một", "điều hai"]] * 2))
    assert da_chay == [] and all(x.shape == (2, 2) for x in kq)


def test_claude_khong_tra_loi_thi_buoc_loc_bo_cuoc(monkeypatch, claude_im_lang):
    monkeypatch.setattr(llm, "CHO", 1, raising=False)

    def loc():
        try:
            return filter.loc("Tôi trộm xe", list(DIEU), DIEU)
        except Exception as e:                              # pipeline bắt lỗi này rồi dùng thẳng kết quả tìm
            return type(e).__name__
    assert claude_im_lang(loc) == "AnthropicTimeoutError"
