"""Agent luật sư, dựng bằng LangGraph; đọc file này trước. Một lượt trả lời là một vòng lặp: model gọi công cụ, đọc kết
quả, gọi tiếp, tới khi trả lời xong.

  model         init_chat_model, mặc định Claude Sonnet 5.5 của Anthropic (đổi bằng AGENT_MODEL trong .env)
  lời nhắc      prompt.py
  công cụ       tools/: 12 công cụ chạy tại máy và công cụ tìm web chạy phía Anthropic
  trí nhớ       checkpointer SQLite của LangGraph, mỗi cuộc trò chuyện một thread; nằm chung file với db.py
  middleware    cache lời nhắc hệ thống; tự chạy tiếp khi lượt tìm web bị tạm dừng
Khóa API đọc từ biến môi trường hoặc .env (ANTHROPIC_API_KEY).
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import date
from functools import cache
from pathlib import Path

import anthropic
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_anthropic.middleware import AnthropicPauseTurnMiddleware, AnthropicPromptCachingMiddleware
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError

from agent import db
from agent.prompt import he_thong
from agent.tools import CONG_CU

GOC = Path(__file__).resolve().parent.parent
SO_VONG = 30  # số lần gọi model tối đa trong một lượt trả lời
CHO = 180     # giây chờ một lần gọi model; không đặt thì mất kết nối giữa chừng là chờ mãi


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
                                     max_tokens=16000, output_config={"effort": "high"}, timeout=CHO, max_retries=1)
        db.DUONG_DAN.parent.mkdir(parents=True, exist_ok=True)
        self.tri_nho = SqliteSaver(sqlite3.connect(db.DUONG_DAN, check_same_thread=False))
        self._agent = {}   # ngày -> agent (lời nhắc hệ thống có ngày hôm nay)

    def agent(self):
        hom_nay = date.today().isoformat()
        if hom_nay not in self._agent:
            self._agent = {hom_nay: create_agent(
                self.model, CONG_CU, system_prompt=he_thong(hom_nay),
                middleware=[AnthropicPromptCachingMiddleware(), AnthropicPauseTurnMiddleware()], checkpointer=self.tri_nho)}
        return self._agent[hom_nay]

    def quen(self, hoi_thoai: int) -> None:
        self.tri_nho.delete_thread(str(hoi_thoai))

    def tra_loi(self, hoi_thoai: int, cau_hoi: str, truoc: list | None = None):
        """Trả lời cau_hoi trong cuộc trò chuyện hoi_thoai và sinh ra từng sự kiện:
        {"loai": "cong_cu", "ten", "dau_vao", "id"} | {"loai": "ket_qua", "ten", "loi", "id"} | {"loai": "tra_loi", "noi_dung"}
        | {"loai": "file", "duong_dan"} | {"loai": "loi", "noi_dung"}
        id nối kết quả với lần gọi của nó (các công cụ chạy song song, xong không theo thứ tự); tìm web không có id.
        truoc = các lượt cũ dạng [(vai, văn bản)], dùng khi thread chưa có trí nhớ (hội thoại lưu từ trước, hoặc
        trí nhớ đã bị xóa sau một lượt lỗi)."""
        cau_hinh = {"configurable": {"thread_id": str(hoi_thoai)}, "recursion_limit": 2 * SO_VONG + 1}
        agent = self.agent()
        tin = ([] if agent.get_state(cau_hinh).values else list(truoc or [])) + [("user", cau_hoi)]
        try:
            for buoc in agent.stream({"messages": tin}, cau_hinh, stream_mode="updates"):
                for nut in buoc.values():
                    for m in (nut or {}).get("messages", []):
                        yield from su_kien(m)
            return
        except anthropic.AuthenticationError:
            loi = "Khóa API Anthropic không hợp lệ hoặc chưa đặt ANTHROPIC_API_KEY."
        except anthropic.RateLimitError:
            loi = "Đang vượt giới hạn gọi API, thử lại sau ít phút."
        except anthropic.APIStatusError as e:
            loi = f"Lỗi API {e.status_code}: {e.message}"
        except anthropic.APITimeoutError:
            loi = "Claude quá lâu chưa trả lời, thử lại sau ít phút."
        except anthropic.APIConnectionError:
            loi = "Không kết nối được tới Anthropic."
        except GraphRecursionError:
            loi = f"Dừng sau {SO_VONG} lần gọi model."
        self.quen(hoi_thoai)   # lượt dở dang để lại trí nhớ không dùng tiếp được; lượt sau dựng lại từ `truoc`
        yield {"loai": "loi", "noi_dung": loi}


@cache
def luat_su() -> LuatSu:
    """Agent dùng chung cho cả server, dựng ở lần gọi đầu."""
    return LuatSu()


# ---------- tin nhắn của LangGraph -> sự kiện cho giao diện ----------

def su_kien(m):
    if isinstance(m, ToolMessage):
        yield from _ket_qua_cong_cu(m)
    elif isinstance(m, AIMessage):
        yield from _tin_cua_model(m)


def _ket_qua_cong_cu(m: ToolMessage):
    loi = m.status == "error" or str(m.content).startswith('{"loi"')
    yield {"loai": "ket_qua", "ten": m.name, "loi": loi, "id": m.tool_call_id}
    if m.name == "soan_van_ban" and not loi:
        yield {"loai": "file", "duong_dan": json.loads(m.content)["duong_dan_tai"]}


def _tin_cua_model(m: AIMessage):
    for k in m.content if isinstance(m.content, list) else []:              # công cụ chạy phía Anthropic (tìm web)
        if isinstance(k, dict) and k.get("type") == "server_tool_use":
            yield {"loai": "cong_cu", "ten": k.get("name"), "dau_vao": k.get("input") or {}}
    for g in m.tool_calls:
        yield {"loai": "cong_cu", "ten": g["name"], "dau_vao": g["args"], "id": g["id"]}
    ly_do = m.response_metadata.get("stop_reason")
    if ly_do == "refusal":
        yield {"loai": "loi", "noi_dung": "Model từ chối trả lời yêu cầu này."}
    elif not m.tool_calls:
        yield {"loai": "tra_loi",
               "noi_dung": m.text + ("\n\n*(Câu trả lời bị cắt vì quá dài.)*" if ly_do == "max_tokens" else "")}
