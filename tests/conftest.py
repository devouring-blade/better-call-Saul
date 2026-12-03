"""Test không gọi LLM thật, không dùng câu trả lời LLM đã cất."""
import os
from pathlib import Path

os.environ["LLM_API_KEY"] = ""

from data_processing.b2_sua_doi import llm  # noqa: E402

llm.THU_MUC = Path(__file__).parent / "khong_co_llm"
