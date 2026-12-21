"""Viết lại câu hỏi bằng LLM (khái niệm pháp lý và HyDE), rồi Haiku xếp lại 20 Điều đầu.

Nền: hybrid cấp 5 (comBM25 cộng thẳng điểm gốc, λ = 0,3; vn_law; α = 0,2); điểm Điều = điểm chunk tốt nhất.

Bước 1: một lần gọi Haiku cho mỗi câu hỏi, viết ra hai thứ:
  kn    3-8 khái niệm pháp lý gọi đúng tên như bốn bộ luật (như experiments/proposed/step1_issues.py)
  hyde  đoạn 50-80 từ giả làm Điều luật trả lời câu hỏi (như experiments/level6_fusion/hyde.py)
Mọi "Điều N" lọt vào đều bị xóa. Với mỗi văn bản t (kn, hyde) có ba tín hiệu trên chunk, đều đưa về [0, 1] theo câu:
  bm = comBM25(t), cos = cosine vn_law(t), hyb = hybrid(t) cùng α như nền. Các cách gộp với nền:
  noi    hybrid trên (câu hỏi + t) nối lại
  cong   nền + γ · tín hiệu (bm / cos / hyb), γ = 0,1 ... 2
  rrf    RRF có trọng số của xếp hạng Điều: nền (trọng số 1) + w · hyb(t), w = 0,1 ... 2
  ca_hai nền + γ1 · tín hiệu tốt nhất của kn + γ2 · tín hiệu tốt nhất của hyde, γ1, γ2 = 0 ... 2
Bước 2: Haiku xếp lại 20 Điều đầu của cấu hình tốt nhất (mỗi Điều: tên bộ luật, tên Điều, nội dung cắt còn SO_TU
âm tiết, không hiện số Điều); danh sách cuối = các Điều LLM chọn, rồi phần còn lại của top 20, rồi phần sau.

Chỉ chạy trên bộ câu hỏi thật, không chia dev/test; tham số chọn theo MRR trên cả bộ (hòa thì chọn gần nền hơn).
Mỗi bước LLM chạy thử 20 câu trước, ước tính tiền cho cả bộ; vượt trần thì dừng.
Ghi data/sweep.csv, data/summary.json.
"""
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

import numpy as np

from experiments.BM25.combm25 import ComBM25
from experiments.evaluate import COT, TOP, cham, doc_cau_hoi, doc_chunks, gop_ve_dieu, ma_dieu
from experiments.level4_embedding.embedding import ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop, ve_0_1
from experiments.proposed import step1_issues, step3_rerank
from experiments.query_rewrite import llm_call

DATA = llm_call.DATA
DATA.mkdir(exist_ok=True)
LAM, MODEL, ALPHA = 0.3, "vn_law", 0.2
CAC_G = [round(i * 0.1, 1) for i in range(1, 21)]
K_RRF, K_RERANK, SO_THU = 60, 20, 20
TRAN = {"viet_lai": 0.40, "rerank": 1.30, "tong": 1.70}  # USD

HE_THONG_1 = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật viết bằng lời đời thường; câu hỏi thuộc phạm vi
Bộ luật Hình sự 2015, Bộ luật Tố tụng hình sự 2015, Bộ luật Dân sự 2015 hoặc Bộ luật Tố tụng dân sự 2015.
Làm hai việc:
1. "khai_niem": 3 đến 8 khái niệm pháp lý ngắn mà câu trả lời cần tới, gọi đúng tên như bốn bộ luật trên dùng (tên tội
   danh, giai đoạn thực hiện tội phạm, tình tiết, hình phạt, chế định dân sự, thủ tục tố tụng...), quan trọng nhất trước.
2. "doan": một đoạn 50-80 từ viết theo đúng văn phong điều luật, như thể trích nguyên văn từ Điều luật quy định đúng
   vấn đề của câu hỏi (câu kiểu "Người nào ... thì bị ...", "Đương sự có quyền ...").
KHÔNG ghi số Điều, số khoản, tên văn bản.
Chỉ trả về đúng một đối tượng JSON {"khai_niem": ["...", "..."], "doan": "..."}. Không giải thích, không viết gì
trước hay sau JSON, không dùng ```."""

HE_THONG_2 = step3_rerank.HE_THONG.replace(
    'Trả về đúng một JSON: {"lien_quan": [số, số, ...]}',
    'Chỉ trả về đúng một đối tượng JSON {"lien_quan": [số, số, ...]}. Không giải thích, không viết gì trước hay sau '
    'JSON, không dùng ```.')
assert HE_THONG_2 != step3_rerank.HE_THONG

chunks = doc_chunks()
co_trong_kho = {ma_dieu(c) for c in chunks}
cau = doc_cau_hoi("thuc_te", co_trong_kho)
he = ComBM25([c["text_bm25"] for c in chunks])
kho = ma_hoa(MODEL, [c["text"] for c in chunks], "chunks")

van_ban_dieu = {}
for c in chunks:
    m = ma_dieu(c)
    if m not in van_ban_dieu:
        van_ban_dieu[m] = [c["ten_dieu"]] + ([c["cau_dan"]] if c["cau_dan"] else [])
    van_ban_dieu[m].append(c["noi_dung"])
van_ban_dieu = {m: " ".join(v) for m, v in van_ban_dieu.items()}
chi_phi = {}


def goi_co_tran(ten: str, viec: dict, toi_da: int, tran: float) -> dict:
    """Chạy thử SO_THU câu, ước tính cho cả bộ; quá trần (của bước hoặc của tổng) thì dừng."""
    llm_call.chay_nhieu(ten, dict(list(viec.items())[:SO_THU]), toi_da)
    uoc = llm_call.du_kien(ten, len(viec))
    da_tieu = sum(chi_phi.values())
    print(f"  [{ten}] ước tính cho {len(viec)} câu: {uoc:.4f} USD (trần {tran}, đã tiêu {da_tieu:.4f})")
    if uoc > tran or da_tieu + uoc > TRAN["tong"]:
        raise SystemExit(f"[{ten}] vượt trần, dừng")
    kq = llm_call.chay_nhieu(ten, viec, toi_da)
    chi_phi[ten] = json.loads((DATA / "usage.json").read_text(encoding="utf-8"))[ten]["usd"]
    return kq


def bm25(van_ban: list[str]) -> np.ndarray:
    d1, d2 = zip(*(he.hai_diem(v) for v in van_ban))
    return LAM * np.array(d1) + (1 - LAM) * np.array(d2)


def danh_sach(diem: np.ndarray) -> list[list[str]]:
    return [gop_ve_dieu(np.argsort(-h, kind="stable"), chunks) for h in diem]


def danh_gia(ds: list[list[str]]) -> dict:
    tong = dict.fromkeys(COT, 0.0)
    for q, d in zip(cau, ds):
        kq = cham(d, q["nhan"])
        for c in COT:
            tong[c] += kq[c]
    return {c: round(tong[c] / len(cau), 4) for c in COT}


# ---------- nền ----------
bm_q = bm25([q["cau_hoi"] for q in cau])
cos_q = ma_hoa(MODEL, [q["cau_hoi"] for q in cau], "thuc_te") @ kho.T
nen = ket_hop(bm_q, cos_q, ALPHA)
ds_nen = danh_sach(nen)
kq_nen = danh_gia(ds_nen)
assert abs(kq_nen["mrr"] - 0.6546) < 5e-4, kq_nen

# ---------- bước 1: viết lại câu hỏi ----------
tl1 = goi_co_tran("viet_lai", {q["id"]: (HE_THONG_1, q["cau_hoi"]) for q in cau}, 600, TRAN["viet_lai"])
van_ban = {"kn": {}, "hyde": {}}
for q in cau:
    kq = tl1.get(q["id"])
    van_ban["kn"][q["id"]] = " ; ".join(step1_issues.lam_sach(kq)) if kq else ""
    doan = str(kq.get("doan") or "") if isinstance(kq, dict) else ""
    van_ban["hyde"][q["id"]] = re.sub(r"\s+", " ", step1_issues.SO_DIEU.sub(" ", doan)).strip()
thieu = {t: sum(not v for v in van_ban[t].values()) for t in van_ban}

tin_hieu, noi = {}, {}
for t, vb in van_ban.items():
    co = np.array([bool(vb[q["id"]]) for q in cau])
    ds = [vb[q["id"]] or q["cau_hoi"] for q in cau]  # câu thiếu: tín hiệu đặt về 0 bên dưới
    bm = bm25(ds)
    cos = ma_hoa(MODEL, ds, f"qr_{t}") @ kho.T
    tin_hieu[t] = {"bm": ve_0_1(bm) * co[:, None], "cos": ve_0_1(cos) * co[:, None],
                   "hyb": ket_hop(bm, cos, ALPHA) * co[:, None]}
    ds_noi = [(q["cau_hoi"] + "\n" + vb[q["id"]]).strip() for q in cau]
    noi[t] = ket_hop(bm25(ds_noi), ma_hoa(MODEL, ds_noi, f"qr_cau_{t}") @ kho.T, ALPHA)

ten_dieu = sorted(co_trong_kho)
vi_tri = {m: i for i, m in enumerate(ten_dieu)}
cua_dieu = np.array([vi_tri[ma_dieu(c)] for c in chunks])


def rrf(cac: list[tuple[np.ndarray, float]]) -> list[list[str]]:
    """cac: [(điểm chunk, trọng số)]; RRF trên xếp hạng Điều (Điều lấy điểm chunk tốt nhất)."""
    tong = np.zeros((len(cau), len(ten_dieu)))
    for diem, w in cac:
        d = np.full_like(tong, -np.inf)
        np.maximum.at(d, (slice(None), cua_dieu), diem)
        hang = np.empty_like(d)
        tt = np.argsort(-d, axis=1, kind="stable")
        np.put_along_axis(hang, tt, np.arange(1, len(ten_dieu) + 1)[None].repeat(len(cau), 0), axis=1)
        tong += w / (K_RRF + hang)
    return [[ten_dieu[j] for j in np.argsort(-h, kind="stable")[:TOP]] for h in tong]


dong, ds_cua = [], {}


def them(ten: str, cach: str, tham_so: dict, ds: list[list[str]]) -> None:
    ds_cua[ten] = ds
    dong.append({"cau_hinh": ten, "cach": cach} | tham_so | danh_gia(ds))
    print(f"  {ten:28} mrr {dong[-1]['mrr']:.4f}")


them("nen", "nen", {}, ds_nen)
for t in van_ban:
    them(f"{t}_noi", "noi", {"van_ban": t}, danh_sach(noi[t]))
    for s, x in tin_hieu[t].items():
        for g in CAC_G:
            them(f"{t}_cong_{s}_{g}", "cong", {"van_ban": t, "tin_hieu": s, "g1": g}, danh_sach(nen + g * x))
    for w in CAC_G:
        them(f"{t}_rrf_{w}", "rrf", {"van_ban": t, "tin_hieu": "hyb", "g1": w},
             rrf([(nen, 1.0), (tin_hieu[t]["hyb"], w)]))


def tot_nhat(loc) -> dict:
    """MRR cao nhất; hòa thì cấu hình đứng trước (đơn giản hơn) và trọng số nhỏ hơn."""
    ung = [d for d in dong if loc(d)]
    return max(ung, key=lambda d: (d["mrr"], -d.get("g1", 0) - d.get("g2", 0), -dong.index(d)))


tot = {t: tot_nhat(lambda d, t=t: d.get("van_ban") == t) for t in van_ban}
s_kn = tot_nhat(lambda d: d.get("van_ban") == "kn" and d["cach"] == "cong")["tin_hieu"]
s_hy = tot_nhat(lambda d: d.get("van_ban") == "hyde" and d["cach"] == "cong")["tin_hieu"]
for g1 in CAC_G:
    for g2 in CAC_G:
        them(f"ca_hai_{s_kn}_{g1}_{s_hy}_{g2}", "ca_hai",
             {"van_ban": "kn+hyde", "tin_hieu": f"{s_kn}+{s_hy}", "g1": g1, "g2": g2},
             danh_sach(nen + g1 * tin_hieu["kn"][s_kn] + g2 * tin_hieu["hyde"][s_hy]))
tot["ca_hai"] = tot_nhat(lambda d: d["cach"] == "ca_hai")
chon = tot_nhat(lambda d: True)

cot = ["cau_hinh", "cach", "van_ban", "tin_hieu", "g1", "g2"] + COT
with (DATA / "sweep.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cot)
    w.writeheader()
    w.writerows(dong)

# ---------- bước 2: Haiku xếp lại 20 Điều đầu ----------
de = {q["id"]: (HE_THONG_2, step3_rerank.de_bai(q["cau_hoi"], d[:K_RERANK], van_ban_dieu))
      for q, d in zip(cau, ds_cua[chon["cau_hinh"]])}
tl2 = goi_co_tran("rerank", de, 200, TRAN["rerank"])
ds_rr = [step3_rerank.xep_lai(d, K_RERANK, tl2.get(q["id"])) for q, d in zip(cau, ds_cua[chon["cau_hinh"]])]
kq_rr = danh_gia(ds_rr)

usage = json.loads((DATA / "usage.json").read_text(encoding="utf-8"))
tong = {
    "nen": {"lambda": LAM, "model": MODEL, "alpha": ALPHA, "so_cau": len(cau)},
    "chi_phi_usd": {k: v["usd"] for k, v in usage.items()} | {"tong": round(sum(v["usd"] for v in usage.values()), 4)},
    "usage": usage,
    "cau_thieu_van_ban": thieu,
    "cau_rerank_loi": len(cau) - len(tl2),
    "bang": {"nen": kq_nen} | {f"tot_{k}": v for k, v in tot.items()} | {"chon_rerank": chon["cau_hinh"],
                                                                          "rerank": kq_rr},
}
(DATA / "summary.json").write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(tong["bang"], ensure_ascii=False, indent=1))
print(json.dumps(tong["chi_phi_usd"], indent=1))
