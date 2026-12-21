"""Gọi thẳng API Anthropic cho việc hỏi Chương: tắt thinking, max_tokens thấp, cache đề bài hệ thống (prompt caching).

Khóa ANTHROPIC_API_KEY lấy từ .env như data_processing/b2_sua_doi/llm.py. Câu trả lời cất trong <thu_muc>/<ten>.json
theo khóa kèm mã băm đề bài; câu bị cắt ở max_tokens hoặc không đọc được JSON thì không cất, tính là hỏng.
Số token (cả đọc / ghi cache) và tiền cộng dồn vào <thu_muc>/usage.json.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

from experiments.data_processing.b2_sua_doi.llm import nap_env

MODEL = "claude-haiku-5-5"
GIA = (0.10, 0.50)        # USD / 1 triệu token vào, ra
HE_SO_CACH = (0.1, 1.25)  # đọc cache, ghi cache so với giá vào
MAX_TOKENS = 100
_khoa = threading.Lock()
_client = None


def _mot(he_thong: str, noi_dung: str) -> tuple[dict | None, dict]:
    """Trả (JSON hoặc None nếu bị cắt / không đọc được, số token)."""
    global _client
    if _client is None:
        nap_env()
        _client = anthropic.Anthropic()
    r = _client.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, thinking={"type": "disabled"},
        system=[{"type": "text", "text": he_thong, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": noi_dung}])
    u = {"vao": r.usage.input_tokens, "ra": r.usage.output_tokens,
         "cache_doc": r.usage.cache_read_input_tokens or 0, "cache_ghi": r.usage.cache_creation_input_tokens or 0}
    chu = "".join(b.text for b in r.content if b.type == "text")
    m = re.search(r"\{.*\}", chu, re.DOTALL)
    if r.stop_reason == "max_tokens" or not m:
        return None, u
    try:
        return json.loads(m.group(0)), u
    except ValueError:
        return None, u


def usd(u: dict) -> float:
    return (u["vao"] + HE_SO_CACH[0] * u["cache_doc"] + HE_SO_CACH[1] * u["cache_ghi"]) / 1e6 * GIA[0] \
        + u["ra"] / 1e6 * GIA[1]


def chay_nhieu(ten: str, viec: dict[str, tuple[str, str]], thu_muc: Path, luong: int = 8) -> tuple[dict, int]:
    """viec: {khóa: (hệ thống, nội dung)}. Trả ({khóa: JSON}, số câu hỏng trong lượt này). Câu đầu gọi riêng để ghi
    cache, các câu sau gọi song song và đọc cache."""
    f = thu_muc / f"{ten}.json"
    da = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    luu = {k: f"{k}|{hashlib.sha1(''.join(v).encode()).hexdigest()[:12]}" for k, v in viec.items()}
    can = [k for k in viec if luu[k] not in da]
    lan = {"lan_goi": 0, "vao": 0, "ra": 0, "cache_doc": 0, "cache_ghi": 0}
    hong = []

    def mot(k):
        try:
            kq, u = _mot(*viec[k])
        except Exception as e:  # noqa: BLE001 - một câu hỏng không làm dừng cả lượt
            print(f"  [{ten}] {k}: lỗi {e}")
            hong.append(k)
            return
        with _khoa:
            for x in u:
                lan[x] += u[x]
            lan["lan_goi"] += 1
            if kq is None:
                hong.append(k)
                return
            da[luu[k]] = kq
            f.write_text(json.dumps(da, ensure_ascii=False, indent=1), encoding="utf-8")

    if can:
        print(f"  [{ten}] gọi LLM cho {len(can)} câu")
        mot(can[0])
        with ThreadPoolExecutor(luong) as ex:
            list(ex.map(mot, can[1:]))
        ghi_chi_phi(ten, lan, thu_muc)
    return {k: da[luu[k]] for k in viec if luu[k] in da}, len(hong)


def ghi_chi_phi(ten: str, lan: dict, thu_muc: Path) -> None:
    print(f"  [{ten}] {lan}, ~{usd(lan):.4f} USD")
    f = thu_muc / "usage.json"
    tong = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    t = tong.setdefault(ten, dict.fromkeys(lan, 0))
    for x in lan:
        t[x] = t.get(x, 0) + lan[x]
    t["usd_uoc_tinh"] = round(usd(t), 4)
    f.write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
