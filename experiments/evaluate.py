"""Phần dùng chung cho mọi cấp thí nghiệm: đọc chunk, đọc hai bộ câu hỏi, chấm điểm.

Hệ thống tìm trên chunk, nhưng nhãn của benchmark là Điều, nên danh sách chunk được gộp về Điều: Điều xếp hạng theo
chunk tốt nhất của nó. Mọi chỉ số tính trên danh sách Điều đó.

Hai bộ câu hỏi chấm riêng:
  thuc_te  benchmark/benchmark.csv      (câu hỏi thật, nhãn là Điều được viện dẫn trong câu trả lời)
  ai       AI_benchmark/cau_hoi*.csv    (câu hỏi sinh bằng AI, chỉ dùng nhãn chính)
Nhãn trỏ tới Điều không có trong kho hiện hành thì bỏ; câu không còn nhãn nào thì bỏ.

Chỉ số, theo bài "Tối ưu hóa các chiến lược truy xuất cho các hệ thống RAG pháp lý tiếng Việt" (k = số Điều đầu
danh sách, lấy trung bình trên các câu):
  precision@k  số nhãn nằm trong top k / k
  recall@k     số nhãn nằm trong top k / số nhãn của câu
  mrr          1 / thứ hạng của nhãn đúng đầu tiên (0 nếu không có nhãn nào trong 50 Điều đầu)
Mỗi câu chỉ có 1 đến vài nhãn nên precision@k với k lớn luôn thấp; precision chỉ xem ở k nhỏ.
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
CHUNKS = GOC / "experiments" / "preprocessing" / "data" / "chunks.jsonl"
BO_CAU_HOI = {
    "thuc_te": [GOC / "benchmark" / "benchmark.csv"],
    "ai": sorted((GOC / "AI_benchmark").glob("cau_hoi*.csv")),
}
COT = ["precision@1", "precision@3", "precision@5", "recall@3", "recall@5", "recall@10", "mrr"]
TOP = 50  # số Điều giữ lại cho mỗi câu


def doc_chunks() -> list[dict]:
    return [json.loads(l) for l in CHUNKS.read_text(encoding="utf-8").splitlines() if l.strip()]


def ma_dieu(c: dict) -> str:
    return f"{c['bo_luat']} - {c['so_dieu']}"


def doc_cau_hoi(ten: str, co_trong_kho: set[str]) -> list[dict]:
    ds = []
    for f in BO_CAU_HOI[ten]:
        for r in csv.DictReader(f.open(encoding="utf-8-sig")):
            nhan = [x.strip() for x in r["nhan"].split(";") if x.strip() in co_trong_kho]
            if nhan:
                ds.append({"id": r["id"], "cau_hoi": r["cau_hoi"], "nhan": nhan})
    return ds


def chia_dev_test(cau: list[dict], ti_le_dev: float = 0.3) -> tuple[list[dict], list[dict]]:
    """Chia ngẫu nhiên (hạt giống 0): dev để chọn tham số, test để báo cáo. Mọi cấp dùng chung cách chia này."""
    tron = cau[:]
    random.Random(0).shuffle(tron)
    dev = {q["id"] for q in tron[:round(len(tron) * ti_le_dev)]}
    return [q for q in cau if q["id"] in dev], [q for q in cau if q["id"] not in dev]


def gop_ve_dieu(thu_tu: list[int], chunks: list[dict]) -> list[str]:
    """Danh sách chỉ số chunk đã xếp hạng -> danh sách Điều, mỗi Điều một lần, giữ thứ tự xuất hiện đầu tiên."""
    ket, da = [], set()
    for i in thu_tu:
        d = ma_dieu(chunks[i])
        if d not in da:
            da.add(d)
            ket.append(d)
            if len(ket) == TOP:
                break
    return ket


def cham(dieu: list[str], nhan: list[str]) -> dict:
    hang = [dieu.index(n) + 1 for n in nhan if n in dieu]
    kq = {}
    for k in (1, 3, 5):
        kq[f"precision@{k}"] = sum(h <= k for h in hang) / k
    for k in (3, 5, 10):
        kq[f"recall@{k}"] = sum(h <= k for h in hang) / len(nhan)
    kq["mrr"] = 1 / min(hang) if hang else 0.0
    return kq


def chay(ten_cap: str, tim, thu_muc: Path, ten: str) -> dict:
    """tim(cau_hoi) -> danh sách chỉ số chunk theo thứ tự giảm dần độ liên quan.
    Ghi thu_muc/data/<ten>_<bộ>.csv (từng câu) và thu_muc/data/<ten>_summary.json (trung bình), trả về phần trung bình."""
    chunks = doc_chunks()
    co_trong_kho = {ma_dieu(c) for c in chunks}
    out = thu_muc / "data"
    out.mkdir(exist_ok=True)
    tong = {}
    for bo in BO_CAU_HOI:
        dong = []
        for q in doc_cau_hoi(bo, co_trong_kho):
            dieu = gop_ve_dieu(tim(q["cau_hoi"]), chunks)
            dong.append({"id": q["id"], "nhan": "; ".join(q["nhan"])} | cham(dieu, q["nhan"])
                        | {"top10": "; ".join(dieu[:10])})
        with (out / f"{ten}_{bo}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(dong[0]))
            w.writeheader()
            w.writerows(dong)
        tong[bo] = {"so_cau": len(dong)} | {c: round(sum(d[c] for d in dong) / len(dong), 4) for c in COT}
    (out / f"{ten}_summary.json").write_text(json.dumps({"cap": ten_cap} | tong, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    in_bang(ten_cap, tong)
    return tong


def in_bang(ten_cap: str, tong: dict) -> None:
    print(ten_cap)
    print(f"{'bo':14}{'so_cau':>8}" + "".join(f"{c:>13}" for c in COT))
    for bo, kq in tong.items():
        print(f"{bo:14}{kq['so_cau']:>8}" + "".join(f"{kq[c]:>13.4f}" for c in COT))
