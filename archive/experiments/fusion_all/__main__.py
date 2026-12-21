"""Gộp mọi tín hiệu cấp Điều (signals.py): điểm = nền + Σ w_s · tín hiệu_s, mọi tín hiệu đã ở [0, 1] theo câu.

Bước 1: từng tín hiệu thêm riêng vào nền, w = 0,1 ... 2 (giá trị biên của từng tín hiệu).
Bước 2: dò trọng số theo tọa độ (coordinate ascent): bắt đầu từ trọng số đã biết tốt (kn_hyb 1,1; hyde_bm 0,7;
chuong 0,1), lần lượt thử w = 0 ... 2 bước 0,1 cho từng tín hiệu, giữ các tín hiệu khác cố định; chỉ đổi khi tốt
hơn hẳn; lặp tới khi một lượt không đổi gì (tối đa SO_LUOT lượt). Làm hai lần: theo MRR và theo recall@20
(hòa thì theo MRR).
Chỉ dùng câu trả lời LLM đã cất, không gọi LLM. Cả bộ câu hỏi thật, không chia dev/test.
Ghi data/sweep.csv, data/summary.json.
"""
import csv
import json

from experiments.evaluate import doc_cau_hoi
from experiments.fusion_all import signals as S

CAC_W = [round(i * 0.1, 1) for i in range(21)]
BAT_DAU = {"kn_hyb": 1.1, "hyde_bm": 0.7, "chuong": 0.1}
SO_LUOT = 5
MRR_NEN = 0.6962

cau = doc_cau_hoi("thuc_te", set(S.dieu()))
th = S.tat_ca(cau)
phu = [t for t in S.TEN if t != "nen"]
dong, nho = [], {}


def cham(w: dict) -> dict:
    khoa = tuple(sorted((k, v) for k, v in w.items() if v))
    if khoa not in nho:
        diem = th["nen"].copy()
        for k, v in khoa:
            diem += v * th[k]
        nho[khoa] = S.danh_gia(diem, cau)
    return nho[khoa]


def ghi(buoc: str, w: dict) -> dict:
    kq = cham(w)
    dong.append({"buoc": buoc} | {t: w.get(t, 0.0) for t in phu} | kq)
    return kq


kq_nen = ghi("nen", {})
assert abs(kq_nen["mrr"] - MRR_NEN) < 5e-4, kq_nen

# bước 1: từng tín hiệu riêng
rieng = {}
for t in phu:
    kq = {w: ghi(f"rieng_{t}", {t: w}) for w in CAC_W[1:]}
    rieng[t] = {}
    for muc in ("mrr", "recall@20"):
        w = max(kq, key=lambda x: (kq[x][muc], kq[x]["mrr"], -x))
        rieng[t][muc] = {"w": w} | kq[w]
    print(f"  {t:9} mrr {rieng[t]['mrr']['mrr']:.4f} (w {rieng[t]['mrr']['w']})"
          f"  r@20 {rieng[t]['recall@20']['recall@20']:.4f} (w {rieng[t]['recall@20']['w']})")


# bước 2: dò theo tọa độ
def do_toa_do(muc: str) -> tuple[dict, dict, int]:
    w = {t: BAT_DAU.get(t, 0.0) for t in phu}
    diem = lambda kq: (kq[muc], kq["mrr"])
    tot = diem(ghi(f"toa_do_{muc}", w))
    for luot in range(1, SO_LUOT + 1):
        doi = False
        for t in phu:
            for v in CAC_W:
                thu = w | {t: v}
                d = diem(ghi(f"toa_do_{muc}", thu))
                if d > tot:
                    tot, w, doi = d, thu, True
        print(f"  [{muc}] lượt {luot}: {tot}")
        if not doi:
            break
    return {t: v for t, v in w.items() if v}, cham(w), luot


ket = {}
for muc in ("mrr", "recall@20"):
    w, kq, luot = do_toa_do(muc)
    ket[muc] = {"trong_so": w, "so_luot": luot} | kq

with (S.DATA / "sweep.csv").open("w", encoding="utf-8-sig", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=list(dong[0]))
    wr.writeheader()
    wr.writerows(dong)
tong = {
    "nen": {"lambda": S.LAM, "model": S.MODEL, "alpha": S.ALPHA, "so_cau": len(cau), "so_dieu": len(S.dieu())},
    "cau_thieu_llm": {t: int((th[t].max(axis=1) == 0).sum()) for t in ("kn_hyb", "hyde_bm", "chuong")},
    "bang": {"nen": kq_nen} | {f"nen+{t}": rieng[t] for t in phu}
            | {"tot_mrr": ket["mrr"], "tot_recall@20": ket["recall@20"]},
}
(S.DATA / "summary.json").write_text(json.dumps(tong, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(ket, ensure_ascii=False, indent=1))
