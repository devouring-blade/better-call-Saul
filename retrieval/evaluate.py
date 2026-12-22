"""Đo bộ tìm trên bộ câu hỏi thật (data/benchmark/real_questions.csv). Nhãn của mỗi câu là các Điều được viện dẫn trong câu trả lời.

Nhãn trỏ tới Điều không còn trong kho hiện hành thì bỏ; câu không còn nhãn nào thì bỏ. Không gọi LLM: khái niệm và câu
trả lời của bước lọc đọc từ phần đã cất.

Mỗi dòng của bảng thêm một thứ vào dòng trước:
  comBM25 -> + embedding -> + khái niệm -> + doc2query (tới đây trọng số bằng nhau) -> trọng số đã chốt
  đi kèm: chèn hạng 11-20   không LLM: giữ 10 Điều đầu, phần sau xếp lại theo điểm có cộng điểm đi kèm
  đi kèm đề cử + LLM lọc    LLM chọn trong 35 Điều đầu + 15 Điều bảng tra đề cử; đây là cách hệ thống dùng
Đo thêm trên tập câu "Điều đi kèm" (data/benchmark/real_questions_extra_labels.csv), chỉ chấm các Điều chung của câu (BLHS 51, 38 ...).
Chỉ số (trung bình trên các câu):  MRR = 1 / hạng của nhãn đúng đầu tiên;  P@1;  R@k = số nhãn trong k Điều đầu / số nhãn.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from retrieval import companion, filter, pipeline
from retrieval.index.chunk import DATA
from retrieval.search.concepts import khai_niem
from retrieval.search.embedding import VN_LAW
from retrieval.search.searcher import TimKiem

BENCHMARK = Path(__file__).resolve().parent.parent / "data" / "benchmark" / "real_questions.csv"
DI_KEM = BENCHMARK.with_name("real_questions_extra_labels.csv")
COT = ["MRR", "P@1", "R@5", "R@10", "R@20", "R@25"]
BUOC = [("comBM25", ["q_bm25"]), ("+ embedding", ["q_vn_law"]), ("+ khái niệm", ["kn_bm25", "kn_emb_rieng"]),
        ("+ doc2query", ["dq_emb"])]
FILE_LOC = "loc_5_tin_hieu"          # câu trả lời của LLM lọc, đã cất trong data/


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


def cac_cach_xep(ts: TimKiem, tin_hieu: dict[str, list[int]], tim: list[tuple[str, float]]) -> dict[str, list[str]]:
    """Các dòng không cần LLM lọc của một câu: {tên dòng: danh sách Điều}. tim: 50 Điều của trọng số đã chốt."""
    ket, dung = {}, []
    for ten, them in BUOC:                                                    # cộng dồn từng nhóm tín hiệu
        dung += them
        ket[ten] = [ts.ten_dieu[i] for i in ts.gop(tin_hieu, dict.fromkeys(dung, 1.0))]
    ket["trọng số đã chốt"] = [m for m, _ in tim]
    ket["đi kèm: chèn hạng 11-20"] = [x["ma"] for x in companion.ap_dung(tim, giu=10, k=50)]
    return ket


def danh_gia() -> dict:
    ts = pipeline.bo_tim()
    cau = doc_cau_hoi(set(ts.ten_dieu))
    chung = doc_dieu_chung(set(ts.ten_dieu))
    kn = khai_niem({q["id"]: q["cau_hoi"] for q in cau})
    VN_LAW.ma_hoa([q["cau_hoi"] for q in cau] + [k for ds in kn.values() for k in ds])        # mã hóa cả lô một lần

    # 1. tìm và đề cử: các dòng không cần LLM, và 50 ứng viên đưa cho LLM lọc
    ket, ung_vien = {}, {}                                                    # {id câu: {tên dòng: danh sách Điều}}, {id câu: [mã]}
    for q in cau:
        tin_hieu = ts.tin_hieu(q["cau_hoi"], kn.get(q["id"]))
        tim = ts.xep_hang(tin_hieu)
        ket[q["id"]] = cac_cach_xep(ts, tin_hieu, tim)
        ung_vien[q["id"]] = [x["ma"] for x in companion.de_cu(tim)]

    # 2. lọc: đọc câu trả lời đã cất; Điều được chọn lên đầu, phần còn lại của bộ tìm theo sau
    de = {q["id"]: filter.de_bai(q["cau_hoi"], ung_vien[q["id"]], pipeline.dieu_hien_hanh()) for q in cau}
    tra_loi = filter.loc_ca_bo(FILE_LOC, de)
    so_chon = []
    for id_, dong in ket.items():
        chon = filter.duoc_chon(ung_vien[id_], tra_loi.get(id_))
        dong["đi kèm đề cử + LLM lọc"] = chon + [m for m in dong["trọng số đã chốt"] if m not in chon]
        so_chon.append(len(chon))

    # 3. chấm
    diem, diem_chung = {}, {}
    for q in cau:
        for ten, ds in ket[q["id"]].items():
            diem.setdefault(ten, []).append(cham(ds, q["nhan"]))
            if q["id"] in chung:
                diem_chung.setdefault(ten, []).append(cham(ds, chung[q["id"]]))

    kq = {"so_cau": len(cau), "ket_qua": trung_binh(diem),
          "so_cau_dieu_chung": len(next(iter(diem_chung.values()))), "ket_qua_dieu_chung": trung_binh(diem_chung),
          "so_dieu_llm_chon": round(sum(so_chon) / len(so_chon), 2), "so_cau_co_llm_loc": len(tra_loi)}
    (DATA / "evaluate.json").write_text(json.dumps(kq, ensure_ascii=False, indent=1), encoding="utf-8")
    return kq
