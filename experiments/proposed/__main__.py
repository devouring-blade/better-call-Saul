"""Đánh giá tổng: cấp 3-5 và phương pháp đề xuất, trên cùng một cách chia dev/test.

Không xếp lại (chấm trên cả dev và test):
  A    comBM25                               (cấp 3)
  V    embedding                             (cấp 4; model có MRR dev tốt nhất ở cấp 5)
  H    comBM25 + embedding                   (cấp 5; α của cấp 5)
  B    A + bước 1 (khái niệm pháp lý)
  HB   H + bước 1, khái niệm vào cả hai nhánh: α·comBM25'(câu hỏi + W·khái niệm) + (1−α)·cos'(câu hỏi) + v·cos(khái niệm)
       (model embedding, α, v chọn trên dev)
  C    A + bước 2 (đồ thị)
  D    B + bước 2
Xếp lại K Điều đầu của một tầng nguồn (chỉ trên mẫu test, vì tốn tiền LLM / thời gian CPU):
  <nguồn>+llm  bước 3, LLM xếp lại
  <nguồn>+bge  cross-encoder BAAI/bge-reranker-v2-m3 (reranker thông thường)
  <nguồn>+vn   cross-encoder AITeamVN/Vietnamese_Reranker
LLM xếp lại từ H, B, HB, D. Cross-encoder chạy trên CPU (chậm) nên chỉ xếp lại từ H (đường ống thông thường: hybrid
rồi reranker) và từ tầng có khái niệm tốt hơn trên dev (B hoặc HB, theo recall@20).
Mọi cách xếp lại nhận cùng K ứng viên và cùng đoạn đại diện, nên chỉ khác nhau ở bộ xếp.

Chọn tham số không nhìn phần báo cáo: chia ngẫu nhiên (hạt giống 0) dev 30% / test 70% (evaluate.chia_dev_test).
W (bước 1), model / α / v của HB, β và số nguồn (bước 2) chọn trên dev theo (recall@20, mrr), rồi giữ nguyên cho test.
Tham số dòng lệnh: python -m experiments.proposed [bộ câu hỏi, mặc định thuc_te] [số câu test xếp lại, 0 = tất cả]
"""
from __future__ import annotations

import csv
import itertools
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from experiments.evaluate import BO_CAU_HOI, COT, GOC, cham, chia_dev_test, doc_cau_hoi, doc_chunks, ma_dieu
from experiments.BM25.combm25 import LAMBDA, ComBM25
from experiments.level4_embedding.embedding import MO_HINH, ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop
from experiments.proposed import cross_encoder, llm, step1_issues, step2_graph, step3_rerank

LUOI_W = [0, 0.25, 0.5, 1, 2, 4]
LUOI_ALPHA = [i / 10 for i in range(11)]
LUOI_V = [0, 0.5, 1]
LUOI_BETA = {"dan_chieu": [0, 0.1, 0.2, 0.3, 0.5], "ke_ben": [0, 0.1, 0.2, 0.3]}
LUOI_NGUON = [3, 5, 10]
K = 20       # số Điều đầu đưa cho bộ xếp lại
TOP = 50
NGUON_XEP = {"H": ("llm", "bge", "vn"), "B": ("llm", "bge", "vn"), "HB": ("llm", "bge", "vn"), "D": ("llm",)}
COT_THEM = COT + ["recall@20", "recall@50"]
THU_MUC = Path(__file__).resolve().parent
TEN = {"A": "A comBM25 (cap 3)", "V": "V embedding (cap 4)", "H": "H comBM25+embedding (cap 5)",
       "B": "B A +khai niem", "HB": "HB H +khai niem", "C": "C A +do thi", "D": "D B +do thi"}
TEN |= {f"{n}+{x}": f"{n} +xep lai {x}" for n, ds in NGUON_XEP.items() for x in ds}


def cham_them(dieu: list[str], nhan: list[str]) -> dict:
    kq = cham(dieu, nhan)
    for k in (20, 50):
        kq[f"recall@{k}"] = sum(n in dieu[:k] for n in nhan) / len(nhan)
    return kq


def trung_binh(ds: list[dict], cot=COT_THEM) -> dict:
    return {c: round(sum(x[c] for x in ds) / len(ds), 4) for c in cot}


def chon_embedding() -> tuple[str, float, list[str]]:
    """Model embedding và α có MRR dev tốt nhất ở cấp 5, cùng danh sách mọi model đã chạy ở cấp 5 (chỉ model còn trong
    MO_HINH: kết quả cũ của model đã bỏ, như embedding qua API, không tính)."""
    tong = json.loads((GOC / "experiments" / "level5_hybrid" / "data" / "summary.json").read_text(encoding="utf-8"))
    tong = {m: v for m, v in tong.items() if m in MO_HINH}
    ten = max(tong, key=lambda m: tong[m]["thuc_te_dev"]["mrr"])
    return ten, tong[ten]["alpha"], list(tong)


class HeThong:
    def __init__(self):
        self.chunks = doc_chunks()
        self.he = ComBM25([c["text_bm25"] for c in self.chunks])
        self.ten_dieu = sorted({ma_dieu(c) for c in self.chunks})
        vi_tri = {m: i for i, m in enumerate(self.ten_dieu)}
        self.cua_dieu = np.array([vi_tri[ma_dieu(c)] for c in self.chunks])
        self.chunk_cua = defaultdict(list)
        for i, c in enumerate(self.chunks):
            self.chunk_cua[ma_dieu(c)].append(i)
        ds = step2_graph.doc_dieu()
        self.g = step2_graph.dung_do_thi(ds)
        self.van_ban_dieu = {step2_graph.ma(d["bo_luat"], d["so_dieu"]): f"{d['tieu_de'] or ''}\n{d['noi_dung'] or ''}"
                             for d in ds}
        self.emb, self.alpha, self.cac_emb = chon_embedding()
        self.kho_vec = {m: ma_hoa(m, [c["text"] for c in self.chunks], "chunks") for m in self.cac_emb}

    def combm25(self, van_ban: str) -> np.ndarray:
        d1, d2 = self.he.hai_diem(van_ban)
        return LAMBDA * d1 + (1 - LAMBDA) * d2

    def diem_dieu(self, s: np.ndarray) -> dict[str, float]:
        d = np.full(len(self.ten_dieu), -np.inf)
        np.maximum.at(d, self.cua_dieu, s)
        return {self.ten_dieu[i]: float(d[i]) for i in np.flatnonzero(d > 0)}

    def doan_dai_dien(self, m: str, s: np.ndarray) -> str:
        i = max(self.chunk_cua[m], key=lambda j: s[j])
        return self.chunks[i]["text"] if s[i] > 0 else self.van_ban_dieu[m]


def xep(diem: dict[str, float]) -> list[str]:
    return sorted(diem, key=lambda m: -diem[m])[:TOP]


def main(bo: str, n: int) -> None:
    ht = HeThong()
    cau = doc_cau_hoi(bo, set(ht.ten_dieu))
    dev, test = chia_dev_test(cau)
    dev_ids = {q["id"] for q in dev}
    mau = random.Random(0).sample(test, min(n, len(test))) if n else test
    phan = {"mau_test": mau, "test": test, "dev": dev}
    print(f"{bo}: {len(cau)} câu (dev {len(dev)}, test {len(test)}, xếp lại trên {len(mau)} câu test); "
          f"embedding {ht.emb}, alpha {ht.alpha}")

    # Bước 1: LLM nhận diện khái niệm cho mọi câu
    tl = llm.chay_nhieu("issues", step1_issues.viec(cau))
    khai_niem = {k: step1_issues.lam_sach(v) for k, v in tl.items()}
    loi1 = [q["id"] for q in cau if q["id"] not in tl]
    # cosine với câu hỏi (cq) và với chuỗi khái niệm (cc), cho mọi model embedding; câu không có khái niệm dùng câu hỏi
    cq, cc = {}, {}
    for m in ht.cac_emb:
        a = ma_hoa(m, [q["cau_hoi"] for q in cau], bo) @ ht.kho_vec[m].T
        b = ma_hoa(m, [" ; ".join(khai_niem.get(q["id"], [])) or q["cau_hoi"] for q in cau], f"{bo}_khai_niem")             @ ht.kho_vec[m].T
        cq[m] = {q["id"]: x for q, x in zip(cau, a)}
        cc[m] = {q["id"]: x for q, x in zip(cau, b)}
    s_v = cq[ht.emb]
    s_q, s_c = {}, {}
    for q in cau:
        s_q[q["id"]] = ht.combm25(q["cau_hoi"])
        kn = khai_niem.get(q["id"], [])
        s_c[q["id"]] = ht.combm25(" ; ".join(kn)) if kn else np.zeros(len(ht.chunks))

    # Điểm từng chunk của mỗi tầng; Điều lấy điểm chunk tốt nhất. Min-max của ket_hop đưa về [0, 1], cộng 1e-9 để
    # chunk thấp nhất (điểm 0) không bị coi là không khớp.
    def s_b(qid, w):
        return s_q[qid] + w * s_c[qid]

    def s_h(qid, w, a):
        return ket_hop(s_b(qid, w), s_v[qid], a) + 1e-9

    def s_hb(qid, w, m, a, v):
        return ket_hop(s_b(qid, w), cq[m][qid] + v * cc[m][qid], a) + 1e-9

    # Chọn tham số trên dev
    dong_chinh = []

    def chon(luoi, ham, ghi):
        tot, gt = None, (-1.0, -1.0)
        for x in luoi:
            r = trung_binh([cham_them(xep(ham(q["id"], x)), q["nhan"]) for q in dev])
            dong_chinh.append(ghi(x) | r)
            if (r["recall@20"], r["mrr"]) > gt:
                tot, gt = x, (r["recall@20"], r["mrr"])
        return tot

    w = chon(LUOI_W, lambda i, x: ht.diem_dieu(s_b(i, x)), lambda x: {"buoc": "1", "W": x})
    hb = chon(list(itertools.product(ht.cac_emb, LUOI_ALPHA, LUOI_V)), lambda i, x: ht.diem_dieu(s_hb(i, w, *x)),
              lambda x: {"buoc": "HB", "W": w, "embedding": x[0], "alpha": x[1], "v": x[2]})
    r20 = {r["buoc"]: r["recall@20"] for r in dong_chinh
           if (r["buoc"] == "1" and r["W"] == w) or (r["buoc"] == "HB" and (r["embedding"], r["alpha"], r["v"]) == hb)}
    tot_kn = "HB" if r20["HB"] > r20["1"] else "B"
    nguon_xep = {n: (cac if n in ("H", tot_kn) else ("llm",)) for n, cac in NGUON_XEP.items()}
    b_dev = {q["id"]: ht.diem_dieu(s_b(q["id"], w)) for q in dev}
    beta, so_nguon = chon(
        [({"dan_chieu": a, "ke_ben": b}, c) for a, b, c in itertools.product(*LUOI_BETA.values(), LUOI_NGUON)],
        lambda i, x: step2_graph.lan_diem(b_dev[i], ht.g, *x),
        lambda x: {"buoc": "2", "W": w, "beta_dan_chieu": x[0]["dan_chieu"], "beta_ke_ben": x[0]["ke_ben"],
                   "so_nguon": x[1]})
    print(f"tham số chọn trên dev: W = {w}, HB (embedding, alpha, v) = {hb}, beta = {beta}, số nguồn = {so_nguon}; "
          f"cross-encoder xếp lại từ H và {tot_kn}")

    s_chunk = {"A": lambda i: s_q[i], "V": lambda i: s_v[i] + 1e-9, "H": lambda i: s_h(i, 0, ht.alpha),
               "B": lambda i: s_b(i, w), "HB": lambda i: s_hb(i, w, *hb), "C": lambda i: s_q[i],
               "D": lambda i: s_b(i, w)}
    xh = {t: {} for t in TEN}
    for q in cau:
        i = q["id"]
        for t in ("A", "V", "H", "B", "HB"):
            xh[t][i] = xep(ht.diem_dieu(s_chunk[t](i)))
        xh["C"][i] = xep(step2_graph.lan_diem(ht.diem_dieu(s_q[i]), ht.g, beta, so_nguon))
        xh["D"][i] = xep(step2_graph.lan_diem(ht.diem_dieu(s_b(i, w)), ht.g, beta, so_nguon))

    # Xếp lại K Điều đầu trên mẫu test: cùng ứng viên, cùng đoạn đại diện cho mọi bộ xếp
    loi3 = []
    for nguon, cac in nguon_xep.items():
        de = {}
        for q in mau:
            s = s_chunk[nguon](q["id"])
            uv = xh[nguon][q["id"]][:K]
            de[q["id"]] = (q["cau_hoi"], uv, {m: ht.doan_dai_dien(m, s) for m in uv})
        if "llm" in cac:
            tl3 = llm.chay_nhieu("rerank", {i: (step3_rerank.HE_THONG, step3_rerank.de_bai(c, uv, d))
                                            for i, (c, uv, d) in de.items()})
            loi3 += [f"{nguon}:{i}" for i in de if i not in tl3]
            for i in de:
                xh[f"{nguon}+llm"][i] = step3_rerank.xep_lai(xh[nguon][i], K, tl3.get(i))
        for x, ten_ce in (("bge", "bge_reranker"), ("vn", "vn_reranker")):
            if x in cac:
                xh[f"{nguon}+{x}"] |= cross_encoder.xep_lai_nhieu(ten_ce, de, K, xh[nguon])
    if loi1 or loi3:
        print(f"LLM lỗi: bước 1 {len(loi1)} câu, bước 3 {len(loi3)} lượt (giữ thứ tự của tầng trước)")

    # Chấm
    nhan = {q["id"]: q["nhan"] for q in cau}
    diem = {t: {i: cham_them(ds, nhan[i]) for i, ds in xh[t].items()} for t in xh}
    tong = {p: {t: trung_binh([diem[t][q["id"]] for q in ds]) for t in xh
                if all(q["id"] in diem[t] for q in ds)} for p, ds in phan.items()}
    for p in ("mau_test", "test", "dev"):
        print(f"\n[{p}] {len(phan[p])} câu")
        print(f"{'tang':30}" + "".join(f"{c:>12}" for c in COT_THEM))
        for t, kq in tong[p].items():
            print(f"{TEN[t]:30}" + "".join(f"{kq[c]:>12.4f}" for c in COT_THEM))

    out = THU_MUC / "data"
    out.mkdir(exist_ok=True)
    hau_to = f"{bo}_mau{len(mau)}"
    (out / f"summary_{hau_to}.json").write_text(json.dumps({
        "so_cau": {p: len(ds) for p, ds in phan.items()},
        "tham_so": {"lambda": LAMBDA, "embedding": ht.emb, "alpha_H": ht.alpha, "W": w, "HB": hb,
                    "beta": beta, "so_nguon": so_nguon, "K": K, "llm": llm.MODEL},
        "llm_loi": {"buoc1": loi1, "buoc3": loi3}, "ket_qua": tong}, ensure_ascii=False, indent=1), encoding="utf-8")
    with (out / f"tuning_{hau_to}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=["buoc", "W", "embedding", "alpha", "v", "beta_dan_chieu", "beta_ke_ben", "so_nguon"] + COT_THEM)
        wr.writeheader()
        wr.writerows(dong_chinh)
    with (out / f"detail_{hau_to}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=["tang", "phan", "id", "nhan", "khai_niem"] + COT_THEM + ["top5"])
        wr.writeheader()
        for t in xh:
            for q in cau:
                if q["id"] in diem[t]:
                    wr.writerow({"tang": t, "phan": "dev" if q["id"] in dev_ids else "test", "id": q["id"],
                                 "nhan": "; ".join(q["nhan"]), "khai_niem": "; ".join(khai_niem.get(q["id"], []))}
                                | diem[t][q["id"]] | {"top5": "; ".join(xh[t][q["id"]][:5])})


if __name__ == "__main__":
    bo = sys.argv[1] if len(sys.argv) > 1 else "thuc_te"
    assert bo in BO_CAU_HOI, f"bộ câu hỏi: {list(BO_CAU_HOI)}"
    main(bo, int(sys.argv[2]) if len(sys.argv) > 2 else 0)
