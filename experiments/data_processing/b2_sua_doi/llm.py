"""LLM đọc giúp những chỉ dẫn sửa đổi mà code không hiểu.

LLM chỉ nói: loại lệnh, vị trí bị sửa, cụm từ cũ / mới (chép đúng từ câu). Chữ luật mới do code lấy từ ngoặc kép.
Code kiểm lại: cụm từ phải có thật trong câu, vị trí phải đọc được. Không đạt thì vẫn là "không hiểu".
Câu trả lời cất ở data_processing/llm_da_doc/<số hiệu>.json (nạp lại không gọi lần nữa).
Gọi thẳng API Anthropic: khóa ANTHROPIC_API_KEY trong .env (hoặc biến môi trường); model mặc định MODEL, đổi bằng
LLM_MODEL. Hàm hoi() dùng chung cho các phần khác cần LLM (experiments/proposed).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path

import anthropic

from experiments.data_processing.b2_sua_doi.hieu_cau import vi_tri as VT

THU_MUC = Path(__file__).resolve().parents[1] / "llm_da_doc"
MODEL = "claude-sonnet-5-5"
LOAI = ("sua_doi", "bo_sung", "bai_bo", "thay_cum_tu", "bo_cum_tu", "bo_sung_cum_tu", "doi_ten")


class LoiLLM(Exception):
    pass


def nap_env() -> None:
    """Đưa ANTHROPIC_* và LLM_MODEL trong .env vào biến môi trường (biến đã đặt sẵn thì giữ)."""
    tep = Path(__file__).resolve().parents[2] / ".env"
    if tep.is_file():
        for s in tep.read_text(encoding="utf-8-sig").splitlines():
            k, dau, v = s.partition("=")
            if dau and k.strip().startswith(("ANTHROPIC_", "LLM_MODEL")):
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))


_client = None


def hoi(he_thong: str, noi_dung: str, model: str) -> tuple[str, dict]:
    """Một lượt hỏi Claude. Trả (chữ trả lời, số token {"vao", "ra"}). SDK tự thử lại khi lỗi mạng / quá tải."""
    global _client
    if not co_llm():
        raise LoiLLM("chưa có ANTHROPIC_API_KEY trong .env")
    if _client is None:
        _client = anthropic.Anthropic()
    try:
        r = _client.messages.create(model=model, max_tokens=16000, system=he_thong,
                                    messages=[{"role": "user", "content": noi_dung}])
    except anthropic.APIError as e:
        raise LoiLLM(f"không gọi được LLM: {e}") from e
    if r.stop_reason == "refusal":
        raise LoiLLM("LLM từ chối trả lời")
    chu = "".join(b.text for b in r.content if b.type == "text")
    return chu, {"vao": r.usage.input_tokens, "ra": r.usage.output_tokens}


def goi(he_thong: str, noi_dung: str) -> dict:
    """Trả JSON {"lenh": [...]} mà LLM viết."""
    chu, _ = hoi(he_thong, noi_dung, os.environ.get("LLM_MODEL") or MODEL)
    m = re.search(r"\{.*\}", chu, re.DOTALL)
    try:
        kq = json.loads(m.group(0)) if m else None
    except ValueError:
        kq = None
    if not isinstance(kq, dict) or not isinstance(kq.get("lenh"), list):
        raise LoiLLM("LLM trả về không đúng mẫu JSON (có thể bị cắt giữa chừng)")
    return kq


def _vi_tri(v: str) -> tuple[list[dict], str | None]:
    """"tên Điều 10" -> vị trí tên Điều; "đầu điểm c khoản 2 Điều 29" -> (vị trí, "đầu")."""
    v = re.sub(r"\s+", " ", v or "").strip()
    m = re.match(r"(?i)tên\s+(?:điều\s+)?(?=điều\s)", v)
    if m:
        return [{**y, "ten": True} for y in VT.phan_tich(v[m.end():])], None
    m = re.match(r"(?i)(đầu|cuối)\s+(?=điều|khoản|điểm)", v)
    return VT.phan_tich(v[m.end():] if m else v), m.group(1).lower() if m else None

DE_BAI = """Bạn đọc MỘT câu chỉ dẫn sửa đổi trong văn bản pháp luật Việt Nam, và chỉ quan tâm tới văn bản bị sửa: {dich}.
Bỏ qua các phần câu nói về luật khác. Trả về đúng một JSON {{"lenh": [...]}}; không có lệnh nào cho {dich} thì {{"lenh": []}}.
Mỗi lệnh:
- loai: sua_doi | bo_sung | bai_bo | thay_cum_tu | bo_cum_tu | bo_sung_cum_tu | doi_ten
- vi_tri: mảng vị trí đầy đủ trong {dich}, ví dụ ["điểm b khoản 2 Điều 74"], ["khoản 1 Điều 5", "khoản 2 Điều 5"], ["tên Điều 10"]
- neo: với bo_sung khoản/điểm: vị trí đứng ngay trước phần thêm, ví dụ "điểm b khoản 1 Điều 148"; không thì null
- cum_tu_cu, cum_tu_moi: chép ĐÚNG từng chữ trong câu (bỏ ngoặc kép); không dùng thì null
- ngu_canh: {{"vi_tri": "trước" | "sau" | "đầu" | "cuối", "cum_tu": "..."}} nếu câu nói thêm vào trước/sau một cụm từ; không thì null
Không đoán. Không viết lại nội dung luật."""


def co_llm() -> bool:
    nap_env()
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _khoa(x: dict) -> str:
    return hashlib.sha1(f"{x['dich']}|{x['vi_tri']}|{x['cau']}".encode()).hexdigest()[:16]


def _thanh_lenh(x: dict, cau: str, noi_dung: str | None) -> dict:
    loai = x.get("loai")
    if loai not in LOAI:
        raise LoiLLM(f"loại lệnh {loai} không có")
    if loai in ("sua_doi", "bo_sung", "doi_ten") and not noi_dung:
        raise LoiLLM("thiếu nội dung mới")
    for t in (x.get("cum_tu_cu"), x.get("cum_tu_moi"), (x.get("ngu_canh") or {}).get("cum_tu")):
        if t and re.sub(r"\s+", " ", t).strip() not in cau:
            raise LoiLLM(f"cụm từ “{t}” không có trong câu")
    dich, dau_cuoi = [], None
    for v in x.get("vi_tri") or []:
        ds, dc = _vi_tri(v)
        dich, dau_cuoi = dich + ds, dau_cuoi or dc
    if not dich:
        raise LoiLLM("không rõ vị trí")
    ngu_canh = x.get("ngu_canh") or None
    if dau_cuoi:
        ngu_canh = {"vi_tri": dau_cuoi, "cum_tu": None}
    neo = None
    if loai == "bo_sung":
        neo = VT.phan_tich(x["neo"])[0] if x.get("neo") else None
        if not neo or not neo.get("diem" if dich[0].get("diem") else "khoan"):
            neo = {"cuoi_cua": {}}
    return {"loai_lenh": loai, "dich": dich, "neo": neo, "cum_tu_cu": x.get("cum_tu_cu"),
            "cum_tu_moi": "" if loai == "bo_cum_tu" else x.get("cum_tu_moi"), "ngu_canh": ngu_canh, "noi_dung": noi_dung}


def doc_giup(so_hieu: str, khong_hieu: list[dict]) -> tuple[list[dict], list[dict]]:
    """(lệnh LLM đọc được, chỉ dẫn vẫn không hiểu)."""
    f = THU_MUC / (so_hieu.replace("/", "-") + ".json")
    da = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    lenh, con = [], []
    for x in khong_hieu:
        k = _khoa(x)
        try:
            if k not in da:
                if not co_llm():
                    raise LoiLLM("chưa cấu hình LLM trong .env")
                da[k] = goi(DE_BAI.format(dich=x["dich"]), f"Câu: {x['cau']}" + (f"\nNội dung mới: “{x['noi_dung_trich']}”"
                                                                               if x.get("noi_dung_trich") else ""))
                THU_MUC.mkdir(exist_ok=True)
                f.write_text(json.dumps(da, ensure_ascii=False, indent=1), encoding="utf-8")
            ds = [_thanh_lenh(y, x["cau"], x.get("noi_dung_trich")) for y in da[k]["lenh"]]
            if not ds:
                raise LoiLLM("LLM không thấy lệnh nào")
            for y in ds:
                y.update(dich_van_ban=x["dich"], vi_tri=x["vi_tri"], thu_tu=x["thu_tu"], cau_dan=x["cau"], llm=True)
            lenh += ds
        except (LoiLLM, VT.LoiViTri, ValueError, KeyError, TypeError) as e:
            con.append({**x, "loi": f"{x['loi']} | LLM: {e}"})
    return lenh, con
