"""Cấp 6: chấm mọi tín hiệu và cách gộp của search.py trên bộ câu hỏi thật, cùng cách chia dev/test với cấp 5 và
phương pháp đề xuất (evaluate.chia_dev_test).

Các dòng (trừ dòng "chỉ <tín hiệu>", các dòng R cộng dồn tín hiệu, trọng số bằng nhau):
  chỉ <tín hiệu>   từng tín hiệu một mình
  R1  RRF comBM25 + vn_law            (cùng nguồn với cấp 5, chỉ khác cách gộp)
  R2  R1 + dek21
  R3  R2 + khái niệm pháp lý (chuỗi)
  R4  R3 + khái niệm tìm riêng từng cái
  R5  R4 + HyDE
  R6  R5 + doc2query (= mọi tín hiệu)
  T   mọi tín hiệu, trọng số chọn trên dev (leo đồi từng tín hiệu, mức 0 / 0,5 / 1 / 2)
  TB  T + hạ điểm Điều khác bộ luật LLM đoán (hệ số chọn trên dev)
  TB+llm20 / TB+llm50   LLM xếp lại 20 / 50 Điều đầu của TB (chỉ trên test)
Tiêu chí chọn trên dev: trung bình của MRR và recall@20 (MRR cho câu trả lời đầu, recall@20 cho bước xếp lại).
Trọng số chọn được ghi vào data/weights.json để agent dùng.
"""
from __future__ import annotations

import csv
import json
import sys

import numpy as np

from experiments.evaluate import COT, chia_dev_test, doc_cau_hoi
from experiments.level4_embedding.embedding import ma_hoa
from experiments.level6_fusion import hyde
from experiments.level6_fusion.search import DATA, EMB_CAU_HOI, TIN_HIEU, TimKiem
from experiments.proposed import llm, step1_issues, step3_rerank

COT_THEM = COT + ["recall@20", "recall@50"]
MUC_W = [0, 0.5, 1, 2]
MUC_BO = [1, 0.7, 0.5, 0.3, 0.1, 0]
R = {"R1": ["q_bm25", "q_vn_law"], "R2": ["q_dek21"], "R3": ["kn_bm25", "kn_emb"],
     "R4": ["kn_bm25_rieng", "kn_emb_rieng"], "R5": ["hyde_bm25", "hyde_emb"], "R6": ["dq_bm25", "dq_emb"]}


def cham(dieu: list[str], nhan: list[str]) -> dict:
    hang = [dieu.index(n) + 1 for n in nhan if n in dieu[:50]]
    kq = {f"precision@{k}": sum(h <= k for h in hang) / k for k in (1, 3, 5)}
    kq |= {f"recall@{k}": sum(h <= k for h in hang) / len(nhan) for k in (3, 5, 10, 20, 50)}
    kq["mrr"] = 1 / min(hang) if hang else 0.0
    return kq


def tb(ds: list[dict]) -> dict:
    return {c: round(sum(x[c] for x in ds) / len(ds), 4) for c in COT_THEM}


def main(bo: str = "thuc_te") -> None:
    ts = TimKiem()
    cau = doc_cau_hoi(bo, set(ts.ten_dieu))
    dev, test = chia_dev_test(cau)
    print(f"{bo}: {len(cau)} câu (dev {len(dev)}, test {len(test)}); doc2query {len(ts.dq_text)} câu")

    # LLM: khái niệm (bước 1, dùng lại câu trả lời đã cất) và HyDE + bộ luật
    tl = llm.chay_nhieu("issues", step1_issues.viec(cau))
    kn = {q["id"]: step1_issues.lam_sach(tl.get(q["id"])) for q in cau}
    th = llm.chay_nhieu("hyde", {q["id"]: (hyde.HE_THONG, q["cau_hoi"]) for q in cau}, thu_muc=DATA)
    bo_luat, doan = {}, {}
    for q in cau:
        bo_luat[q["id"]], doan[q["id"]] = hyde.lam_sach(th.get(q["id"]))

    # vector (mã hóa cả lô, cất trong level4_embedding/data)
    m0 = EMB_CAU_HOI[0]
    vq = {q["id"]: {} for q in cau}
    for m in EMB_CAU_HOI:
        for q, v in zip(cau, ma_hoa(m, [q["cau_hoi"] for q in cau], bo)):
            vq[q["id"]][f"q:{m}"] = v
    co_kn = [q for q in cau if kn[q["id"]]]
    for q, v in zip(co_kn, ma_hoa(m0, [" ; ".join(kn[q["id"]]) for q in co_kn], f"{bo}_khai_niem_chuoi")):
        vq[q["id"]]["kn"] = v
    phang = [k for q in co_kn for k in kn[q["id"]]]
    vr, i = ma_hoa(m0, phang, f"{bo}_khai_niem_rieng"), 0
    for q in co_kn:
        vq[q["id"]]["kn_rieng"] = list(vr[i:i + len(kn[q["id"]])])
        i += len(kn[q["id"]])
    co_doan = [q for q in cau if doan[q["id"]]]
    for q, v in zip(co_doan, ma_hoa(m0, [doan[q["id"]] for q in co_doan], f"{bo}_hyde")):
        vq[q["id"]]["doan"] = v

    print("tính các tín hiệu...")
    xep = {q["id"]: ts.tin_hieu(q["cau_hoi"], kn[q["id"]], doan[q["id"]], vq[q["id"]]) for q in cau}
    nhan = {q["id"]: q["nhan"] for q in cau}

    def ds_dieu(qid, w, he_so_bo=1.0):
        return ts.gop_cuoi(xep[qid], w, bo_luat[qid], he_so_bo)

    def muc_tieu(w, he_so_bo=1.0):
        r = tb([cham(ds_dieu(q["id"], w, he_so_bo), nhan[q["id"]]) for q in dev])
        return (r["mrr"] + r["recall@20"]) / 2

    cau_hinh = {f"chi {t}": {t: 1.0} for t in TIN_HIEU}
    da = []
    for ten, them in R.items():
        da += them
        cau_hinh[ten] = dict.fromkeys(da, 1.0)

    # leo đồi trọng số trên dev
    w, tot = dict.fromkeys(TIN_HIEU, 1.0), muc_tieu(dict.fromkeys(TIN_HIEU, 1.0))
    for vong in range(4):
        doi = False
        for t in TIN_HIEU:
            for v in MUC_W:
                w2 = {**w, t: v}
                o = muc_tieu(w2)
                if o > tot + 1e-9:
                    w, tot, doi = w2, o, True
        print(f"  vòng {vong + 1}: mục tiêu dev {tot:.4f}  {w}")
        if not doi:
            break
    he_so = max(MUC_BO, key=lambda h: (round(muc_tieu(w, h), 6), h))
    print(f"hệ số bộ luật chọn trên dev: {he_so}")
    DATA.mkdir(exist_ok=True)
    (DATA / "weights.json").write_text(json.dumps({"w": w, "he_so_bo": he_so, "muc_tieu_dev": round(tot, 4)},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")

    ket = {t: {q["id"]: ds_dieu(q["id"], c) for q in cau} for t, c in cau_hinh.items()}
    ket["T"] = {q["id"]: ds_dieu(q["id"], w) for q in cau}
    ket["TB"] = {q["id"]: ds_dieu(q["id"], w, he_so) for q in cau}

    # LLM xếp lại K Điều đầu của TB trên test
    for k in (20, 50):
        de = {}
        for q in test:
            uv = ket["TB"][q["id"]][:k]
            truy = q["cau_hoi"] + " " + " ; ".join(kn[q["id"]])
            de[q["id"]] = (step3_rerank.HE_THONG,
                           step3_rerank.de_bai(q["cau_hoi"], uv, {m: ts.doan_dai_dien(m, truy) for m in uv}))
        tl3 = llm.chay_nhieu(f"rerank_k{k}", de, thu_muc=DATA)
        ket[f"TB+llm{k}"] = {q["id"]: step3_rerank.xep_lai(ket["TB"][q["id"]], k, tl3.get(q["id"])) for q in test}

    diem = {t: {i: cham(ds, nhan[i]) for i, ds in kq.items()} for t, kq in ket.items()}
    phan = {"dev": dev, "test": test}
    tong = {p: {t: tb([diem[t][q["id"]] for q in ds]) for t in ket if all(q["id"] in diem[t] for q in ds)}
            for p, ds in phan.items()}
    for p in ("dev", "test"):
        print(f"\n[{p}] {len(phan[p])} câu")
        print(f"{'cach':22}" + "".join(f"{c:>12}" for c in COT_THEM))
        for t, kq in tong[p].items():
            print(f"{t:22}" + "".join(f"{kq[c]:>12.4f}" for c in COT_THEM))

    (DATA / "summary.json").write_text(json.dumps({
        "so_cau": {p: len(ds) for p, ds in phan.items()}, "w": w, "he_so_bo": he_so, "llm": llm.MODEL,
        "ket_qua": tong}, ensure_ascii=False, indent=1), encoding="utf-8")
    dev_ids = {q["id"] for q in dev}
    with (DATA / "detail.csv").open("w", encoding="utf-8-sig", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=["cach", "phan", "id", "nhan"] + COT_THEM + ["top5"])
        wr.writeheader()
        for t in ket:
            for q in cau:
                if q["id"] in diem[t]:
                    wr.writerow({"cach": t, "phan": "dev" if q["id"] in dev_ids else "test", "id": q["id"],
                                 "nhan": "; ".join(q["nhan"])} | diem[t][q["id"]]
                                | {"top5": "; ".join(ket[t][q["id"]][:5])})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "thuc_te")
