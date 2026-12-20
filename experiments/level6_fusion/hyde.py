"""HyDE (Hypothetical Document Embeddings) kèm đoán bộ luật, trong một lần gọi LLM cho mỗi câu hỏi.

Câu hỏi đời thường và Điều luật viết theo hai văn phong khác nhau, nên vector của chúng xa nhau dù nói cùng một chuyện.
HyDE cho LLM viết một đoạn "giả làm Điều luật" trả lời câu hỏi, rồi tìm bằng đoạn đó: đoạn giả cùng văn phong với kho
nên khớp tốt hơn cả với BM25 lẫn embedding. Đoạn giả có thể sai nội dung; nó chỉ dùng để tìm, không dùng để trả lời.

Cùng lần gọi, LLM nói câu hỏi thuộc bộ luật nào (một hoặc vài trong bốn bộ). Bộ luật được dùng để hạ điểm các Điều
thuộc bộ khác (hệ số chọn trên dev; 1 = không dùng, 0 = lọc hẳn).
"""
from __future__ import annotations

HE_THONG = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật bằng lời đời thường; câu hỏi thuộc phạm vi
Bộ luật Hình sự 2015 (BLHS), Bộ luật Tố tụng hình sự 2015 (BLTTHS), Bộ luật Dân sự 2015 (BLDS) hoặc Bộ luật Tố tụng dân
sự 2015 (BLTTDS).
1. Chọn bộ luật mà câu trả lời cần viện dẫn (một hoặc vài bộ, bộ quan trọng nhất trước).
2. Viết một đoạn 80-150 từ theo đúng văn phong điều luật của các bộ luật trên, như thể trích nguyên văn từ Điều luật
   quy định đúng vấn đề của câu hỏi (dùng thuật ngữ pháp lý, câu kiểu "Người nào ... thì bị ...", "Đương sự có quyền
   ..."). KHÔNG ghi số Điều, số khoản.
Trả về đúng một JSON: {"bo_luat": ["BLHS", ...], "doan": "..."}"""

BO = ("BLHS", "BLTTHS", "BLDS", "BLTTDS")


def lam_sach(kq: dict | None) -> tuple[list[str], str]:
    if not isinstance(kq, dict):
        return [], ""
    bo = [b for b in (kq.get("bo_luat") or []) if b in BO] if isinstance(kq.get("bo_luat"), list) else []
    return bo, str(kq.get("doan") or "").strip()
