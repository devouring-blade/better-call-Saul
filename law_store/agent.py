"""Agent sửa đổi, dựng bằng LangGraph: Claude đọc một văn bản sửa đổi và gọi công cụ để tạo ĐỀ XUẤT sửa 4 bộ luật.

  model     init_chat_model, mặc định Claude Sonnet 5.5 (đổi bằng AGENT_MODEL trong .env)
  công cụ   6 hàm @tool trong tools.py
  đồ thị    hai nút: "model" gọi Claude, "cong_cu" chạy các công cụ Claude vừa gọi; lặp tới khi Claude không gọi nữa
Kết quả: data/2_proposals/<số hiệu>.json, chờ người duyệt (web.py).
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from pydantic import ValidationError

from law_store import store
from law_store.document import RE_DIEU, _dong_ngoac, _mo_ngoac
from law_store.tools import BO_LUAT, PhienSua

MODEL = "claude-sonnet-5-5"          # đổi bằng AGENT_MODEL trong .env
GIA = (2.0, 10.0)                    # USD / 1 triệu token vào, ra (Sonnet 5.5); đọc cache 0,1x, ghi cache 1,25x
SO_VONG = 80
HE_THONG = f"""Bạn cập nhật kho luật Việt Nam. Kho có 4 bộ luật:
{chr(10).join(f"- {so}: {ten}" for so, ten in BO_LUAT.items())}

Người dùng đưa một văn bản (luật, nghị quyết) đã đánh số dòng [n]. Hãy tìm MỌI chỉ dẫn trong đó làm thay đổi 4 bộ luật
trên và gọi công cụ cho từng chỉ dẫn. Bỏ qua chỉ dẫn sửa luật khác hoặc sửa các bộ luật cũ (1999, 2003, 2004, 2005).

Cách chọn công cụ:
- "Sửa đổi, bổ sung Điều X như sau" → thay (cả Điều). "Bổ sung Điều 217a vào sau Điều 217" → thay với dieu="217a".
- "Sửa đổi, bổ sung khoản 2 Điều X" → thay khoan="2". "Sửa đổi điểm a khoản 1" → thay khoan="1", diem="a".
  Một chỉ dẫn sửa nhiều khoản, nhiều điểm → gọi thay riêng cho từng khoản, từng điểm với đúng các dòng của nó.
- "Bổ sung khoản 2a vào sau khoản 2" → chen khoan="2". "Bổ sung điểm e vào khoản 1" → chen khoan="1".
  "Bổ sung điểm a1 vào sau điểm a khoản 1" → chen khoan="1", diem="a".
- "Bãi bỏ Điều / khoản / điểm" → bai_bo. "Bãi bỏ chương XII" → bai_bo với chuong="XII", không tự đoán dải Điều.
- "Thay cụm từ A bằng cụm từ B", "bỏ cụm từ A" (moi=""), "bổ sung cụm từ B vào sau cụm từ A" (cu="A", moi="A B"),
  sửa đoạn mở đầu của khoản → thay_cum_tu; sửa tên điều → thay_cum_tu với ten_dieu=true. Chép cụm từ đúng từng chữ.
  Một chỉ dẫn liệt kê nhiều vị trí (nhiều Điều, khoản, "đoạn 1", "đoạn 2") thì phải xử lý đủ từng vị trí.
- Văn bản đổi ngày bắt đầu có hiệu lực của chính bộ luật → doi_ngay.

Chữ luật mới: chỉ đưa số dòng dong_tu..dong_den, từ dòng mở ngoặc kép “ đến dòng đóng ngoặc kép ” của đoạn được chép.
Không đưa dòng chỉ dẫn vào khoảng đó. chi_dan là số dòng của câu chỉ dẫn (ví dụ dòng "3. Sửa đổi, bổ sung khoản 2 Điều 173 như sau:").
Số Điều, khoản, điểm đưa dạng "173", "2a", "đ" (không kèm chữ Điều, khoản, điểm).
Gọi nhiều công cụ trong một lượt khi được. Công cụ báo lỗi thì dùng doc_dieu xem Điều hiện tại rồi gọi lại cho đúng.
Xong hết thì trả lời ngắn: đã xử lý bao nhiêu chỉ dẫn, chỉ dẫn nào không xử lý được và vì sao."""

# Một Điều của văn bản sửa đổi là "liên quan" khi có dòng vừa nêu tên một trong 4 bộ luật vừa nói tới việc sửa.
_RE_TEN = re.compile(r"Bộ luật (?:Hình sự|Dân sự|Tố tụng hình sự|Tố tụng dân sự)|" + "|".join(BO_LUAT), re.I)
_RE_SUA = re.compile(r"sửa đổi|bổ sung|bãi bỏ|thay thế|thay (?:cụm )?từ|bỏ (?:cụm )?từ|hiệu lực", re.I)


def de_bai(dong: list[str]) -> str:
    """Văn bản đánh số dòng [n], chỉ giữ phần mở đầu và các Điều liên quan tới 4 bộ luật."""
    moc, trong_ngoac = [], False          # dòng mở đầu từng Điều của chính văn bản (không tính Điều nằm trong ngoặc kép)
    for i, s in enumerate(dong):
        if trong_ngoac:
            trong_ngoac = not _dong_ngoac(s)
        elif _mo_ngoac(s):
            trong_ngoac = True
        elif RE_DIEU.match(s):
            moc.append(i)
    doan = [(0, moc[0] if moc else len(dong))] + list(zip(moc, moc[1:] + [len(dong)]))
    out = []
    for n, (a, b) in enumerate(doan):
        if n == 0 or any(_RE_TEN.search(s) and _RE_SUA.search(s) for s in dong[a:b]):
            out += [f"[{i + 1}] {dong[i]}" for i in range(a, b)]
        else:
            out.append(f"(lược {b - a} dòng: {dong[a][:80]})")
    return "\n".join(out)


def nap_env() -> None:
    """Đưa ANTHROPIC_API_KEY và AGENT_MODEL trong .env vào biến môi trường."""
    tep = Path(__file__).resolve().parent.parent / ".env"
    if tep.is_file():
        for s in tep.read_text(encoding="utf-8-sig").splitlines():
            k, dau, v = s.partition("=")
            if dau and k.strip() in ("ANTHROPIC_API_KEY", "AGENT_MODEL"):
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


def dung_do_thi(model, cong_cu: list, in_ra=print):
    """Đồ thị LangGraph của agent:  START -> model -> (có gọi công cụ?) -> cong_cu -> model -> ... -> END.

    Không dùng nút công cụ dựng sẵn của LangGraph vì nó chạy các công cụ song song; ở đây lệnh sau phải thấy kết quả
    của lệnh trước trên cùng một Điều, nên nút cong_cu chạy lần lượt theo đúng thứ tự Claude gọi.
    """
    theo_ten = {c.name: c for c in cong_cu}
    model = model.bind_tools(cong_cu)

    def goi_model(state: MessagesState) -> dict:
        tin = [SystemMessage(HE_THONG), *state["messages"]]
        tra_loi = model.invoke(tin, cache_control={"type": "ephemeral"})         # cache phần đầu giống nhau giữa các vòng
        if tra_loi.response_metadata.get("stop_reason") == "refusal":
            raise RuntimeError("model từ chối xử lý văn bản này")
        return {"messages": [tra_loi]}

    def chay_cong_cu(state: MessagesState) -> dict:
        ket_qua = []
        for goi in state["messages"][-1].tool_calls:
            try:
                ket_qua.append(theo_ten[goi["name"]].invoke(goi))                 # trả về một ToolMessage
            except (store.LoiLenh, ValidationError, KeyError, IndexError, TypeError) as e:
                ket_qua.append(ToolMessage(f"LỖI: {e}", tool_call_id=goi["id"], name=goi["name"], status="error"))
        so_loi = sum(1 for k in ket_qua if k.status == "error")
        in_ra(f"   {len(ket_qua)} lần gọi công cụ, {so_loi} lỗi")
        return {"messages": ket_qua}

    def re_nhanh(state: MessagesState) -> str:
        return "cong_cu" if state["messages"][-1].tool_calls else END

    do_thi = StateGraph(MessagesState)
    do_thi.add_node("model", goi_model)
    do_thi.add_node("cong_cu", chay_cong_cu)
    do_thi.add_edge(START, "model")
    do_thi.add_conditional_edges("model", re_nhanh, ["cong_cu", END])
    do_thi.add_edge("cong_cu", "model")
    return do_thi.compile()


def _chi_phi(cac_tin: list) -> tuple[dict, float]:
    """Cộng token của mọi lần gọi model và quy ra USD."""
    token = {"vao": 0, "ghi_cache": 0, "doc_cache": 0, "ra": 0}
    for m in cac_tin:
        if isinstance(m, AIMessage) and m.usage_metadata:
            u = m.usage_metadata
            chi_tiet = u.get("input_token_details") or {}
            doc_cache = chi_tiet.get("cache_read") or 0
            ghi_cache = sum(chi_tiet.get(k) or 0
                            for k in ("cache_creation", "ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"))
            token["vao"] += u["input_tokens"] - doc_cache - ghi_cache              # input_tokens của LangChain gồm cả cache
            token["ghi_cache"] += ghi_cache
            token["doc_cache"] += doc_cache
            token["ra"] += u["output_tokens"]
    token_vao = token["vao"] + 1.25 * token["ghi_cache"] + 0.1 * token["doc_cache"]     # quy về giá token vào
    return token, round(token_vao * GIA[0] / 1e6 + token["ra"] * GIA[1] / 1e6, 4)


def chay(path: str | Path, in_ra=print, model=None) -> dict:
    """Chạy agent trên một văn bản sửa đổi, lưu đề xuất, trả văn bản kèm lệnh và chi phí.
    model: để trống thì dùng Claude; bài kiểm thử đưa model giả vào đây."""
    nap_env()
    phien = PhienSua(path)
    vb = phien.vb
    ten_model = os.environ.get("AGENT_MODEL", MODEL)
    if model is None:                                    # streaming: câu trả lời dài không bị ngắt giữa chừng
        model = init_chat_model(ten_model, model_provider="anthropic", max_tokens=32000, streaming=True)
    do_thi = dung_do_thi(model, phien.cong_cu(), in_ra)
    de = f"Văn bản {vb['so_hieu']} - {vb['ten']} (hiệu lực {vb['ngay_hieu_luc']}):\n\n" + de_bai(phien.dong)
    ket_qua = do_thi.invoke({"messages": [("user", de)]}, {"recursion_limit": 2 * SO_VONG + 1})
    cac_tin = ket_qua["messages"]
    token, usd = _chi_phi(cac_tin)
    ket_luan = [m.text for m in cac_tin if isinstance(m, AIMessage) and m.text]
    vb["agent"] = {"model": ten_model, "token": token, "usd": usd, "ket_luan": ket_luan[-1] if ket_luan else ""}
    store.ghi(store.DE_XUAT, vb)
    return vb
