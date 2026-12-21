"""Đo bộ tìm trên bộ câu hỏi thật (data/benchmark/real_questions.csv). Nhãn của mỗi câu là các Điều được viện dẫn trong câu trả lời.

Nhãn trỏ tới Điều không còn trong kho hiện hành thì bỏ; câu không còn nhãn nào thì bỏ. Khái niệm và đoạn giả đọc từ
phần đã cất (llm.py), không gọi LLM.

Các dòng cộng dồn tín hiệu (trọng số bằng nhau), rồi tới trọng số đã chốt, rồi các cách dùng bảng Điều đi kèm:
  comBM25 -> + embedding -> + khái niệm -> + HyDE -> + doc2query -> trọng số đã chốt
  đi kèm: chèn hạng 11-20   không LLM: giữ 10 Điều đầu, phần sau xếp lại theo điểm có cộng điểm đi kèm
  LLM lọc, không đi kèm     LLM chọn trong 35 Điều đầu của bộ tìm, Điều được chọn xếp lên đầu (dòng đối chứng)
  đi kèm đề cử + LLM lọc    LLM chọn trong 35 Điều đầu + 15 Điều bảng tra đề cử (cách hệ thống dùng)
Hai dòng LLM chỉ khác nhau ở 15 Điều bảng tra đề cử. Câu trả lời của LLM đọc từ phần đã cất.
Đo thêm trên tập câu "Điều đi kèm" (data/benchmark/real_questions_extra_labels.csv), chỉ chấm các Điều chung của câu (BLHS 51, 38 ...).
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

BENCHMARK = Path(__file__).resolve().parent.parent / "data" / "benchmark" / "real_questions.csv"
DI_KEM = BENCHMARK.with_name("real_questions_extra_labels.csv")
COT = ["MRR", "P@1", "R@5", "R@10", "R@20", "R@25"]
BUOC = [("comBM25", ["q_bm25"]), ("+ embedding", ["q_vn_law", "q_dek21"]),
        ("+ khái niệm", ["kn_bm25", "kn_bm25_rieng", "kn_emb_rieng"]), ("+ HyDE", ["hyde_bm25", "hyde_emb"]),
        ("+ doc2query", ["dq_emb"])]


LOC = [("loc_khong_di_kem", "LLM lọc, không đi kèm"), ("loc", "đi kèm đề cử + LLM lọc")]   # (file cất, tên dòng)


def doc_cau_hoi(co_trong_kho: set[str]) -> list[dict]:
    ds = []
    with BENCHMARK.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            nhan = [x.strip() for x in r["nhan"].split(";") if x.strip() in co_trong_kho]
            if nhan:
                ds.append({"id": r["id"], "cau_hoi": r["cau_hoi"], "nhan": nhan})
    return ds


def doc_dieu_chung(co_trong_kho: set[str]) -> dict[str, list[str]]:
    """{id câu: [Điều chung của câu]} từ real_questions_extra_labels.csv (mỗi dòng một nhãn); chỉ lấy nhãn đã kiểm là thật."""
    chung = {}
    with DI_KEM.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            m = f"{r['bo_luat']} - {r['dieu_chung']}"
            if r["loai"] == "that" and m in co_trong_kho:
                chung.setdefault(r["id"], []).append(m)
    return chung


def cham(dieu: list[str], nhan: list[str], cac_k: tuple[int, ...] = (5, 10, 20, 25)) -> dict:
    """Chấm một danh sách Điều đã xếp hạng với các nhãn của câu: MRR, P@1 và R@k với từng k."""
    hang = [dieu.index(n) + 1 for n in nhan if n in dieu]                 # hạng của từng nhãn tìm thấy
    diem = {"MRR": 1 / min(hang) if hang else 0.0, "P@1": float(1 in hang)}
    for k in cac_k:
        diem[f"R@{k}"] = sum(h <= k for h in hang) / len(nhan)
    return diem


def trung_binh(bang: dict[str, list[dict]]) -> dict[str, dict]:
    """{tên dòng: [điểm từng câu]} -> {tên dòng: {chỉ số: trung bình}}."""
    ket = {}
    for ten, ds in bang.items():
        ket[ten] = {c: round(sum(x[c] for x in ds) / len(ds), 4) for c in ds[0]}
    return ket


def xep_khong_llm(ts: TimKiem, xep: dict[str, list[int]]) -> tuple[dict[str, list[str]], list[tuple[str, float]]]:
    """Các dòng không cần LLM lọc của một câu: {tên dòng: danh sách Điều}, và 50 ứng viên của trọng số đã chốt."""
    ket, dung = {}, []
    for ten, them in BUOC:                                                    # cộng dồn từng nhóm tín hiệu
        dung += them
        ket[ten] = [ts.ten_dieu[i] for i in ts.gop(xep, dict.fromkeys(dung, 1.0))]
    diem = rrf(xep, W, len(ts.ten_dieu))
    ung_vien = [(ts.ten_dieu[i], float(diem[i])) for i in ts.gop(xep, W)[:50]]
    ket["trọng số đã chốt"] = [m for m, _ in ung_vien]
    ket["đi kèm: chèn hạng 11-20"] = [x["ma"] for x in companion.ap_dung(ung_vien, giu=10, k=50)]
    return ket, ung_vien


def danh_gia() -> dict:
    ts = TimKiem()
    cau = doc_cau_hoi(set(ts.ten_dieu))
    hoi = {q["id"]: q["cau_hoi"] for q in cau}
    kn, doan = llm.khai_niem(hoi), llm.hyde(hoi)
    chung = doc_dieu_chung(set(ts.ten_dieu))
    dieu = {ma(d): d for d in doc_dieu()}

    for model in ("vn_law", "dek21"):                                         # mã hóa cả lô một lần, cất lại
        ma_hoa(model, [q["cau_hoi"] for q in cau])
    cac_khai_niem = [k for q in cau for k in kn.get(q["id"], [])]
    ma_hoa("vn_law", cac_khai_niem + [d for d in doan.values() if d])

    # 1. các dòng không cần LLM lọc, và danh sách ứng viên đưa cho LLM lọc
    cac_ket = {}                                                              # {id câu: {tên dòng: danh sách Điều}}
    ung_vien_loc = {"loc": {}, "loc_khong_di_kem": {}}                        # {file cất: {id câu: [mã Điều]}}
    for q in cau:
        xep = ts.tin_hieu(q["cau_hoi"], kn.get(q["id"]), doan.get(q["id"], ""))
        cac_ket[q["id"]], ung_vien = xep_khong_llm(ts, xep)
        ung_vien_loc["loc"][q["id"]] = [x["ma"] for x in companion.de_cu(ung_vien)]
        ung_vien_loc["loc_khong_di_kem"][q["id"]] = [m for m, _ in ung_vien[:35]]

    # 2. câu trả lời của LLM lọc (đọc từ phần đã cất)
    tra_loi = {}                                                              # {file cất: {id câu: JSON LLM trả}}
    for ten, ung_vien in ung_vien_loc.items():
        de = {q["id"]: llm.de_loc(q["cau_hoi"], ung_vien[q["id"]], dieu) for q in cau}
        tra_loi[ten] = llm.loc(ten, de)

    # 3. chấm
    diem, diem_chung, so_chon = {}, {}, {}
    for q in cau:
        ket = cac_ket[q["id"]]
        for ten, dong in LOC:                                                 # Điều LLM chọn lên đầu, phần còn lại theo sau
            chon = llm.chon_loc(ung_vien_loc[ten][q["id"]], tra_loi[ten].get(q["id"]))
            ket[dong] = chon + [m for m in ket["trọng số đã chốt"] if m not in chon]
            so_chon.setdefault(dong, []).append(len(chon))
        for dong, ds in ket.items():
            diem.setdefault(dong, []).append(cham(ds, q["nhan"]))
            if q["id"] in chung:
                diem_chung.setdefault(dong, []).append(cham(ds, chung[q["id"]]))

    kq = {"so_cau": len(cau), "ket_qua": trung_binh(diem),
          "so_cau_dieu_chung": len(next(iter(diem_chung.values()))), "ket_qua_dieu_chung": trung_binh(diem_chung),
          "so_dieu_llm_chon": {dong: round(sum(x) / len(x), 2) for dong, x in so_chon.items()},
          "so_cau_co_llm_loc": {ten: len(x) for ten, x in tra_loi.items()}}
    (DATA / "evaluate.json").write_text(json.dumps(kq, ensure_ascii=False, indent=1), encoding="utf-8")
    return kq
