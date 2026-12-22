"""Phần dùng chung của các thí nghiệm: nạp bộ tìm và câu hỏi, chấm các cách xếp hạng, in và cất bảng kết quả.

Mỗi thí nghiệm là một file chạy riêng (python -m retrieval.experiments.<tên>): nó so vài phương án của MỘT thành phần
trên cùng bộ câu hỏi, in bảng và cất vào results/<tên>.json. Không thí nghiệm nào gọi LLM (trừ llm_filter và signal_pruning khi có --goi):
khái niệm, đoạn giả, doc2query và câu trả lời của bước lọc đều đọc từ phần đã cất trong retrieval/data.

Tín hiệu của bộ tìm cho cả bộ câu hỏi tính một lần rồi cất ở data/signals.json (vài phút lần đầu); file tự tính lại
khi chỉ mục hoặc phần LLM đã cất thay đổi.
"""
from __future__ import annotations

import hashlib
import json
from functools import cache
from pathlib import Path
from typing import Callable

from retrieval import evaluate
from retrieval.experiments.extra_signals import DEK21, TimKiem9, hyde
from retrieval.index.chunk import DATA
from retrieval.search.concepts import khai_niem
from retrieval.search.embedding import VN_LAW

KET_QUA = Path(__file__).resolve().parent / "results"
NGUON = ["chunks.jsonl", "khai_niem.json", "hyde.json", "doc2query.json"]     # tín hiệu phụ thuộc các file này


@cache
def bo_tim() -> TimKiem9:
    """Bộ tìm đủ 9 tín hiệu: 5 tín hiệu của hệ thống và 4 tín hiệu đã bỏ (extra_signals.py)."""
    return TimKiem9()


@cache
def cau_hoi() -> list[dict]:
    """Các câu của benchmark: {id, cau_hoi, nhan}."""
    return evaluate.doc_cau_hoi(set(bo_tim().ten_dieu))


@cache
def dieu_chung() -> dict[str, list[str]]:
    """{id câu: [Điều chung của câu]} - tập câu "Điều đi kèm"."""
    return evaluate.doc_dieu_chung(set(bo_tim().ten_dieu))


@cache
def khai_niem_va_doan() -> tuple[dict, dict]:
    hoi = {q["id"]: q["cau_hoi"] for q in cau_hoi()}
    return khai_niem(hoi), hyde(hoi)


@cache
def tin_hieu() -> dict[str, dict[str, list[int]]]:
    """{id câu: {tên tín hiệu: danh sách Điều đã xếp hạng}} cho cả bộ câu hỏi."""
    dau_vet = hashlib.sha1(b"".join((DATA / ten).read_bytes() for ten in NGUON)).hexdigest()
    f = DATA / "signals.json"
    if f.exists():
        da_cat = json.loads(f.read_text(encoding="utf-8"))
        if da_cat["dau_vet"] == dau_vet:
            return da_cat["tin_hieu"]
    ts, cau = bo_tim(), cau_hoi()
    kn, doan = khai_niem_va_doan()
    for model in (VN_LAW, DEK21):                                             # mã hóa cả lô một lần, cất lại
        model.ma_hoa([q["cau_hoi"] for q in cau])
    VN_LAW.ma_hoa([k for q in cau for k in kn.get(q["id"], [])] + [d for d in doan.values() if d])
    ket = {}
    for i, q in enumerate(cau):
        ket[q["id"]] = ts.tin_hieu(q["cau_hoi"], kn.get(q["id"]), doan.get(q["id"], ""))
        if (i + 1) % 200 == 0:
            print(f"  tính tín hiệu: {i + 1}/{len(cau)} câu")
    f.write_text(json.dumps({"dau_vet": dau_vet, "tin_hieu": ket}), encoding="utf-8")
    return ket


def ma(ds: list[int]) -> list[str]:
    """Vị trí Điều -> mã Điều."""
    ten = bo_tim().ten_dieu
    return [ten[i] for i in ds]


def do(xep_hang: Callable[[dict], dict[str, list[str]]], nhan: dict[str, list[str]] | None = None,
       cac_k: tuple[int, ...] = (5, 10, 20, 25)) -> dict:
    """Chấm các phương án trên bộ câu hỏi.

    xep_hang(câu) trả {tên phương án: danh sách mã Điều đã xếp hạng} cho một câu.
    nhan: {id câu: nhãn} để chấm trên một tập con với nhãn khác (tập Điều chung); bỏ trống = cả bộ, nhãn gốc.
    cac_k: các mức k của R@k.
    Trả {tên phương án: {chỉ số: trung bình}}.
    """
    diem = {}
    for q in cau_hoi():
        if nhan is not None and q["id"] not in nhan:
            continue
        nhan_cau = q["nhan"] if nhan is None else nhan[q["id"]]
        for phuong_an, ds in xep_hang(q).items():
            diem.setdefault(phuong_an, []).append(evaluate.cham(ds, nhan_cau, cac_k))
    return evaluate.trung_binh(diem)


def bao_cao(ten: str, cac_bang: dict[str, dict], ghi_chu: str = "") -> None:
    """In các bảng {tiêu đề bảng: {phương án: {chỉ số: giá trị}}} và cất vào results/<ten>.json."""
    for tieu_de, bang in cac_bang.items():
        rong = max(len(p) for p in bang) + 2
        cot = list(next(iter(bang.values())))                     # tên các chỉ số
        o = max([8] + [len(c) + 2 for c in cot] + [len(x) + 2 for so in bang.values() for x in so.values() if isinstance(x, str)])
        print(f"\n{tieu_de}\n{'':{rong}}" + "".join(f"{c:>{o}}" for c in cot))
        for phuong_an, so in bang.items():
            print(f"{phuong_an:{rong}}" + "".join(f"{so[c]:>{o}}" if isinstance(so[c], str) else f"{so[c]:>{o}.4f}"
                                                  for c in cot))
    if ghi_chu:
        print("\n" + ghi_chu)
    KET_QUA.mkdir(exist_ok=True)
    noi_dung = {"so_cau": len(cau_hoi()), "ghi_chu": ghi_chu, "bang": cac_bang}
    (KET_QUA / f"{ten}.json").write_text(json.dumps(noi_dung, ensure_ascii=False, indent=1), encoding="utf-8")
