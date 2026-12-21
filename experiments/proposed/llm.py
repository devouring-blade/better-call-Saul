"""Gọi LLM (thẳng API Anthropic, khóa ANTHROPIC_API_KEY trong .env như tầng 1) và cất câu trả lời.

Mỗi câu trả lời cất trong data/<tên>.json theo khóa, chạy lại không gọi lần nữa. LLM được yêu cầu trả đúng một JSON.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from experiments.data_processing.b2_sua_doi.llm import hoi

DATA = Path(__file__).resolve().parent / "data"
MODEL = "claude-haiku-5-5"  # model nhỏ, rẻ
GIA = (0.10, 0.50)          # USD / 1 triệu token vào, ra (giá Anthropic)
_khoa_ghi = threading.Lock()


def goi(he_thong: str, noi_dung: str) -> tuple[dict, dict]:
    """Trả (JSON LLM viết, số token {"vao", "ra"})."""
    chu, u = hoi(he_thong, noi_dung, MODEL)
    m = re.search(r"\{.*\}", chu, re.DOTALL)
    if not m:
        raise ValueError("LLM không trả JSON")
    return json.loads(m.group(0)), u


def chay_nhieu(ten: str, viec: dict[str, tuple[str, str]], luong: int = 8, thu_muc: Path = DATA) -> dict[str, dict]:
    """viec: {khóa: (hệ thống, nội dung)}. Trả {khóa: JSON}. Câu trả lời cất theo khóa kèm mã băm của đề bài, nên
    cùng câu hỏi mà đề bài đổi thì gọi lại, còn đề bài y hệt thì dùng câu trả lời cũ. Cất trong thu_muc/<ten>.json."""
    f = thu_muc / f"{ten}.json"
    da = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    luu = {k: f"{k}|{hashlib.sha1(''.join(v).encode()).hexdigest()[:12]}" for k, v in viec.items()}
    can = {luu[k]: v for k, v in viec.items() if luu[k] not in da}
    lan = {"vao": 0, "ra": 0}

    def mot(k):
        try:
            kq, u = goi(*can[k])
        except Exception as e:  # noqa: BLE001 - một câu hỏng không làm dừng cả lượt
            print(f"  [{ten}] {k}: lỗi {e}")
            return
        with _khoa_ghi:
            da[k] = kq
            lan["vao"] += u["vao"]
            lan["ra"] += u["ra"]
            thu_muc.mkdir(exist_ok=True)
            f.write_text(json.dumps(da, ensure_ascii=False, indent=1), encoding="utf-8")

    if can:
        print(f"  [{ten}] gọi LLM cho {len(can)} câu")
        with ThreadPoolExecutor(luong) as ex:
            list(ex.map(mot, can))
        ghi_chi_phi(ten, len(can), lan, thu_muc)
    return {k: da[luu[k]] for k in viec if luu[k] in da}


def ghi_chi_phi(ten: str, so_lan: int, lan: dict, thu_muc: Path = DATA) -> None:
    """In và cộng dồn số token, tiền ước tính vào <thu_muc>/usage.json."""
    usd = lan["vao"] / 1e6 * GIA[0] + lan["ra"] / 1e6 * GIA[1]
    print(f"  [{ten}] {so_lan} lần gọi: {lan['vao']:,} token vào, {lan['ra']:,} token ra, ~{usd:.4f} USD")
    f = thu_muc / "usage.json"
    tong = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    t = tong.setdefault(ten, {"lan_goi": 0, "vao": 0, "ra": 0})
    t["lan_goi"] += so_lan
    t["vao"] += lan["vao"]
    t["ra"] += lan["ra"]
    t["usd_uoc_tinh"] = round(t["vao"] / 1e6 * GIA[0] + t["ra"] / 1e6 * GIA[1], 4)
    f.write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
