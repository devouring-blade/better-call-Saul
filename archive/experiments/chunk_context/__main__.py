"""Thí nghiệm: dòng ngữ cảnh "Bộ luật > Phần > Chương > Mục" ở đầu chunk có giúp truy xuất không.

Hai bản chunk, cùng ranh giới cắt (preprocessing/data/chunks.jsonl, nhỏ nhất là khoản), chỉ khác chữ:
  A  cắt cũ:        tên Điều + câu dẫn của Điều + nội dung các khoản
  B  thêm ngữ cảnh:  dòng "Bộ luật > Phần > Chương > Mục" + phần của A
Cả BM25 lẫn embedding cùng dùng A, rồi cùng dùng B. BM25 ở cả hai bản giữ tên bộ luật và vị trí ("điều 86 khoản 2")
như trước; B thay tên bộ luật bằng cả dòng ngữ cảnh.

Chấm trên cùng cách chia dev / test của bộ câu hỏi thật:
  comBM25    cấp 3, λ giữ như cấp 3
  emb        cấp 4, vn_law và dek21
  hybrid     cấp 5, α quét 0; 0,1; ...; 1 và chọn theo MRR trên dev, riêng cho từng bản và từng model
  +llm       20 Điều đầu của hybrid tốt nhất (theo MRR dev) do Claude Haiku 5.5 xếp lại; chỉ bộ thật.
             Mỗi Điều đưa cho LLM bằng chunk có điểm hybrid cao nhất của nó, viết theo đúng bản (A hoặc B).
Ghi data/summary.json (trung bình), data/alpha.csv (mọi α), data/thang_diem.json (thang điểm BM25 âm tiết / cặp âm
tiết) và data/rerank_A.json, rerank_B.json (câu trả lời LLM, chạy lại không gọi lần nữa).
"""
from __future__ import annotations

import csv
import json
import unicodedata
from pathlib import Path

import numpy as np

from experiments.BM25.combm25 import LAMBDA, ComBM25
from experiments.evaluate import BO_CAU_HOI, COT, cham, chia_dev_test, doc_cau_hoi, doc_chunks, gop_ve_dieu, in_bang, ma_dieu
from experiments.level4_embedding.embedding import co_san, ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop
from experiments.preprocessing.step2_chunk import TEN_BO
from experiments.proposed import llm, step3_rerank

DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)
MO_HINH = ["vn_law", "dek21"]
K = 20
CAC_ALPHA = [i / 10 for i in range(11)]

chunks = doc_chunks()
co_trong_kho = {ma_dieu(c) for c in chunks}
cau = {bo: doc_cau_hoi(bo, co_trong_kho) for bo in BO_CAU_HOI}
dev, test = chia_dev_test(cau["thuc_te"])
PHAN = {"dev": dev, "test": test, "thuc_te": cau["thuc_te"]}


def van_ban(c: dict) -> str:
    return "\n".join(x for x in (c["ten_dieu"], c["cau_dan"], c["noi_dung"]) if x)


def chu(c: dict, ban: str) -> tuple[str, str]:
    """(chữ cho embedding, chữ cho BM25) của chunk theo bản A / B."""
    vb = van_ban(c)
    emb = vb if ban == "A" else f"{c['ngu_canh']}\n{vb}"
    ten_bo = TEN_BO.get(c["bo_luat"], c["bo_luat"]).lower()
    bm = c["text_bm25"]
    assert bm.startswith(ten_bo)
    if ban == "B":
        bm = unicodedata.normalize("NFC", c["ngu_canh"]).lower().replace("\n", " ") + bm[len(ten_bo):]
    return emb, bm


def danh_gia(bo: str, diem: np.ndarray) -> dict[str, dict]:
    """{id: {chỉ số..., "dieu": 50 Điều đầu}}."""
    thu_tu = np.argsort(-diem, axis=1)[:, :300]
    kq = {}
    for q, tt in zip(cau[bo], thu_tu):
        dieu = gop_ve_dieu(tt.tolist(), chunks)
        kq[q["id"]] = cham(dieu, q["nhan"]) | {"dieu": dieu}
    return kq


def tb(kq: dict, ds: list[dict]) -> dict:
    return {"so_cau": len(ds)} | {c: round(sum(kq[q["id"]][c] for q in ds) / len(ds), 4) for c in COT}


def bao_cao(kq_thuc_te: dict, kq_ai: dict | None) -> dict:
    r = {p: tb(kq_thuc_te, ds) for p, ds in PHAN.items()}
    if kq_ai is not None:
        r["ai"] = tb(kq_ai, cau["ai"])
    return r


def de_bai(cau_hoi: str, ung_vien: list[str], doan: dict[str, str]) -> str:
    """Như step3_rerank.de_bai, nhưng đoạn của mỗi Điều đã viết sẵn theo bản (ngữ cảnh không bị tính vào SO_TU)."""
    dong = [f"[{i}] {doan[m]}" for i, m in enumerate(ung_vien, 1)]
    return f"Câu hỏi: {cau_hoi}\n\nCác Điều luật:\n" + "\n".join(dong)


def doan_dai_dien(c: dict, ban: str) -> str:
    noi = " ".join(van_ban(c).split()[:step3_rerank.SO_TU])
    dau = TEN_BO.get(c["bo_luat"], c["bo_luat"]) if ban == "A" else c["ngu_canh"]
    return f"{dau} - {noi}"


tong, dong_alpha, thang = {}, [], {}
for ban in ("A", "B"):
    print(f"\n===== bản {ban} =====")
    cac_chu = [chu(c, ban) for c in chunks]
    he = ComBM25([b for _, b in cac_chu])
    hai = {bo: [he.hai_diem(q["cau_hoi"]) for q in ds] for bo, ds in cau.items()}
    bm = {bo: np.array([LAMBDA * a + (1 - LAMBDA) * b for a, b in h]) for bo, h in hai.items()}
    # thang điểm: điểm cao nhất mỗi câu (bộ thật) của BM25 âm tiết và cặp âm tiết
    m1 = np.array([a.max() for a, _ in hai["thuc_te"]])
    m2 = np.array([b.max() for _, b in hai["thuc_te"]])
    thang[ban] = {"trung_vi_max_am_tiet": round(float(np.median(m1)), 2),
                  "trung_vi_max_cap_am_tiet": round(float(np.median(m2)), 2),
                  "trung_vi_ti_le_cap_tren_don": round(float(np.median(m2 / np.where(m1 > 0, m1, 1))), 3)}
    del hai

    kq = {bo: danh_gia(bo, bm[bo]) for bo in cau}
    tong[f"{ban} comBM25"] = bao_cao(kq["thuc_te"], kq["ai"])
    in_bang(f"{ban} comBM25 (lambda {LAMBDA})", tong[f"{ban} comBM25"])

    tot = None  # (mrr dev, model, α, điểm hybrid bộ thật)
    for ten in MO_HINH:
        if not co_san(ten):
            print(f"  bỏ {ten}: chưa có model")
            continue
        kho = ma_hoa(ten, [e for e, _ in cac_chu], "chunks")
        cos = {bo: ma_hoa(ten, [q["cau_hoi"] for q in ds], bo) @ kho.T for bo, ds in cau.items()}
        kq = {bo: danh_gia(bo, cos[bo]) for bo in cau}
        tong[f"{ban} {ten}"] = bao_cao(kq["thuc_te"], kq["ai"])
        in_bang(f"{ban} {ten}", tong[f"{ban} {ten}"])

        theo_a = {}
        for a in CAC_ALPHA:
            theo_a[a] = danh_gia("thuc_te", ket_hop(bm["thuc_te"], cos["thuc_te"], a))
            dong_alpha.append({"ban": ban, "model": ten, "alpha": a} | {f"dev_{c}": v for c, v in tb(theo_a[a], dev).items()})
        a_tot = max(CAC_ALPHA, key=lambda a: (tb(theo_a[a], dev)["mrr"], -abs(a - 0.5)))
        kq_ai = danh_gia("ai", ket_hop(bm["ai"], cos["ai"], a_tot))
        tong[f"{ban} hybrid {ten}"] = {"alpha": a_tot} | bao_cao(theo_a[a_tot], kq_ai)
        in_bang(f"{ban} hybrid {ten}, alpha {a_tot}", {p: v for p, v in tong[f"{ban} hybrid {ten}"].items() if p != "alpha"})
        mrr_dev = tb(theo_a[a_tot], dev)["mrr"]
        if tot is None or mrr_dev > tot[0]:
            tot = (mrr_dev, ten, a_tot, ket_hop(bm["thuc_te"], cos["thuc_te"], a_tot), theo_a[a_tot])
        del cos, kq, kq_ai, theo_a

    # xếp lại bằng LLM: 20 Điều đầu của hybrid tốt nhất
    _, ten, a_tot, diem, kq_h = tot
    viec = {}
    for q, s in zip(cau["thuc_te"], diem):
        ung_vien = kq_h[q["id"]]["dieu"][:K]
        doan = {}
        for i in np.argsort(-s):
            m = ma_dieu(chunks[i])
            if m in ung_vien and m not in doan:
                doan[m] = doan_dai_dien(chunks[i], ban)
                if len(doan) == len(ung_vien):
                    break
        viec[q["id"]] = (step3_rerank.HE_THONG, de_bai(q["cau_hoi"], ung_vien, doan))
    tl = llm.chay_nhieu(f"rerank_{ban}", viec, thu_muc=DATA)
    loi = [q["id"] for q in cau["thuc_te"] if q["id"] not in tl]
    kq_r = {q["id"]: cham(step3_rerank.xep_lai(kq_h[q["id"]]["dieu"], K, tl.get(q["id"])), q["nhan"])
            for q in cau["thuc_te"]}
    tong[f"{ban} hybrid {ten} +llm"] = {"alpha": a_tot, "llm": llm.MODEL, "K": K, "llm_loi": loi} | bao_cao(kq_r, None)
    in_bang(f"{ban} hybrid {ten} + {llm.MODEL} (K {K})",
            {p: v for p, v in tong[f"{ban} hybrid {ten} +llm"].items() if p in PHAN})

with (DATA / "alpha.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dong_alpha[0]))
    w.writeheader()
    w.writerows(dong_alpha)
(DATA / "summary.json").write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
(DATA / "thang_diem.json").write_text(json.dumps(thang, ensure_ascii=False, indent=1), encoding="utf-8")
print("\nthang điểm BM25:", thang)
