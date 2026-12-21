"""Agent sửa đổi của kho luật, chạy với model giả (không gọi API)."""
from pathlib import Path

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from law_builder import store
from law_builder.amend import graph, prompt, session, tools

VAN_BAN = next((store.DAU_VAO / "amendments").glob("13-2022-QH15*"))   # Luật sửa một Điều của BLTTDS


class ModelGia(BaseChatModel):
    """Trả lần lượt các câu trả lời soạn sẵn, thay cho Claude."""
    kich_ban: list

    @property
    def _llm_type(self) -> str:
        return "gia"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(generations=[ChatGeneration(message=self.kich_ban.pop(0))])


def _goi(ten: str, so: int, **tham_so) -> dict:
    return {"name": ten, "args": {"bo_luat": "92/2015/QH13", **tham_so}, "id": f"goi_{so}", "type": "tool_call"}


def test_agent_ghi_dung_lenh_va_bao_loi_cho_model(monkeypatch):
    da_ghi = []
    monkeypatch.setattr(store, "ghi", lambda loai, vb: da_ghi.append((loai, vb)))      # không ghi đè đề xuất thật
    token = {"input_tokens": 1000, "output_tokens": 50, "total_tokens": 1050,
             "input_token_details": {"cache_read": 600, "cache_creation": 300}}
    model = ModelGia(kich_ban=[
        AIMessage("", usage_metadata=token, tool_calls=[
            _goi("thay", 1, dieu="135", dong_tu=427, dong_den=428, chi_dan=426),      # đúng
            _goi("thay", 2, dieu="135", dong_tu=9000, dong_den=9001, chi_dan=426),    # số dòng không có
            _goi("thay", 3, dieu="135", dong_tu="hai", dong_den=428, chi_dan=426),    # sai kiểu
        ]),
        AIMessage("Đã xử lý 1 chỉ dẫn."),
    ])
    bao = []
    vb = graph.chay(VAN_BAN, in_ra=bao.append, model=model)

    that = store.doc(store.DE_XUAT, "13/2022/QH15")
    assert vb["lenh"] == that["lenh"]                    # ra đúng lệnh đang nằm trong 2_proposals
    assert bao == ["   3 lần gọi công cụ, 2 lỗi"]
    assert vb["agent"]["ket_luan"] == "Đã xử lý 1 chỉ dẫn."
    assert vb["agent"]["token"] == {"vao": 100, "ghi_cache": 300, "doc_cache": 600, "ra": 50}
    assert da_ghi == [(store.DE_XUAT, vb)]


def test_sau_cong_cu_co_dung_ten_va_tham_so_bat_buoc():
    cong_cu = {c.name: c.tool_call_schema.model_json_schema() for c in tools.tao_cong_cu(session.PhienSua(VAN_BAN))}
    assert list(cong_cu) == ["doc_dieu", "thay", "chen", "bai_bo", "thay_cum_tu", "doi_ngay"]
    assert sorted(cong_cu["thay"]["required"]) == ["bo_luat", "chi_dan", "dieu", "dong_den", "dong_tu"]
    assert cong_cu["thay"]["properties"]["bo_luat"]["enum"] == list(prompt.BO_LUAT)
