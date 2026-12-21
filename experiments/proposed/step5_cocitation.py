"""Bước 5 (thử nghiệm): đồ thị đồng viện dẫn, học từ nhãn của tập dev và từ các Nghị quyết hướng dẫn của HĐTP.

Phân tích lỗi cho thấy loại lỗi thật lớn nhất là thiếu "Điều nền": câu trả lời của luật sư viện dẫn Điều chính (tội
danh, hợp đồng) kèm các Điều định nghĩa / nguyên tắc chung hay đi cùng nó (Điều 51 tình tiết giảm nhẹ đi với Điều 52,
54; Điều 463 hợp đồng vay đi với Điều 466, 468). Đồ thị bước 2 dựng từ chữ của luật (dẫn chiếu, kề bên) không thấy
được quan hệ này. Ở đây đồ thị dựng từ cách người ta thật sự trích luật: hai Điều cùng là nhãn của một câu dev thì nối,
    P(v | u) = số câu dev có cả u và v / số câu dev có u.
Lan điểm từ N Điều đầu của tầng B (điểm chia cho điểm cao nhất để γ không phụ thuộc thang điểm):
    điểm'(v) = điểm(v) + γ · Σ_u điểm(u) · P(v | u)
Khác bước 2, láng giềng được cộng điểm chứ không chỉ "ít nhất bằng", nên Điều nền đã có trong danh sách nhưng ở thấp
cũng được kéo lên. Biến thể "trần": điểm mới của v không vượt điểm của Điều nguồn u, để Điều nền chỉ chen vào sau Điều
chính chứ không đẩy Điều chính khỏi hạng đầu.

Hai nguồn, mỗi nguồn một đồ thị và một hệ số riêng, điểm cộng của hai nguồn cộng lại:
  dev  nhãn của các câu dev có ngày trả lời (câu không ngày hay viện dẫn số Điều luật cũ). Không rò nhãn: đồ thị chỉ
       dựng từ dev; khi chọn tham số trên dev, câu đang chấm bị trừ khỏi đồ thị (leave-one-out).
  nq   26 Nghị quyết HĐTP trong data_processing/data/b3_huong_dan: các Điều của bốn bộ luật được nhắc trong cùng một
       Điều của Nghị quyết thì nối. "Điều N của Bộ luật X" đọc bằng lien_ket của tầng 1. Nguồn này không dính nhãn
       benchmark và phủ thêm những Điều mà 200 câu dev không có.
  ai   5421 câu hỏi do AI sinh (AI_benchmark), mỗi câu một nhóm: chỉ nhãn chính ("ai"), hoặc nhãn chính cùng nhãn phụ
       ("ai_phu", nhãn phụ gồm Điều liên quan và Điều dễ nhầm). Câu AI khác câu thật nên không rò nhãn test.
Mỗi cấu hình nguồn (một nguồn, hoặc dev cộng một nguồn khác) chọn γ của từng nguồn, N và tầng gốc riêng trên dev.
Khái niệm của bước 1 đọc từ data/issues.json đã có. Chỉ khi chạy với tham số "xep_lai" mới gọi LLM: bước 3 xếp lại
K Điều đầu trên test cho tầng D và cho dev+ai_phu (cấu hình tốt nhất), cùng cách trình bày như __main__, câu trả lời cất
chung data/rerank.json. Ước tính chi phí trước; quá TRAN_USD thì dừng, không gọi.
"""
from __future__ import annotations

import csv
import hashlib
import itertools
import json
import sys
from collections import Counter, defaultdict

import numpy as np

from experiments.data_processing import kho
from experiments.data_processing.b3_huong_dan.lien_ket import lien_ket
from experiments.BM25.combm25 import LAMBDA, ComBM25
from experiments.evaluate import BO_CAU_HOI, GOC, chia_dev_test, doc_cau_hoi, doc_chunks, ma_dieu
from experiments.proposed import llm, step1_issues, step2_graph, step3_rerank
from experiments.proposed.__main__ import K, LUOI_BETA, LUOI_NGUON, LUOI_W, cham_them, trung_binh, xep

LUOI_GAMMA = [0, 0.1, 0.2, 0.3, 0.5, 1, 2, 4, 8]
LUOI_N = [1, 3, 5, 10]
TRAN_USD = 1.5
USD_MOT_LAN = 0.00073  # chi phí trung bình một lần xếp lại, từ data/usage.json
COT = ["precision@1", "recall@5", "recall@10", "recall@20", "recall@50", "mrr"]


def khai_niem_da_co(cau: list[dict]) -> dict[str, list[str]]:
    """Đọc câu trả lời bước 1 đã cất (cùng khóa như llm.chay_nhieu), không gọi LLM."""
    da = json.loads((llm.DATA / "issues.json").read_text(encoding="utf-8"))
    kq = {}
    for i, (ht, nd) in step1_issues.viec(cau).items():
        k = f"{i}|{hashlib.sha1((ht + nd).encode()).hexdigest()[:12]}"
        if k in da:
            kq[i] = step1_issues.lam_sach(da[k])
    return kq


def nhom_nghi_quyet(co_trong_kho: set[str]) -> list[set[str]]:
    """Mỗi Điều của mỗi Nghị quyết HĐTP -> tập Điều của bốn bộ luật hiện hành được nhắc trong đó (từ 2 Điều trở lên)."""
    bo_luat = list(kho.tat_ca("b1_goc"))
    ten = {"100/2015/QH13": "BLHS", "101/2015/QH13": "BLTTHS", "91/2015/QH13": "BLDS", "92/2015/QH13": "BLTTDS"}
    ds = []
    for vb in kho.tat_ca("b3_huong_dan"):
        for d in vb["dieu"]:
            lk = lien_ket({"ten": "", "dieu": [d], "ngay_ban_hanh": vb.get("ngay_ban_hanh")}, bo_luat)
            s = {f"{ten[k]} - {so}" for k, v in lk.items() if k in ten for so in v} & co_trong_kho
            if len(s) >= 2:
                ds.append(s)
    return ds


def nhom_ai(co_trong_kho: set[str], phu: bool) -> list[set[str]]:
    """Mỗi câu AI -> tập nhãn chính (cùng nhãn phụ nếu phu), chỉ giữ Điều có trong kho, từ 2 Điều trở lên."""
    ds = []
    for f in BO_CAU_HOI["ai"]:
        for r in csv.DictReader(f.open(encoding="utf-8-sig")):
            s = {x.strip() for x in (r["nhan"] + (";" + r["nhan_phu"] if phu else "")).split(";")} & co_trong_kho
            if len(s) >= 2:
                ds.append(s)
    return ds


class DongVienDan:
    def __init__(self, nhom: list[set[str]]):
        """nhom: mỗi phần tử là một tập Điều được trích cùng nhau (nhãn một câu, hoặc một Điều của Nghị quyết)."""
        self.c = defaultdict(Counter)  # c[u][v] = số nhóm có cả u, v; c[u][u] = số nhóm có u
        for s in nhom:
            for u, v in itertools.product(s, repeat=2):
                self.c[u][v] += 1

    def p(self, u: str, bo: set[str]) -> dict[str, float]:
        """P(v | u); bo: nhãn của câu đang chấm nếu câu đó là một nhóm của đồ thị (leave-one-out)."""
        hang = self.c.get(u)  # .get: không thêm đỉnh rỗng vào defaultdict
        cu = hang[u] - (u in bo) if hang else 0
        if cu <= 0:
            return {}
        kq = {}
        for v, cuv in hang.items():
            cuv -= (u in bo and v in bo)
            if v != u and cuv > 0:
                kq[v] = cuv / cu
        return kq


def lan(diem: dict[str, float], do_thi: list[tuple[DongVienDan, float, set[str]]], n: int,
        tran: bool = True) -> dict[str, float]:
    """do_thi: các (đồ thị, γ, nhãn bỏ ra). Điểm cộng của mọi đồ thị cộng lại.
    tran: điểm cộng thêm không đưa v vượt quá điểm của Điều nguồn u (giữ nguyên thứ tự đầu danh sách)."""
    do_thi = [x for x in do_thi if x[1]]
    if not diem or not do_thi:
        return diem
    top = max(diem.values())
    moi = {k: v / top for k, v in diem.items()}
    for u in sorted(diem, key=lambda k: -diem[k])[:n]:
        cong = Counter()
        for dt, gamma, bo in do_thi:
            for v, p in dt.p(u, bo).items():
                cong[v] += gamma * (diem[u] / top) * p
        for v, x in cong.items():
            x += moi.get(v, 0.0)
            moi[v] = max(moi.get(v, 0.0), min(x, 0.999 * diem[u] / top)) if tran else x
    return moi


def main() -> None:
    chunks = doc_chunks()
    ten_dieu = sorted({ma_dieu(c) for c in chunks})
    vi_tri = {m: i for i, m in enumerate(ten_dieu)}
    cua_dieu = np.array([vi_tri[ma_dieu(c)] for c in chunks])
    he = ComBM25([c["text_bm25"] for c in chunks])
    g = step2_graph.dung_do_thi(step2_graph.doc_dieu())
    ngay = {r["id"]: r["ngay"] for r in csv.DictReader((GOC / "benchmark" / "benchmark.csv").open(encoding="utf-8-sig"))}

    cau = doc_cau_hoi("thuc_te", set(ten_dieu))
    dev, test = chia_dev_test(cau)
    kn = khai_niem_da_co(cau)
    print(f"{len(cau)} câu (dev {len(dev)}, test {len(test)}); khái niệm đã cất cho {len(kn)} câu")

    def combm25(t: str) -> np.ndarray:
        d1, d2 = he.hai_diem(t)
        return LAMBDA * d1 + (1 - LAMBDA) * d2

    def len_dieu(s: np.ndarray) -> dict[str, float]:
        d = np.full(len(ten_dieu), -np.inf)
        np.maximum.at(d, cua_dieu, s)
        return {ten_dieu[i]: float(d[i]) for i in np.flatnonzero(d > 0)}

    s_q = {q["id"]: combm25(q["cau_hoi"]) for q in cau}
    s_c = {q["id"]: combm25(" ; ".join(kn[q["id"]])) if kn.get(q["id"]) else 0 for q in cau}

    def cham(ds: list[dict], ham) -> dict:
        return trung_binh([cham_them(xep(ham(q)), q["nhan"]) for q in ds])

    # W của bước 1, beta / số nguồn của bước 2: chọn trên dev như __main__
    w = max(LUOI_W, key=lambda x: tuple(cham(dev, lambda q: len_dieu(s_q[q["id"]] + x * s_c[q["id"]]))[k]
                                       for k in ("recall@20", "mrr")))
    B = {q["id"]: len_dieu(s_q[q["id"]] + w * s_c[q["id"]]) for q in cau}
    luoi2 = [({"dan_chieu": a, "ke_ben": b}, c) for a, b, c in itertools.product(*LUOI_BETA.values(), LUOI_NGUON)]
    b2 = max(luoi2, key=lambda x: tuple(cham(dev, lambda q: step2_graph.lan_diem(B[q["id"]], g, *x))[k]
                                        for k in ("recall@20", "mrr")))
    D = {i: step2_graph.lan_diem(d, g, *b2) for i, d in B.items()}

    # Đồng viện dẫn: mỗi cấu hình nguồn chọn γ từng nguồn, N, tầng gốc trên dev (leave-one-out cho nguồn dev)
    dev_ngay = [q for q in dev if ngay[q["id"]]]
    trong = {q["id"] for q in dev_ngay}
    kho_dieu = set(ten_dieu)
    do_thi = {"dev": DongVienDan([set(q["nhan"]) for q in dev_ngay]),
              "nq": DongVienDan(nhom_nghi_quyet(kho_dieu)),
              "ai": DongVienDan(nhom_ai(kho_dieu, False)),
              "ai_phu": DongVienDan(nhom_ai(kho_dieu, True))}
    cau_hinh = [["dev"], ["nq"], ["ai"], ["ai_phu"], ["dev", "ai"], ["dev", "ai_phu"]]

    def dt(q, gam: dict, loo=True):
        return [(do_thi[k], g_, set(q["nhan"]) if loo and k == "dev" and q["id"] in trong else set())
                for k, g_ in gam.items()]

    dong, tot = [], {}
    for ch in cau_hinh:
        ten_n = "+".join(ch)
        for tang, goc in (("B", B), ("D", D)):
            for *gs, n in itertools.product(*[LUOI_GAMMA[1:]] * len(ch), LUOI_N):
                gam = dict(zip(ch, gs))
                r = cham(dev, lambda q: lan(goc[q["id"]], dt(q, gam), n))
                dong.append({"nguon": ten_n, "tang": tang, "gamma": json.dumps(gam), "N": n} | r)
                k = (r["recall@20"], r["mrr"])
                if k > tot.get(ten_n, ((-1, -1),))[0]:
                    tot[ten_n] = (k, tang, gam, n)
    print(f"chọn trên dev: W = {w}; bước 2 beta = {b2[0]}, số nguồn = {b2[1]}")
    for ten_n, (_, tang, gam, n) in tot.items():
        print(f"  đồng viện dẫn {ten_n}: từ tầng {tang}, gamma = {gam}, N = {n}")
    nhan_test = [m for q in test for m in q["nhan"]]
    for ten_n, g_ in do_thi.items():
        print(f"đồ thị {ten_n}: {len(g_.c)} Điều, {sum(len(v) - 1 for v in g_.c.values()) // 2} cạnh, "
              f"nhãn test có trong đồ thị {sum(m in g_.c for m in nhan_test)}/{len(nhan_test)}")

    def ham(ten_n):
        _, tang, gam, n = tot[ten_n]
        goc = B if tang == "B" else D
        return lambda q: lan(goc[q["id"]], dt(q, gam, loo=False), n)

    tang_ra = {"B": lambda q: B[q["id"]], "D (do thi cau truc)": lambda q: D[q["id"]]}
    tang_ra |= {f"+ dvd {t}": ham(t) for t in tot}
    phan = {"test": test, "test co ngay": [q for q in test if ngay[q["id"]]],
            "test khong ngay": [q for q in test if not ngay[q["id"]]]}
    ket = {}
    for p, ds in phan.items():
        print(f"\n[{p}] {len(ds)} câu")
        print(f"{'tang':28}" + "".join(f"{c:>12}" for c in COT))
        for t, h in tang_ra.items():
            r = cham(ds, h)
            ket[f"{p} | {t}"] = r
            print(f"{t:28}" + "".join(f"{r[c]:>12.4f}" for c in COT))

    # Số câu test mà từng cấu hình kéo thêm / làm mất nhãn ở top 20, so với tầng gốc của nó
    print()
    for ten_n, (_, tang, _, _) in tot.items():
        goc, h = (B if tang == "B" else D), ham(ten_n)
        hon = kem = 0
        for q in test:
            a = cham_them(xep(goc[q["id"]]), q["nhan"])["recall@20"]
            b = cham_them(xep(h(q)), q["nhan"])["recall@20"]
            hon, kem = hon + (b > a), kem + (b < a)
        print(f"recall@20 trên test, {ten_n} so với tầng {tang}: tốt hơn ở {hon} câu, kém hơn ở {kem} câu")

    if "xep_lai" in sys.argv:
        chunk_cua = defaultdict(list)
        for i, c in enumerate(chunks):
            chunk_cua[ma_dieu(c)].append(i)
        toan_van = {step2_graph.ma(d["bo_luat"], d["so_dieu"]): f"{d['tieu_de'] or ''}\n{d['noi_dung'] or ''}"
                    for d in step2_graph.doc_dieu()}

        def de(q, ds_dieu):
            """Đề bài bước 3: đoạn đại diện là chunk có điểm tầng B cao nhất, không khớp chunk nào thì toàn văn Điều."""
            s = s_q[q["id"]] + w * s_c[q["id"]]
            doan = {}
            for m in ds_dieu[:K]:
                j = max(chunk_cua[m], key=lambda x: s[x])
                doan[m] = chunks[j]["text"] if s[j] > 0 else toan_van[m]
            return step3_rerank.HE_THONG, step3_rerank.de_bai(q["cau_hoi"], ds_dieu[:K], doan)

        xh = {"D": {q["id"]: xep(D[q["id"]]) for q in test},
              "dev+ai_phu": {q["id"]: xep(ham("dev+ai_phu")(q)) for q in test}}
        viec = {t: {q["id"]: de(q, xh[t][q["id"]]) for q in test} for t in xh}
        da = json.loads((llm.DATA / "rerank.json").read_text(encoding="utf-8"))
        moi = {hashlib.sha1("".join(v).encode()).hexdigest()[:12] + i for t in viec for i, v in viec[t].items()
               if f"{i}|{hashlib.sha1(''.join(v).encode()).hexdigest()[:12]}" not in da}
        print(f"\nxếp lại: {len(moi)} đề bài chưa có trong data/rerank.json, ước tính ~{len(moi) * USD_MOT_LAN:.2f} USD")
        if len(moi) * USD_MOT_LAN > TRAN_USD:
            print(f"quá {TRAN_USD} USD, dừng")
            return
        # data/rerank.json cất theo id câu hỏi: hai tầng có đề bài khác nhau cho cùng câu thì vẫn cất được cả hai,
        # vì khóa gồm cả mã băm của đề bài
        tl = {t: llm.chay_nhieu("rerank", viec[t]) for t in viec}
        print(f"\n[test, sau LLM xếp lại] {len(test)} câu")
        print(f"{'tang':28}" + "".join(f"{c:>12}" for c in COT))
        for p, ds in phan.items():
            for t in xh:
                r = trung_binh([cham_them(step3_rerank.xep_lai(xh[t][q["id"]], K, tl[t].get(q["id"])), q["nhan"])
                                for q in ds])
                ket[f"{p} | {t} +xep lai llm"] = r
                print(f"{(p + ' | ' + t)[:28]:28}" + "".join(f"{r[c]:>12.4f}" for c in COT))
        loi = {t: sum(q["id"] not in tl[t] for q in test) for t in tl}
        print(f"LLM lỗi (giữ thứ tự cũ): {loi}")

    with (llm.DATA / "cocitation_dev.csv").open("w", encoding="utf-8-sig", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(dong[0]))
        wr.writeheader()
        wr.writerows(dong)
    (llm.DATA / "cocitation_summary.json").write_text(json.dumps(
        {"tham_so": {"W": w, "beta": b2[0], "so_nguon": b2[1],
                     "dong_vien_dan": {t: dict(zip(("tang", "gamma", "N"), v[1:])) for t, v in tot.items()}},
         "ket_qua": ket}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
