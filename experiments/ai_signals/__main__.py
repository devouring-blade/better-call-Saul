"""Tín hiệu LLM và điểm Haiku G1 cho cả bộ câu hỏi AI (5421 câu, 1 nhãn chính mỗi câu).

Bước (mỗi bước LLM chạy thử SO_THU câu cách đều, ước tính theo token thật, tổng đã tiêu + ước tính vượt TRAN thì dừng):
  1. viet_lai     câu lệnh HE_THONG_1 của query_rewrite (khái niệm + HyDE), max_tokens 600
  2. tach_van_de  câu lệnh của query_decompose/signals.py, max_tokens 300
  3. tín hiệu cấp Điều (common.tin_hieu) -> data/th_ai_<tên>.npy; bậc thang nền + từng tín hiệu
  4. g1           Haiku chấm 20 Điều đầu của ứng viên (trọng số hiện tại), như rerank_g1 -> data/muc_ai.json
Câu lỗi được gọi lại một lượt. Ghi data/usage.json, data/buoc_a.json.
"""
import hashlib
import json

import numpy as np

from experiments.ai_signals import common as C
from experiments.ai_signals import llm_call
from experiments.evaluate import doc_cau_hoi
from experiments.query_decompose import signals as QD

DATA = llm_call.DATA
DATA.mkdir(exist_ok=True)
TRAN, SO_THU = 8.00, 20  # USD, cho cả việc (gồm mọi bước)

k = C.kho()
cau = doc_cau_hoi("ai", set(k["dieu"]))
print(f"bộ AI: {len(cau)} câu")


def da_tieu() -> float:
    f = DATA / "usage.json"
    return sum(t["usd"] for t in json.loads(f.read_text(encoding="utf-8")).values()) if f.exists() else 0.0


def buoc(ten: str, viec: dict, toi_da: int) -> dict:
    ds = list(viec)
    thu = [ds[round(x)] for x in np.linspace(0, len(ds) - 1, SO_THU)]
    llm_call.chay_nhieu(ten, {x: viec[x] for x in thu}, toi_da)
    f = DATA / f"{ten}.json"
    da = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    con = sum(f"{x}|{hashlib.sha1(''.join(v).encode()).hexdigest()[:12]}" not in da for x, v in viec.items())
    uoc = llm_call.du_kien(ten, con)
    print(f"  [{ten}] còn {con} lần gọi, ước tính {uoc:.4f} USD; đã tiêu {da_tieu():.4f}; trần {TRAN}")
    if da_tieu() + uoc > TRAN:
        raise SystemExit(f"[{ten}] vượt trần, dừng")
    llm_call.chay_nhieu(ten, viec, toi_da)
    return llm_call.chay_nhieu(ten, viec, toi_da)  # lượt hai: chỉ gọi lại câu lỗi


# ---------- 1, 2: viết lại và tách vấn đề ----------
viet_lai = buoc("viet_lai", {q["id"]: (C.HE_THONG_1, q["cau_hoi"]) for q in cau}, 600)
tra_tach = buoc(QD.TEN, QD.viec(cau), QD.TOI_DA)
van_de = {q["id"]: QD.lam_sach(tra_tach.get(q["id"])) for q in cau}

# ---------- 3: tín hiệu ----------
f_th = {t: DATA / f"th_ai_{t}.npy" for t in C.TIN_HIEU}
if all(f.exists() for f in f_th.values()):
    th = {t: np.load(f) for t, f in f_th.items()}
else:
    th = C.tin_hieu(cau, viet_lai, van_de, "ai")
    for t, f in f_th.items():
        np.save(f, th[t])
L = C.ma_tran_nhan(cau)
bac = {"nen": C.cham(C.xep(th, {}, 0, 0, None), L)}
w = {}
for t, v in C.TRONG_SO.items():
    w[t] = v
    bac[f"+{t} {v}"] = C.cham(C.xep(th, w, 0, 0, None), L)
for t, v in C.TRONG_SO.items():
    bac[f"nen+{t} {v} (riêng)"] = C.cham(C.xep(th, {t: v}, 0, 0, None), L)
for kq, x in bac.items():
    print(f"  {kq:26} mrr {x['mrr']:.4f}  r@10 {x['recall@10']:.4f}  r@50 {x['recall@50']:.4f}")

# ---------- 4: Haiku G1 ----------
diem = C.diem_ung_vien(th, C.TRONG_SO)
top = C.top50(diem)
viec, thu_tu = {}, {}
for q, t in zip(cau, top):
    noi_dung, ds = C.de_bai_g1(q, [k["dieu"][j] for j in t], van_de[q["id"]])
    viec[f"{q['id']}#G1"] = (C.HE_THONG_G1, noi_dung)
    thu_tu[f"{q['id']}#G1"] = ds
tra = buoc("g1", viec, 800)
muc = {q["id"]: C.lam_sach_g1(tra.get(f"{q['id']}#G1"), thu_tu[f"{q['id']}#G1"]) for q in cau}
(DATA / "muc_ai.json").write_text(json.dumps({"muc": muc, "da_cham": {q["id"]: thu_tu[f"{q['id']}#G1"] for q in cau}},
                                             ensure_ascii=False), encoding="utf-8")
G = C.ma_tran_muc(cau, muc)
sau = C.cham(C.xep(th, C.TRONG_SO, 0.3, 0.6, G), L)
print("ứng viên + G1 (b1 0,3, b2 0,6):", sau)

usage = json.loads((DATA / "usage.json").read_text(encoding="utf-8"))
(DATA / "buoc_a.json").write_text(json.dumps({
    "so_cau": len(cau), "bac_thang_truoc_rerank": bac, "g1_b1_0.3_b2_0.6": sau,
    "loi_hoac_thieu": {"viet_lai": len(cau) - len(viet_lai), "tach_van_de": len(cau) - len(tra_tach),
                       "tach_rong": sum(not v for v in van_de.values()),
                       "g1": sum(v is None for v in muc.values()), "g1_rong": sum(v == {} for v in muc.values())},
    "chi_phi_usd": {t: v["usd"] for t, v in usage.items()} | {"tong": round(da_tieu(), 4)}, "usage": usage,
}, ensure_ascii=False, indent=1), encoding="utf-8")
