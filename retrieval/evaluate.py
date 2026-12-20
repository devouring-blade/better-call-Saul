"""Đo bộ tìm trên bộ câu hỏi thật (benchmark/benchmark.csv). Nhãn của mỗi câu là các Điều được viện dẫn trong câu trả lời.

Nhãn trỏ tới Điều không còn trong kho hiện hành thì bỏ; câu không còn nhãn nào thì bỏ. Khái niệm và đoạn giả đọc từ
phần đã cất (llm.py), không gọi LLM.

Các dòng cộng dồn tín hiệu (trọng số bằng nhau), rồi tới trọng số đã chốt, rồi các cách dùng bảng Điều đi kèm:
  comBM25 -> + embedding -> + khái niệm -> + HyDE -> + doc2query -> trọng số đã chốt
  đi kèm: chèn hạng 11-20   không LLM: giữ 10 Điều đầu, phần sau xếp lại theo điểm có cộng điểm đi kèm
  LLM lọc, không đi kèm     LLM chọn trong 35 Điều đầu của bộ tìm, Điều được chọn xếp lên đầu (dòng đối chứng)
  đi kèm đề cử + LLM lọc    LLM chọn trong 35 Điều đầu + 15 Điều bảng tra đề cử (cách hệ thống dùng)
Hai dòng LLM chỉ khác nhau ở 15 Điều bảng tra đề cử. Câu trả lời của LLM đọc từ phần đã cất.
Đo thêm trên tập câu "Điều đi kèm" (benchmark/dieu_di_kem.csv), chỉ chấm các Điều chung của câu (BLHS 51, 38 ...).
Chỉ số (trung bình trên các câu):  MRR = 1 / hạng của nhãn đúng đầu tiên;  P@1;  R@k = số nhãn trong k Điều đầu / số nhãn.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from retrieval import companion, llm
from retrieval.chunk import DATA, doc_dieu, ma
from retrieval.embedding import ma_hoa
from retrieval.search import W, TimKiem, rrf

BENCHMARK = Path(__file__).resolve().parent.parent / "benchmark" / "benchmark.csv"
DI_KEM = BENCHMARK.with_name("dieu_di_kem.csv")
COT = ["MRR", "P@1", "R@5", "R@10", "R@20", "R@25"]
BUOC = [("comBM25", ["q_bm25"]), ("+ embedding", ["q_vn_law", "q_dek21"]),
        ("+ khái niệm", ["kn_bm25", "kn_bm25_rieng", "kn_emb_rieng"]), ("+ HyDE", ["hyde_bm25", "hyde_emb"]),
        ("+ doc2query", ["dq_emb"])]


def doc_cau_hoi(co_trong_kho: set[str]) -> list[dict]:
    ds = []
    for r in csv.DictReader(BENCHMARK.open(encoding="utf-8-sig")):
        nhan = [x.strip() for x in r["nhan"].split(";") if x.strip() in co_trong_kho]
        if nhan:
            ds.append({"id": r["id"], "cau_hoi": r["cau_hoi"], "nhan": nhan})
    return ds


def cham(dieu: list[str], nhan: list[str]) -> dict:
    hang = [dieu.index(n) + 1 for n in nhan if n in dieu]
    return {"MRR": 1 / min(hang) if hang else 0.0, "P@1": float(1 in hang)} | {
        f"R@{k}": sum(h <= k for h in hang) / len(nhan) for k in (5, 10, 20, 25)}


def danh_gia() -> dict:
    ts = TimKiem()
    cau = doc_cau_hoi(set(ts.ten_dieu))
    hoi = {q["id"]: q["cau_hoi"] for q in cau}
    kn, doan = llm.khai_niem(hoi), llm.hyde(hoi)
    for m in ("vn_law", "dek21"):                                             # mã hóa cả lô một lần, cất lại
        ma_hoa(m, [q["cau_hoi"] for q in cau])
    ma_hoa("vn_law", [k for q in cau for k in kn.get(q["id"], [])] + [d for d in doan.values() if d])
    chung = {}                                                                # câu có nhãn là Điều chung (51, 38 BLHS ...)
    for r in csv.DictReader(DI_KEM.open(encoding="utf-8-sig")):               # mỗi dòng một nhãn; chỉ lấy nhãn đã kiểm là thật
        if r["loai"] == "that" and f"{r['bo_luat']} - {r['dieu_chung']}" in ts.ten_dieu:
            chung.setdefault(r["id"], []).append(f"{r['bo_luat']} - {r['dieu_chung']}")

    dieu = {ma(d): d for d in doc_dieu()}
    cac_ket, de = {}, {"loc": {}, "loc_khong_di_kem": {}}
    for q in cau:
        xep = ts.tin_hieu(q["cau_hoi"], kn.get(q["id"]), doan.get(q["id"], ""))
        ket, dung = {}, []
        for ten, them in BUOC:
            dung += them
            ket[ten] = [ts.ten_dieu[i] for i in ts.gop(xep, dict.fromkeys(dung, 1.0))]
        d = rrf(xep, W, len(ts.ten_dieu))
        ung_vien = [(ts.ten_dieu[i], float(d[i])) for i in ts.gop(xep, W)[:50]]
        ket["trọng số đã chốt"] = [m for m, _ in ung_vien]
        ket["đi kèm: chèn hạng 11-20"] = [x["ma"] for x in companion.ap_dung(ung_vien, giu=10, k=50)]
        cac_ket[q["id"]] = ket
        de["loc"][q["id"]] = [x["ma"] for x in companion.de_cu(ung_vien)]
        de["loc_khong_di_kem"][q["id"]] = ket["trọng số đã chốt"][:35]
    loc = {ten: llm.loc(ten, {q["id"]: llm.de_loc(q["cau_hoi"], ds[q["id"]], dieu) for q in cau}) for ten, ds in de.items()}
    diem, diem_chung, so_chon = {}, {}, {}
    for q in cau:
        ket = cac_ket[q["id"]]
        for ten, dong in (("loc_khong_di_kem", "LLM lọc, không đi kèm"), ("loc", "đi kèm đề cử + LLM lọc")):
            chon = llm.chon_loc(de[ten][q["id"]], loc[ten].get(q["id"]))
            ket[dong] = chon + [m for m in ket["trọng số đã chốt"] if m not in chon]
            so_chon.setdefault(dong, []).append(len(chon))
        for ten, ds in ket.items():
            diem.setdefault(ten, []).append(cham(ds, q["nhan"]))
            if q["id"] in chung:
                diem_chung.setdefault(ten, []).append(cham(ds, chung[q["id"]]))
    tb = lambda bang: {ten: {c: round(sum(x[c] for x in ds) / len(ds), 4) for c in COT} for ten, ds in bang.items()}
    kq = {"so_cau": len(cau), "ket_qua": tb(diem),
          "so_cau_dieu_chung": len(next(iter(diem_chung.values()))), "ket_qua_dieu_chung": tb(diem_chung),
          "so_dieu_llm_chon": {ten: round(sum(x) / len(x), 2) for ten, x in so_chon.items()},
          "so_cau_co_llm_loc": {ten: len(x) for ten, x in loc.items()}}
    (DATA / "evaluate.json").write_text(json.dumps(kq, ensure_ascii=False, indent=1), encoding="utf-8")
    return kq
