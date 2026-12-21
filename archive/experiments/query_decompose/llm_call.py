"""Gọi Haiku thẳng API Anthropic (khóa ANTHROPIC_API_KEY trong .env như tầng 1) và cất câu trả lời.

Khác experiments/proposed/llm.py ở chỗ đặt max_tokens vừa với câu trả lời và tắt thinking, để Haiku không viết dài
trước JSON. Mỗi câu trả lời cất trong data/<tên>.json theo khóa kèm mã băm của đề bài; số token thật (kể cả token
cache) cộng dồn vào data/usage.json.
"""
from __future__ import annotations

import hashlib
import json
import re
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

from experiments.data_processing.b2_sua_doi.llm import nap_env

DATA = Path(__file__).resolve().parent / "data"
MODEL = "claude-haiku-5-5"
GIA = (0.10, 0.50)  # USD / 1 triệu token vào, ra
_khoa = threading.Lock()
_client = None
_tat_thinking = True


def goi(he_thong: str, noi_dung: str, toi_da: int) -> tuple[str, dict, str]:
    """Trả (chữ LLM viết, số token, stop_reason)."""
    global _client, _tat_thinking
    if _client is None:
        nap_env()
        _client = anthropic.Anthropic()
    tham_so = dict(model=MODEL, max_tokens=toi_da, system=he_thong, messages=[{"role": "user", "content": noi_dung}])
    try:
        r = _client.messages.create(**tham_so, **({"thinking": {"type": "disabled"}} if _tat_thinking else {}))
    except anthropic.BadRequestError as e:
        if not _tat_thinking or "thinking" not in str(e):
            raise
        _tat_thinking = False  # API không nhận tham số thinking: bỏ đi
        r = _client.messages.create(**tham_so)
    chu = "".join(b.text for b in r.content if b.type == "text")
    u = r.usage
    dem = {"vao": u.input_tokens, "ra": u.output_tokens,
           "cache_ghi": u.cache_creation_input_tokens or 0, "cache_doc": u.cache_read_input_tokens or 0}
    return chu, dem, r.stop_reason


def doc_json(chu: str, ly_do: str) -> dict:
    m = re.search(r"\{.*\}", chu, re.DOTALL)
    if not m:
        raise ValueError(f"LLM không trả JSON (stop_reason {ly_do})")
    return json.loads(m.group(0))


def usd(t: dict) -> float:
    vao = t["vao"] + 1.25 * t.get("cache_ghi", 0) + 0.1 * t.get("cache_doc", 0)
    return vao / 1e6 * GIA[0] + t["ra"] / 1e6 * GIA[1]


def chay_nhieu(ten: str, viec: dict[str, tuple[str, str]], toi_da: int, luong: int = 8) -> dict[str, dict]:
    """viec: {khóa: (hệ thống, nội dung)}. Trả {khóa: JSON}; câu lỗi không có trong kết quả."""
    f = DATA / f"{ten}.json"
    da = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    luu = {k: f"{k}|{hashlib.sha1(''.join(v).encode()).hexdigest()[:12]}" for k, v in viec.items()}
    can = {luu[k]: v for k, v in viec.items() if luu[k] not in da}
    lan = {"lan_goi": 0, "loi": 0, "vao": 0, "ra": 0, "cache_ghi": 0, "cache_doc": 0}

    def mot(k):
        u = {}
        try:
            chu, u, ly_do = goi(*can[k], toi_da)
            kq = doc_json(chu, ly_do)
        except Exception as e:  # noqa: BLE001 - một câu hỏng không làm dừng cả lượt
            print(f"  [{ten}] {k}: lỗi {e}")
            with _khoa:
                lan["lan_goi"] += 1
                lan["loi"] += 1
                for x in u:
                    lan[x] += u[x]
            return
        with _khoa:
            da[k] = kq
            lan["lan_goi"] += 1
            for x in u:
                lan[x] += u[x]
            ghi(f, da)

    if can:
        print(f"  [{ten}] gọi LLM cho {len(can)} câu")
        try:
            with ThreadPoolExecutor(luong) as ex:
                list(ex.map(mot, can))
        finally:  # lượt hỏng giữa chừng vẫn ghi số token đã tiêu
            ghi_chi_phi(ten, lan)
    return {k: da[luu[k]] for k in viec if luu[k] in da}


def ghi(f: Path, da: dict) -> None:
    """Ghi tệp tạm rồi thay; Windows đôi khi khóa tệp đích một lúc nên thử lại vài lần."""
    DATA.mkdir(exist_ok=True)
    tam = f.with_suffix(".tmp")
    tam.write_text(json.dumps(da, ensure_ascii=False, indent=1), encoding="utf-8")
    for lan in range(10):
        try:
            os.replace(tam, f)
            return
        except OSError:
            if lan == 9:
                raise
            time.sleep(0.5)


def ghi_chi_phi(ten: str, lan: dict) -> None:
    """Cộng dồn số token và tiền vào data/usage.json. Lần gọi lỗi vẫn tính token."""
    print(f"  [{ten}] {lan['lan_goi']} lần gọi ({lan['loi']} lỗi): {lan['vao']:,} vào, {lan['ra']:,} ra, "
          f"~{usd(lan):.4f} USD")
    f = DATA / "usage.json"
    tong = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    t = tong.setdefault(ten, dict.fromkeys(lan, 0))
    for x in lan:
        t[x] = t.get(x, 0) + lan[x]
    t["usd"] = round(usd(t), 4)
    ghi(f, tong)


def du_kien(ten: str, so_cau: int) -> float:
    """Tiền dự kiến cho so_cau câu, theo trung bình mỗi lần gọi đã ghi trong usage.json."""
    f = DATA / "usage.json"
    t = (json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}).get(ten)
    return usd(t) / t["lan_goi"] * so_cau if t and t["lan_goi"] else 0.0
