"""Agent LangGraph với model giả: gọi công cụ, trả lời, nhớ qua checkpointer, quên khi xóa."""
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import db, lawyer


class ModelGia(GenericFakeChatModel):
    def bind_tools(self, tools, **kw):
        return self


def luat_su(tmp_path, monkeypatch, cac_tra_loi):
    monkeypatch.setattr(db, "DUONG_DAN", tmp_path / "app.db")
    monkeypatch.setattr(lawyer, "init_chat_model", lambda *a, **k: ModelGia(messages=iter(cac_tra_loi)))
    return lawyer.LuatSu()


def test_goi_cong_cu_roi_tra_loi_va_nho(tmp_path, monkeypatch):
    goi = {"name": "tinh_ngay", "args": {"ngay_bat_dau": "2026-01-01", "so_luong": 3, "don_vi": "thang"}, "id": "g1"}
    ls = luat_su(tmp_path, monkeypatch, [AIMessage("", tool_calls=[goi]), AIMessage("Hạn là 01/04/2026."),
                                         AIMessage("Như đã nói ở trên.")])
    su = list(ls.tra_loi(1, "Ba tháng sau ngày 01/01/2026 là ngày nào?"))
    assert [s["loai"] for s in su] == ["cong_cu", "ket_qua", "tra_loi"]
    assert su[0]["id"] == su[1]["id"] == "g1"                                                  # giao diện ghép kết quả với lần gọi
    assert su[0]["ten"] == "tinh_ngay" and su[1]["loi"] is False and su[2]["noi_dung"] == "Hạn là 01/04/2026."

    list(ls.tra_loi(1, "Nhắc lại giúp tôi", truoc=[("user", "không được dùng vì thread đã có trí nhớ")]))
    tin = ls.agent().get_state({"configurable": {"thread_id": "1"}}).values["messages"]
    assert [m.type for m in tin] == ["human", "ai", "tool", "ai", "human", "ai"]                # nhớ cả kết quả công cụ

    ls.quen(1)
    assert not ls.agent().get_state({"configurable": {"thread_id": "1"}}).values


def test_thread_moi_duoc_nhac_cac_luot_cu(tmp_path, monkeypatch):
    ls = luat_su(tmp_path, monkeypatch, [AIMessage("Vâng.")])
    list(ls.tra_loi(7, "Hỏi tiếp", truoc=[("user", "Câu cũ"), ("assistant", "Trả lời cũ")]))
    tin = ls.agent().get_state({"configurable": {"thread_id": "7"}}).values["messages"]
    assert [m.content for m in tin] == ["Câu cũ", "Trả lời cũ", "Hỏi tiếp", "Vâng."]


def test_dau_vao_sai_thi_model_duoc_bao_loi_de_sua(tmp_path, monkeypatch):
    sai_kieu = {"name": "muc_luc", "args": {"bo_luat": "blhs"}, "id": "g1"}                     # không thuộc 4 mã bộ luật
    sai_ngay = {"name": "tinh_ngay", "args": {"ngay_bat_dau": "31/01/2026"}, "id": "g2"}       # ngày sai định dạng
    ls = luat_su(tmp_path, monkeypatch, [AIMessage("", tool_calls=[sai_kieu, sai_ngay]), AIMessage("Xin lỗi, tôi gọi lại.")])
    su = list(ls.tra_loi(3, "Mục lục BLHS"))
    ket_qua = sorted((s["ten"], s["loi"]) for s in su if s["loai"] == "ket_qua")               # hai công cụ chạy song song
    assert ket_qua == [("muc_luc", True), ("tinh_ngay", True)]
    assert su[-1] == {"loai": "tra_loi", "noi_dung": "Xin lỗi, tôi gọi lại."}                  # lượt trả lời không bị hỏng


def test_claude_khong_tra_loi_thi_bao_loi_thay_vi_cho_mai(tmp_path, monkeypatch, claude_im_lang):
    monkeypatch.setattr(db, "DUONG_DAN", tmp_path / "app.db")
    monkeypatch.setattr(lawyer, "CHO", 1, raising=False)
    su = claude_im_lang(lambda: list(lawyer.LuatSu().tra_loi(5, "Tôi hỏi")))
    assert [s["loai"] for s in su] == ["loi"] and "chưa trả lời" in su[0]["noi_dung"]
