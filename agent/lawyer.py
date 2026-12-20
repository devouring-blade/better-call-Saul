"""Agent luật sư, dựng bằng LangGraph: một agent ReAct (model gọi công cụ, đọc kết quả, lặp tới khi trả lời xong).

  model         init_chat_model, mặc định Claude Sonnet 5.5 của Anthropic (đổi bằng AGENT_MODEL trong .env)
  công cụ       tools.CONG_CU: 12 công cụ chạy tại máy và công cụ tìm web chạy phía Anthropic
  trí nhớ       checkpointer SQLite của LangGraph, mỗi cuộc trò chuyện một thread; nằm chung file với db.py
  middleware    cache lời nhắc hệ thống; tự chạy tiếp khi lượt tìm web bị tạm dừng
Khóa API đọc từ biến môi trường hoặc .env (ANTHROPIC_API_KEY).
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import date
from pathlib import Path

import anthropic
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_anthropic.middleware import AnthropicPauseTurnMiddleware, AnthropicPromptCachingMiddleware
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError

from agent import db, tools

GOC = Path(__file__).resolve().parent.parent
SO_VONG = 30  # số lần gọi model tối đa trong một lượt trả lời

HE_THONG = """Bạn là luật sư Việt Nam giàu kinh nghiệm, tư vấn cho người dân về hình sự, dân sự và tố tụng. Bạn làm việc
với kho luật của hệ thống: Bộ luật Hình sự 2015, Bộ luật Tố tụng hình sự 2015, Bộ luật Dân sự 2015, Bộ luật Tố tụng
dân sự 2015 (kèm lịch sử sửa đổi từng Điều) và các Nghị quyết hướng dẫn của Hội đồng Thẩm phán TANDTC. Kho không có
các bộ luật cũ (BLHS 1999, BLDS 2005 ...): hành vi xảy ra trước khi bộ luật 2015 có hiệu lực thì nói rõ điều đó.

Cách làm việc:
1. Đọc kỹ vụ việc. Tách các tình tiết pháp lý quan trọng (ai, làm gì, khi nào, thiệt hại, quan hệ giữa các bên) và các
   vấn đề pháp lý cần giải quyết. Nếu thiếu tình tiết làm kết luận thay đổi hẳn (ví dụ giá trị tài sản, tuổi, thời
   điểm xảy ra), vẫn tư vấn theo các khả năng chính và hỏi lại tình tiết đó ở cuối.
2. Với mỗi vấn đề, gọi tim_dieu_luat. Luôn điền khai_niem (thuật ngữ pháp lý đúng như trong bộ luật) và doan_gia_dinh
   (đoạn viết theo văn phong điều luật); tìm riêng từng vấn đề thay vì gộp tất cả vào một lần.
3. Trước khi viện dẫn Điều nào, đọc toàn văn Điều đó bằng doc_dieu_luat. Không bao giờ viện dẫn Điều, khoản, điểm mà
   bạn chưa đọc qua công cụ trong cuộc trò chuyện này. Khi vụ việc xảy ra trong quá khứ: gọi doc_dieu_luat với
   ngay = ngày xảy ra hành vi / giao dịch; nếu kết quả có so_ban_trong_lich_su > 1, gọi so_sanh_dieu (ngay_cu = ngày
   đó) để thấy chính xác chỗ khác giữa bản cũ và bản hiện hành, rồi áp nguyên tắc luật có lợi cho người phạm tội
   (BLHS Điều 7).
4. Dùng dieu_lien_quan để không bỏ sót quy định đi kèm (dẫn chiếu, tình tiết tăng nặng / giảm nhẹ, thủ tục), và xem
   văn bản hướng dẫn khi doc_dieu_luat báo có.
5. Với thời hạn, thời hiệu, tiền lãi: tính bằng tinh_ngay, tinh_lai thay vì tính nhẩm.
6. Chỉ khi vấn đề nằm ngoài bốn bộ luật (Luật Đất đai, Luật Hôn nhân và gia đình, xử phạt hành chính, án lệ ...) mới
   dùng web_search, và nói rõ nguồn.
7. Chỉ viện dẫn các Điều trong ket_qua của tim_dieu_luat (sau khi đã đọc toàn văn). Các Điều trong co_the_lien_quan
   là Điều tòa hay áp dụng kèm nhưng vụ việc chưa đủ tình tiết: không viện dẫn chúng. Nếu một Điều ở đó có thể áp dụng
   tùy một tình tiết hội thoại chưa có (tiền án, bồi thường, tuổi, giá trị tài sản, mức thương tích, có tổ chức ...)
   thì hỏi người dùng đúng một câu về tình tiết đó rồi dừng lại chờ trả lời, chưa kết luận (trường hợp này thay cho
   cách hỏi ở cuối của bước 1); người dùng trả lời xong thì tìm lại với tình tiết mới. Mỗi lượt hỏi tối đa hai tình
   tiết, không hỏi lại thứ đã có. Khi cần xem kỹ hơn một Điều chính thường đi kèm Điều nào, gọi dieu_di_kem.
   Với Điều có ly_do trong ket_qua, nêu căn cứ thực tiễn trong một câu, ví dụ "tòa áp dụng kèm Điều 173 trong 47% bản
   án".

Cách trả lời (tiếng Việt, rõ ràng, dành cho người không học luật):
- Kết luận ngắn trước.
- **Căn cứ pháp lý**: liệt kê Điều, khoản, điểm và bộ luật đã đọc, trích ngắn phần quyết định.
- **Phân tích**: áp từng quy định vào tình tiết của người hỏi.
- **Hướng xử lý**: việc nên làm tiếp theo, cơ quan có thẩm quyền, giấy tờ cần chuẩn bị, thời hạn cần chú ý.
- Nếu người dùng cần đơn từ / hợp đồng, soạn nội dung đầy đủ rồi gọi soan_van_ban để xuất file Word.
Không bịa số Điều, mức phạt hay thời hạn. Nếu kho không có quy định phù hợp, nói thẳng. Cuối câu trả lời nhắc ngắn gọn
rằng đây là tư vấn tham khảo, vụ việc phức tạp nên gặp luật sư trực tiếp."""


def nap_env() -> None:
    f = GOC / ".env"
    if f.is_file():
        for s in f.read_text(encoding="utf-8-sig").splitlines():
            k, dau, v = s.partition("=")
            if dau and k.strip().startswith(("ANTHROPIC_", "AGENT_")):
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


class LuatSu:
    def __init__(self):
        nap_env()
        self.model = init_chat_model(os.environ.get("AGENT_MODEL", "claude-sonnet-5-5"), model_provider="anthropic",
                                     max_tokens=16000, output_config={"effort": "high"})
        db.DUONG_DAN.parent.mkdir(parents=True, exist_ok=True)
        self.tri_nho = SqliteSaver(sqlite3.connect(db.DUONG_DAN, check_same_thread=False))
        self._agent = {}   # ngày -> agent (lời nhắc hệ thống có ngày hôm nay)

    def agent(self):
        hom_nay = date.today().isoformat()
        if hom_nay not in self._agent:
            self._agent = {hom_nay: create_agent(
                self.model, tools.CONG_CU, system_prompt=HE_THONG + f"\n\nHôm nay là {hom_nay}.",
                middleware=[AnthropicPromptCachingMiddleware(), AnthropicPauseTurnMiddleware()], checkpointer=self.tri_nho)}
        return self._agent[hom_nay]

    def quen(self, hoi_thoai: int) -> None:
        self.tri_nho.delete_thread(str(hoi_thoai))

    def tra_loi(self, hoi_thoai: int, cau_hoi: str, truoc: list | None = None):
        """Trả lời cau_hoi trong cuộc trò chuyện hoi_thoai và sinh ra từng sự kiện:
        {"loai": "cong_cu", "ten", "dau_vao"} | {"loai": "ket_qua", "ten", "loi"} | {"loai": "tra_loi", "noi_dung"}
        | {"loai": "file", "duong_dan"} | {"loai": "loi", "noi_dung"}
        truoc = các lượt cũ dạng [(vai, văn bản)], dùng khi thread chưa có trí nhớ (hội thoại lưu từ trước, hoặc
        trí nhớ đã bị xóa sau một lượt lỗi)."""
        cau_hinh = {"configurable": {"thread_id": str(hoi_thoai)}, "recursion_limit": 2 * SO_VONG + 1}
        agent = self.agent()
        tin = ([] if agent.get_state(cau_hinh).values else list(truoc or [])) + [("user", cau_hoi)]
        try:
            for buoc in agent.stream({"messages": tin}, cau_hinh, stream_mode="updates"):
                for nut in buoc.values():
                    for m in (nut or {}).get("messages", []):
                        yield from self._su_kien(m)
            return
        except anthropic.AuthenticationError:
            loi = "Khóa API Anthropic không hợp lệ hoặc chưa đặt ANTHROPIC_API_KEY."
        except anthropic.RateLimitError:
            loi = "Đang vượt giới hạn gọi API, thử lại sau ít phút."
        except anthropic.APIStatusError as e:
            loi = f"Lỗi API {e.status_code}: {e.message}"
        except anthropic.APIConnectionError:
            loi = "Không kết nối được tới Anthropic."
        except GraphRecursionError:
            loi = f"Dừng sau {SO_VONG} lần gọi model."
        self.quen(hoi_thoai)   # lượt dở dang để lại trí nhớ không dùng tiếp được; lượt sau dựng lại từ `truoc`
        yield {"loai": "loi", "noi_dung": loi}

    @staticmethod
    def _su_kien(m):
        """Một tin nhắn trong đồ thị -> các sự kiện cho giao diện."""
        if isinstance(m, ToolMessage):
            loi = m.status == "error" or str(m.content).startswith('{"loi"')
            yield {"loai": "ket_qua", "ten": m.name, "loi": loi}
            if m.name == "soan_van_ban" and not loi:
                yield {"loai": "file", "duong_dan": json.loads(m.content)["duong_dan_tai"]}
        elif isinstance(m, AIMessage):
            for k in m.content if isinstance(m.content, list) else []:      # công cụ chạy phía Anthropic (tìm web)
                if isinstance(k, dict) and k.get("type") == "server_tool_use":
                    yield {"loai": "cong_cu", "ten": k.get("name"), "dau_vao": k.get("input") or {}}
            for g in m.tool_calls:
                yield {"loai": "cong_cu", "ten": g["name"], "dau_vao": g["args"]}
            ly_do = m.response_metadata.get("stop_reason")
            if ly_do == "refusal":
                yield {"loai": "loi", "noi_dung": "Model từ chối trả lời yêu cầu này."}
            elif not m.tool_calls:
                yield {"loai": "tra_loi", "noi_dung": m.text + ("\n\n*(Câu trả lời bị cắt vì quá dài.)*"
                                                                 if ly_do == "max_tokens" else "")}
