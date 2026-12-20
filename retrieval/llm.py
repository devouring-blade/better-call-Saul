"""Phần LLM viết cho bộ tìm: khái niệm pháp lý, đoạn giả làm Điều luật (HyDE) và câu hỏi đời thường (doc2query).

Người hỏi kể chuyện bằng lời đời thường, luật viết bằng thuật ngữ; ba cách dưới đây nối hai cách nói đó:
  khai_niem  LLM đọc câu hỏi như một luật sư và gọi tên các khái niệm pháp lý (không được ghi số Điều)
  hyde       LLM viết một đoạn giả làm Điều luật trả lời câu hỏi; đoạn chỉ dùng để tìm, không dùng để trả lời
  doc2query  làm một lần cho cả kho: với mỗi Điều, LLM viết vài câu hỏi đời thường mà câu trả lời cần tới Điều đó
Khi trả lời người dùng, khái niệm và đoạn giả do chính agent viết; file này dùng lúc lập chỉ mục và lúc đánh giá.

Thêm một việc sau khi tìm: loc — LLM đọc câu hỏi cùng danh sách ứng viên (companion.de_cu) và chọn những Điều câu
trả lời cần viện dẫn. Khi đánh giá, các Điều được chọn xếp lên đầu; khi trả lời, agent chỉ nhận các Điều được chọn.

Câu trả lời cất trong data/<tên>.json theo khóa (id câu hỏi / mã Điều). Mặc định chỉ đọc phần đã cất; goi=True mới gọi
LLM cho các khóa còn thiếu (tốn tiền API).
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor

from retrieval.chunk import DATA, TEN_BO, ma

MODEL = "claude-haiku-5-5"
GIA = (0.10, 0.50)   # USD / 1 triệu token vào, ra
SO_DIEU = re.compile(r"(?i)\b(điều|khoản|điểm)\s+\d+\w*")

KHAI_NIEM = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật viết bằng lời đời thường; câu hỏi thuộc phạm vi
Bộ luật Hình sự 2015, Bộ luật Tố tụng hình sự 2015, Bộ luật Dân sự 2015 hoặc Bộ luật Tố tụng dân sự 2015.
Hãy nhận diện các vấn đề pháp lý mà câu trả lời cần tới, và viết chúng thành các khái niệm pháp lý ngắn, gọi đúng tên
như cách bốn bộ luật trên dùng. Ví dụ: tên tội danh ("tội trộm cắp tài sản"), giai đoạn thực hiện tội phạm ("phạm tội
chưa đạt"), tình tiết ("tự thú", "tình tiết giảm nhẹ"), hình phạt, chế định dân sự ("bồi thường thiệt hại ngoài hợp
đồng", "thời hiệu khởi kiện"), thủ tục tố tụng ("biện pháp khẩn cấp tạm thời", "thẩm quyền của Tòa án theo lãnh thổ").
Quy tắc:
- Từ 3 đến 8 khái niệm, khái niệm quan trọng nhất đứng trước.
- KHÔNG ghi số Điều, số khoản, tên văn bản; chỉ ghi khái niệm.
- Không giải thích.
Trả về đúng một JSON: {"khai_niem": ["...", "..."]}"""

HYDE = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật bằng lời đời thường; câu hỏi thuộc phạm vi
Bộ luật Hình sự 2015 (BLHS), Bộ luật Tố tụng hình sự 2015 (BLTTHS), Bộ luật Dân sự 2015 (BLDS) hoặc Bộ luật Tố tụng dân
sự 2015 (BLTTDS).
1. Chọn bộ luật mà câu trả lời cần viện dẫn (một hoặc vài bộ, bộ quan trọng nhất trước).
2. Viết một đoạn 80-150 từ theo đúng văn phong điều luật của các bộ luật trên, như thể trích nguyên văn từ Điều luật
   quy định đúng vấn đề của câu hỏi (dùng thuật ngữ pháp lý, câu kiểu "Người nào ... thì bị ...", "Đương sự có quyền
   ..."). KHÔNG ghi số Điều, số khoản.
Trả về đúng một JSON: {"bo_luat": ["BLHS", ...], "doan": "..."}"""

DOC2QUERY = """Bạn giúp xây hệ thống tra cứu pháp luật Việt Nam. Người dùng đưa một Điều luật.
Hãy viết 5 câu hỏi khác nhau mà người dân bình thường (không học luật) có thể hỏi luật sư, và câu trả lời cần viện dẫn
Điều luật này. Viết bằng lời đời thường, kể tình huống cụ thể (ai, làm gì, chuyện gì xảy ra), giống câu hỏi gửi lên
diễn đàn tư vấn pháp luật. Mỗi câu chạm một khía cạnh khác của Điều luật.
Quy tắc: không nhắc số Điều, không nhắc tên bộ luật, không chép nguyên câu của Điều luật.
Trả về đúng một JSON: {"cau_hoi": ["...", "..."]}"""


LOC = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật và một danh sách Điều luật ứng viên (mã, tên Điều, đoạn đầu).
Danh sách gồm các Điều bộ tìm thấy khớp câu hỏi và các Điều mà tòa án thường áp dụng kèm với chúng.
Hãy chọn những Điều mà câu trả lời cho câu hỏi này cần viện dẫn. Chọn cả Điều quy định trực tiếp vấn đề được hỏi lẫn Điều
phần chung thực sự cần cho tình huống (ví dụ tình tiết giảm nhẹ, tăng nặng, hình phạt, tuổi chịu trách nhiệm, thời hiệu,
điều kiện có hiệu lực của giao dịch) nếu tình tiết trong câu hỏi cho thấy cần. Không chọn Điều chỉ cùng chủ đề mà không cần dùng.
Xếp Điều quan trọng nhất trước. Chỉ dùng mã có trong danh sách.
Trả về đúng một JSON: {"chon": ["BLHS - 173", "..."]}"""


def hoi(he_thong: str, noi_dung: str, client=None) -> tuple[dict | None, int, int]:
    """Một lần gọi LLM -> (JSON trả về hoặc None, token vào, token ra)."""
    if client is None:
        import anthropic
        from kho_luat.agent import nap_env
        nap_env()
        client = anthropic.Anthropic()
    r = client.messages.create(model=MODEL, max_tokens=4000, system=he_thong, messages=[{"role": "user", "content": noi_dung}])
    m = re.search(r"\{.*\}", "".join(b.text for b in r.content if b.type == "text"), re.DOTALL)
    try:
        kq = json.loads(m.group(0)) if m and r.stop_reason != "refusal" else None
    except json.JSONDecodeError:
        kq = None
    return kq, r.usage.input_tokens, r.usage.output_tokens


def chay(ten: str, he_thong: str, viec: dict[str, str], goi: bool = False) -> dict[str, dict]:
    """viec: {khóa: nội dung gửi LLM} -> {khóa: JSON LLM trả}; chỉ gồm các khóa đã có câu trả lời."""
    f = DATA / f"{ten}.json"
    da = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    thieu = [k for k in viec if k not in da]
    if goi and thieu:
        import anthropic
        from kho_luat.agent import nap_env
        nap_env()
        client, token = anthropic.Anthropic(), [0, 0]

        def mot(k):
            kq, vao, ra = hoi(he_thong, viec[k], client)
            token[0], token[1] = token[0] + vao, token[1] + ra
            return k, kq

        with ThreadPoolExecutor(8) as ex:
            da.update((k, v) for k, v in ex.map(mot, thieu) if v)
        f.write_text(json.dumps(da, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  [{ten}] {len(thieu)} lần gọi, ~{token[0] / 1e6 * GIA[0] + token[1] / 1e6 * GIA[1]:.4f} USD")
    return {k: da[k] for k in viec if k in da}


def _ds(x, khoa: str) -> list[str]:
    ds = x.get(khoa) if isinstance(x, dict) else None
    return [str(s).strip() for s in ds if str(s).strip()] if isinstance(ds, list) else []


def khai_niem(cau: dict[str, str], goi: bool = False) -> dict[str, list[str]]:
    """{id: câu hỏi} -> {id: [khái niệm]}; mọi "Điều N" lọt vào bị xóa, để kết quả không nhờ trí nhớ về số Điều."""
    sach = lambda s: re.sub(r"\s+", " ", SO_DIEU.sub(" ", s)).strip(" ,.;:-")
    return {k: [y for y in map(sach, _ds(v, "khai_niem")) if y] for k, v in chay("khai_niem", KHAI_NIEM, cau, goi).items()}


def hyde(cau: dict[str, str], goi: bool = False) -> dict[str, str]:
    """{id: câu hỏi} -> {id: đoạn giả làm Điều luật}."""
    return {k: str(v.get("doan") or "").strip() for k, v in chay("hyde", HYDE, cau, goi).items() if isinstance(v, dict)}


def doc2query(dieu: list[dict], goi: bool = False) -> dict[str, list[str]]:
    """Các Điều -> {mã Điều: [câu hỏi đời thường]}; LLM chỉ đọc 700 âm tiết đầu của Điều, không đọc câu hỏi benchmark."""
    de = lambda d: f"{TEN_BO[d['bo_luat']]}, Điều {d['so_dieu']}. " + " ".join(f"{d['tieu_de'] or ''}\n{d['noi_dung'] or ''}".split()[:700])
    return {k: _ds(v, "cau_hoi") for k, v in chay("doc2query", DOC2QUERY, {ma(d): de(d) for d in dieu}, goi).items()}


def de_loc(cau_hoi: str, ung_vien: list[str], dieu: dict[str, dict]) -> str:
    """Nội dung gửi LLM cho việc lọc: câu hỏi và mỗi ứng viên một dòng (mã | tên Điều | 45 âm tiết đầu)."""
    dong = [f"{m} | {dieu[m]['tieu_de']} | {' '.join((dieu[m]['noi_dung'] or '').split()[:45])}" for m in ung_vien]
    return f"Câu hỏi: {cau_hoi}\n\nỨng viên:\n" + "\n".join(dong)


def chon_loc(ung_vien: list[str], tra_loi: dict | None) -> list[str]:
    """Các Điều LLM chọn, theo thứ tự LLM xếp; mã ngoài danh sách ứng viên bị bỏ."""
    return list(dict.fromkeys(m for m in _ds(tra_loi, "chon") if m in ung_vien))


def loc(ten: str, de: dict[str, str], goi: bool = False) -> dict[str, dict]:
    """{id: đề (de_loc)} -> {id: JSON LLM trả}; cất trong data/<ten>.json, ghi lại sau mỗi 100 câu."""
    khoa, kq = list(de), {}
    for i in range(0, len(khoa), 100):
        kq |= chay(ten, LOC, {k: de[k] for k in khoa[i:i + 100]}, goi)
    return kq
