"""Gọi LLM (LangChain) và cất câu trả lời. Lời nhắc không nằm ở đây mà nằm cạnh chỗ dùng nó:

  index/doc2query.py   câu hỏi đời thường cho từng Điều
  search/concepts.py   khái niệm pháp lý của câu hỏi
  filter.py            chọn Điều cần viện dẫn
Mỗi việc đưa vào lời nhắc và một schema (pydantic) tả JSON mà LLM phải trả; trả sai dạng thì coi như không có câu trả lời.

Câu trả lời cất trong data/<tên>.json theo khóa (id câu hỏi / mã Điều). Mặc định chỉ đọc phần đã cất; goi=True mới gọi
LLM cho các khóa còn thiếu (tốn tiền API).
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from retrieval.index.chunk import DATA

MODEL = "claude-haiku-5-5"
GIA = (0.10, 0.50)   # USD / 1 triệu token vào, ra
MOI_LO = 100         # số câu gọi xong thì ghi xuống đĩa một lần
CHO = 60             # giây chờ một lần gọi; không đặt thì mất kết nối giữa chừng là chờ mãi
Schema = TypeVar("Schema", bound=BaseModel)


def _model():
    from langchain.chat_models import init_chat_model
    from law_builder.amend.graph import nap_env
    nap_env()
    return init_chat_model(MODEL, model_provider="anthropic", max_tokens=4000, timeout=CHO, max_retries=1)


def _doc_json(van_ban: str) -> dict | None:
    """JSON nằm trong câu trả lời của LLM, None nếu không có."""
    khop = re.search(r"\{.*\}", van_ban, re.DOTALL)
    try:
        return json.loads(khop.group(0)) if khop else None
    except json.JSONDecodeError:
        return None


def _theo_schema(schema: type[Schema], tra_loi: dict | None) -> Schema | None:
    try:
        return schema.model_validate(tra_loi)
    except ValidationError:
        return None


def _goi(loi_nhac: str, noi_dung: str, model) -> tuple[dict | None, int, int]:
    """Một lần gọi LLM -> (JSON trả về hoặc None, token vào, token ra)."""
    r = model.invoke([("system", loi_nhac), ("user", noi_dung)])
    tu_choi = r.response_metadata.get("stop_reason") == "refusal"
    return None if tu_choi else _doc_json(r.text), r.usage_metadata["input_tokens"], r.usage_metadata["output_tokens"]


def hoi(loi_nhac: str, schema: type[Schema], noi_dung: str) -> Schema | None:
    """Hỏi LLM một câu, không cất câu trả lời. Dùng lúc trả lời người dùng."""
    return _theo_schema(schema, _goi(loi_nhac, noi_dung, _model())[0])


def chay(ten: str, loi_nhac: str, schema: type[Schema], viec: dict[str, str], goi: bool = False) -> dict[str, Schema]:
    """viec: {khóa: nội dung gửi LLM} -> {khóa: câu trả lời theo schema}; chỉ gồm các khóa đã có câu trả lời.
    goi=True thì gọi LLM (8 luồng) cho các khóa còn thiếu, cất vào data/<ten>.json sau mỗi MOI_LO câu."""
    f = DATA / f"{ten}.json"
    da_cat = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    thieu = [k for k in viec if k not in da_cat] if goi else []
    if thieu:
        model = _model()
        token_vao = token_ra = 0
        for i in range(0, len(thieu), MOI_LO):
            lo = thieu[i:i + MOI_LO]
            with ThreadPoolExecutor(8) as ex:
                for k, (kq, vao, ra) in zip(lo, ex.map(lambda k: _goi(loi_nhac, viec[k], model), lo)):
                    token_vao += vao
                    token_ra += ra
                    if kq:
                        da_cat[k] = kq
            f.write_text(json.dumps(da_cat, ensure_ascii=False, indent=1), encoding="utf-8")
        usd = token_vao / 1e6 * GIA[0] + token_ra / 1e6 * GIA[1]
        print(f"  [{ten}] {len(thieu)} lần gọi, ~{usd:.4f} USD")
    ket = {k: _theo_schema(schema, da_cat[k]) for k in viec if k in da_cat}
    return {k: x for k, x in ket.items() if x is not None}


def sach(ds: list[str]) -> list[str]:
    """Bỏ khoảng trắng thừa và chuỗi rỗng trong một danh sách LLM trả."""
    return [s.strip() for s in ds if s.strip()]
