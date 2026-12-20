"""Hỏi LLM Chương: Claude Haiku đọc câu hỏi và danh sách 132 Chương, trả tối đa 5 Chương khả dĩ nhất; dùng làm tín
hiệu thêm để xếp lại Điều. So với cách bỏ phiếu không tốn tiền ở experiments/chapter_voting.

Nền như chapter_voting: comBM25 cộng thẳng điểm gốc (λ = 0,3) + vn_law, α = 0,2. Điểm của một Điều = điểm chunk tốt
nhất của nó. Chương của một Điều = bộ luật + ba mức đầu của dòng ngữ cảnh (Bộ luật > Phần > Chương).
Xếp lại trên mọi Điều trong kho: điểm mới = điểm hybrid + β · w, w theo Chương của Điều:
  hang  1 / thứ hạng của Chương trong danh sách LLM trả (1, 1/2, 1/3, ...)
  deu   1 nếu Chương có trong danh sách
  0 nếu không có. β = 0 là hybrid gốc. Giữ 50 Điều đầu rồi chấm.

Chỉ chạy trên bộ câu hỏi thật, không chia dev/test; cách tính và β chọn theo MRR (hòa thì β nhỏ hơn).
Trước khi chạy hết, chạy thử 20 câu đầu, ngoại suy tiền cho cả bộ; quá TRAN_USD thì dừng.
Ghi data/chuong_nhanh.json (câu trả lời LLM, gọi qua goi.py), data/usage.json, data/sweep.csv, data/summary.json.
"""
import csv
import json
import math
from pathlib import Path

import numpy as np

from experiments.BM25.combm25 import ComBM25
from experiments.evaluate import COT, TOP, cham, doc_cau_hoi, doc_chunks, ma_dieu
from experiments.level4_embedding.embedding import ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop
from experiments.chapter_llm.goi import MODEL as MODEL_LLM, chay_nhieu

DATA = Path(__file__).parent / "data"
DATA.mkdir(exist_ok=True)
LAM, MODEL, ALPHA = 0.3, "vn_law", 0.2
TEN = "chuong_nhanh"  # gọi qua goi.py (tắt thinking, cache đề bài); "chuong" là hai lần chạy thử cũ qua proposed/llm.py
SO_CHAY_THU, TRAN_USD = 20, 1.20
TOI_DA = 5
CACH = ["hang", "deu"]
CAC_BETA = [round(i * 0.05, 2) for i in range(21)]
KHOI = 500
MRR_GOC = 0.6546

chunks = doc_chunks()
co_trong_kho = {ma_dieu(c) for c in chunks}
chuong = {ma_dieu(c): c["bo_luat"] + " | " + " > ".join(c["ngu_canh"].split(" > ")[:3]) for c in chunks}
hien = {chuong[ma_dieu(c)]: c["bo_luat"] + " | " + " > ".join(c["ngu_canh"].split(" > ")[1:3]) for c in chunks}
ds_chuong = sorted(set(chuong.values()))
cau = doc_cau_hoi("thuc_te", co_trong_kho)

HE_THONG = (
    "Bạn là chuyên gia pháp luật Việt Nam. Dưới đây là danh sách các Chương của các bộ luật, mỗi dòng có số thứ tự, "
    "tên viết tắt bộ luật, rồi Phần > Chương.\n"
    "Người dùng gửi một câu hỏi pháp lý. Hãy chọn tối đa 5 Chương chứa các Điều luật có khả năng trả lời câu hỏi nhất, "
    "xếp từ khả dĩ nhất trở xuống.\n"
    'Chỉ trả về đúng một đối tượng JSON {"chuong": [tối đa 5 số]}. Không giải thích, không suy luận, không viết gì '
    "trước hay sau JSON.\n\n"
    + "\n".join(f"{i}. {hien[c]}" for i, c in enumerate(ds_chuong))
)


def hoi_llm(ds: list[dict]) -> tuple[dict[str, dict], int]:
    return chay_nhieu(TEN, {q["id"]: (HE_THONG, q["cau_hoi"]) for q in ds}, DATA)


def chi_phi(ten: str | None = TEN) -> dict:
    """Số token, tiền của một lượt ghi trong usage.json; ten = None: cả tệp."""
    f = DATA / "usage.json"
    tong = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    return tong if ten is None else tong.get(ten, {})


def lam_sach(kq) -> list[str]:
    """JSON LLM -> danh sách khóa Chương hợp lệ, bỏ số sai và trùng, giữ thứ tự."""
    ra = []
    for x in (kq or {}).get("chuong", []) if isinstance(kq, dict) else []:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or x != int(x) or not 0 <= int(x) < len(ds_chuong):
            continue
        c = ds_chuong[int(x)]
        if c not in ra:
            ra.append(c)
    return ra[:TOI_DA]


# chạy thử, ngoại suy tiền
truoc = chi_phi()
hoi_llm(cau[:SO_CHAY_THU])
u = chi_phi()
lan = u.get("lan_goi", 0) - truoc.get("lan_goi", 0)
usd = u.get("usd_uoc_tinh", 0) - truoc.get("usd_uoc_tinh", 0)
if not lan:  # chạy thử đã cất sẵn: ước theo trung bình mọi lần gọi đã ghi
    lan, usd = u.get("lan_goi", 0), u.get("usd_uoc_tinh", 0)
du_kien = usd / lan * len(cau) if lan else math.inf
print(f"chạy thử: {lan} lần gọi, {usd:.4f} USD; dự kiến cả bộ {len(cau)} câu ~{du_kien:.3f} USD")
if du_kien > TRAN_USD:
    raise SystemExit(f"dừng: dự kiến {du_kien:.3f} USD > {TRAN_USD} USD")

tra, so_goi_hong = hoi_llm(cau)
llm = {q["id"]: lam_sach(tra.get(q["id"])) for q in cau}
so_hong = sum(not v for v in llm.values())

# độ đúng của việc đoán Chương
trung = {1: 0, 3: 0, 5: 0}
for q in cau:
    can = {chuong[n] for n in q["nhan"]}
    for n in trung:
        trung[n] += bool(can & set(llm[q["id"]][:n]))
doan = {f"dung_top{n}": round(v / len(cau), 4) for n, v in trung.items()}

# điểm hybrid của mọi Điều (Điều xếp theo chunk đầu tiên của nó trong kho)
dieu = list(dict.fromkeys(ma_dieu(c) for c in chunks))
so = {d: i for i, d in enumerate(dieu)}
cua = np.array([so[ma_dieu(c)] for c in chunks])
xep = np.argsort(cua, kind="stable")
dau = np.searchsorted(cua[xep], np.arange(len(dieu)))
he = ComBM25([c["text_bm25"] for c in chunks])
kho = ma_hoa(MODEL, [c["text"] for c in chunks], "chunks")
vec = ma_hoa(MODEL, [q["cau_hoi"] for q in cau], "thuc_te")
diem = []
for s in range(0, len(cau), KHOI):
    d1, d2 = zip(*(he.hai_diem(q["cau_hoi"]) for q in cau[s:s + KHOI]))
    h = ket_hop(LAM * np.array(d1) + (1 - LAM) * np.array(d2), vec[s:s + KHOI] @ kho.T, ALPHA)
    diem.append(np.maximum.reduceat(h[:, xep], dau, axis=1))
diem = np.vstack(diem)
chuong_dieu = [chuong[d] for d in dieu]


def trong_so(ds: list[str], cach: str) -> np.ndarray:
    w = {c: (1 / (i + 1) if cach == "hang" else 1.0) for i, c in enumerate(ds)}
    return np.array([w.get(c, 0.0) for c in chuong_dieu])


W = {cach: np.vstack([trong_so(llm[q["id"]], cach) for q in cau]) for cach in CACH}


def danh_gia(cach: str, beta: float) -> dict:
    moi = diem + beta * W[cach]
    tong = dict.fromkeys(COT, 0.0)
    for q, hang in zip(cau, moi):
        top = np.argsort(-hang, kind="stable")[:TOP]
        kq = cham([dieu[i] for i in top], q["nhan"])
        for c in COT:
            tong[c] += kq[c]
    return {"so_cau": len(cau)} | {c: round(tong[c] / len(cau), 4) for c in COT}


dong, ket = [], {}
for cach in CACH:
    for beta in CAC_BETA:
        ket[(cach, beta)] = r = danh_gia(cach, beta)
        dong.append({"cach": cach, "beta": beta} | r)
with (DATA / "sweep.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dong[0]))
    w.writeheader()
    w.writerows(dong)

goc = ket[(CACH[0], 0.0)]
assert abs(goc["mrr"] - MRR_GOC) < 1e-3, goc
tot = max(ket, key=lambda x: (ket[x]["mrr"], -x[1]))
tong = {
    "nen": {"lambda": LAM, "model": MODEL, "alpha": ALPHA},
    "llm": {"model": MODEL_LLM, "so_cau": len(cau), "so_lan_goi_hong_luot_cuoi": so_goi_hong,
            "so_cau_khong_co_chuong_hop_le": so_hong, "chi_phi": chi_phi(None),
            "tong_usd": round(sum(v["usd_uoc_tinh"] for v in chi_phi(None).values()), 4)},
    "doan_chuong": doan,
    "hybrid_goc": goc,
    "chapter_llm": {"cach": tot[0], "beta": tot[1]} | ket[tot],
}
(DATA / "summary.json").write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(tong, ensure_ascii=False, indent=1))
