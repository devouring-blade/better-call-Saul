"""Doc2query đời thường: cây cầu từ vựng đi theo chiều ngược lại với bước 1 của phương pháp đề xuất.

Bước 1 dịch câu hỏi đời thường sang thuật ngữ luật. Ở đây làm ngược lại, và làm một lần cho cả kho, không tốn gì lúc
hỏi: với mỗi Điều hiện hành, LLM đóng vai người dân và viết vài câu hỏi / tình huống bằng lời đời thường mà câu trả lời
cần tới Điều đó. Các câu này được lập chỉ mục riêng (comBM25 + embedding), điểm của Điều là điểm của câu tốt nhất.
Câu hỏi của người dùng nhờ vậy khớp được với "cách người ta hay kể", không chỉ với chữ luật.

LLM chỉ đọc chữ của Điều luật, không đọc câu hỏi nào của benchmark. Bộ câu hỏi AI (AI_benchmark) cũng sinh từ Điều luật
nên dễ khớp với kiểu câu này hơn bình thường; vì vậy chỉ số được báo trên bộ câu hỏi thật.
"""
from __future__ import annotations

import json
from pathlib import Path

from experiments.evaluate import GOC
from experiments.proposed import llm

DATA = Path(__file__).resolve().parent / "data"
CURRENT = GOC / "experiments" / "preprocessing" / "data" / "current.json"
TEN_BO = {"BLHS": "Bộ luật Hình sự", "BLTTHS": "Bộ luật Tố tụng hình sự", "BLDS": "Bộ luật Dân sự",
          "BLTTDS": "Bộ luật Tố tụng dân sự"}
SO_TU = 700  # số âm tiết tối đa của Điều đưa cho LLM

HE_THONG = """Bạn giúp xây hệ thống tra cứu pháp luật Việt Nam. Người dùng đưa một Điều luật.
Hãy viết 5 câu hỏi khác nhau mà người dân bình thường (không học luật) có thể hỏi luật sư, và câu trả lời cần viện dẫn
Điều luật này. Viết bằng lời đời thường, kể tình huống cụ thể (ai, làm gì, chuyện gì xảy ra), giống câu hỏi gửi lên
diễn đàn tư vấn pháp luật. Mỗi câu chạm một khía cạnh khác của Điều luật.
Quy tắc: không nhắc số Điều, không nhắc tên bộ luật, không chép nguyên câu của Điều luật.
Trả về đúng một JSON: {"cau_hoi": ["...", "..."]}"""


def ma(d: dict) -> str:
    return f"{d['bo_luat']} - {d['so_dieu']}"


def de_bai(d: dict) -> str:
    than = " ".join(f"{d.get('tieu_de') or ''}\n{d.get('noi_dung') or ''}".split()[:SO_TU])
    return f"{TEN_BO.get(d['bo_luat'], d['bo_luat'])}, Điều {d['so_dieu']}. {than}"


def tao() -> dict[str, list[str]]:
    """{Điều: [câu hỏi đời thường]} cho mọi Điều hiện hành; câu trả lời của LLM cất trong data/doc2query.json."""
    ds = json.loads(CURRENT.read_text(encoding="utf-8"))["dieu"]
    tl = llm.chay_nhieu("doc2query", {ma(d): (HE_THONG, de_bai(d)) for d in ds}, luong=12, thu_muc=DATA)
    out = {}
    for k, v in tl.items():
        cau = v.get("cau_hoi") if isinstance(v, dict) else None
        if isinstance(cau, list):
            out[k] = [str(x).strip() for x in cau if str(x).strip()]
    return out


def doc() -> dict[str, list[str]]:
    """Như tao() nhưng chỉ đọc phần đã cất, không gọi LLM (cho agent)."""
    f = DATA / "doc2query.json"
    if not f.exists():
        return {}
    out = {}
    for k, v in json.loads(f.read_text(encoding="utf-8")).items():
        cau = v.get("cau_hoi") if isinstance(v, dict) else None
        if isinstance(cau, list):
            out[k.split("|")[0]] = [str(x).strip() for x in cau if str(x).strip()]
    return out


if __name__ == "__main__":
    kq = tao()
    print(f"{len(kq)} Điều có câu hỏi đời thường, {sum(map(len, kq.values()))} câu")
