"""Hệ cơ sở để so với tín hiệu từ bản án: ứng viên của rerank_g1 + điểm Haiku xếp lại đã cất, KHÔNG gọi LLM.

final = s + b2 · [mức 2] + b1 · [mức 1], s = điểm ứng viên min-max trên 50 Điều; b1, b2 = bộ "chinh_lai_theo_mrr" trong
rerank_g1/data/summary.json. Đề bài dựng lại y hệt rerank_g1 để tra đúng khóa cache (khóa có mã băm đề bài). Câu thiếu
câu trả lời xếp lại giữ thứ tự ứng viên (như rerank_g1) và được liệt kê. Không import rerank_g1.__main__ vì tệp đó gọi LLM.
Chấm trên toàn bộ câu và trên tập Điều đi kèm (benchmark/dieu_di_kem.csv, loai = that).
Ghi data/baseline_rank.json ({id: [[mã Điều, điểm final], ...]}, 50 cặp giảm dần), baseline_metrics.json, baseline_miss.csv.
"""
import ast
import collections
import csv
import hashlib
import json
import random
import re
from pathlib import Path

import numpy as np

from experiments.evaluate import GOC, cham, doc_cau_hoi, doc_chunks, ma_dieu
from experiments.fusion_all import signals as S
from experiments.level4_embedding import embedding
from experiments.query_decompose import signals as QD

OUT = Path(__file__).parent / "data"
G1 = GOC / "experiments" / "rerank_g1"
SO_TU = 150
TEN_BO = {"BLHS": "Bộ luật Hình sự", "BLTTHS": "Bộ luật Tố tụng hình sự", "BLDS": "Bộ luật Dân sự",
          "BLTTDS": "Bộ luật Tố tụng dân sự"}
CAC_K = (10, 20, 50)


def _cam(*_):
    raise SystemExit("thiếu vector trong cache, dừng (không mã hóa mới)")


embedding._local = _cam  # vector thiếu thì dừng, không ghi thêm gì ngoài thư mục này

tom_tat = json.loads((G1 / "data" / "summary.json").read_text(encoding="utf-8"))
chuan = tom_tat["sau_rerank"]["chinh_lai_theo_mrr"]
B1, B2 = chuan["b1"], chuan["b2"]
HE_THONG = next(ast.literal_eval(n.value) for n in ast.parse((G1 / "__main__.py").read_text(encoding="utf-8")).body
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "HE_THONG")

chunks = doc_chunks()
cau = doc_cau_hoi("thuc_te", {ma_dieu(c) for c in chunks})
ten = S.dieu()
assert ten == QD.dieu()
van_ban_dieu = {}
for c in chunks:
    van_ban_dieu.setdefault(ma_dieu(c), [c["ten_dieu"]] + ([c["cau_dan"]] if c["cau_dan"] else [])).append(c["noi_dung"])
van_ban_dieu = {m: " ".join(v) for m, v in van_ban_dieu.items()}

# ---------- 50 ứng viên ----------
th = {"tach_y": QD.tin_hieu(cau, "max", 0.0), "kn_hyb": S.kn_hyb(cau), "kn_bm": S.kn_bm(cau),
      "hyde_bm": S.hyde_bm(cau), "ten_bm": S.ten_bm(cau)}
diem = S.nen(cau).astype(np.float64)
for k, w in tom_tat["trong_so_ung_vien"].items():
    diem += w * th[k]
top = np.argpartition(-diem, 50, axis=1)[:, :50]
top = np.take_along_axis(top, np.lexsort((top, -np.take_along_axis(diem, top, 1)), axis=1), 1)

# ---------- xếp lại từ cache ----------
vd = QD.van_de(cau)
cache = json.loads((G1 / "data" / "g1.json").read_text(encoding="utf-8"))


def muc_g1(q: dict, uv: list[str]) -> dict[str, int] | None:
    """{mã Điều: mức} Haiku đã chọn; None nếu không có trong cache hoặc câu trả lời hỏng."""
    ds = uv[:20]
    random.Random(f"{q['id']}|G1").shuffle(ds)
    dong = [f"[{i}] {TEN_BO[m.split(' - ')[0]]} - {' '.join(van_ban_dieu[m].split()[:SO_TU])}"
            for i, m in enumerate(ds, 1)]
    goi_y = "\n".join(f"- {t}" + (f" ({b})" if b else "") for t, b in vd[q["id"]]) or "- (không có)"
    de = (f"Câu hỏi: {q['cau_hoi']}\n\nCác vấn đề pháp lý đã tách:\n{goi_y}\n\nCác Điều luật:\n" + "\n".join(dong))
    kq = cache.get(f"{q['id']}#G1|{hashlib.sha1((HE_THONG + de).encode()).hexdigest()[:12]}")
    chon = kq.get("chon") if isinstance(kq, dict) else None
    if not isinstance(chon, list):
        return None
    ra = {}
    for x in chon:
        if not isinstance(x, dict):
            continue
        so, muc, tt = x.get("so"), x.get("muc"), x.get("tinh_tiet")
        if isinstance(so, bool) or not isinstance(so, int) or not 1 <= so <= len(ds):
            continue
        if muc not in (1, 2) or isinstance(muc, bool) or not isinstance(tt, str) or not tt.strip():
            continue
        ra[ds[so - 1]] = max(ra.get(ds[so - 1], 0), muc)
    return ra


rank, uv_cua, thieu_g1 = {}, {}, []
for q, t, d in zip(cau, top, diem):
    uv, x = [ten[j] for j in t], d[t]
    s = (x - x.min()) / (x.max() - x.min() if x.max() > x.min() else 1)
    muc = muc_g1(q, uv)
    if muc is None:
        thieu_g1.append(q["id"])
        muc = {}
    f = [float(s[i]) + {2: B2, 1: B1}.get(muc.get(m), 0.0) for i, m in enumerate(uv)]
    uv_cua[q["id"]] = uv
    rank[q["id"]] = [[uv[i], f[i]] for i in sorted(range(50), key=lambda i: (-f[i], i))]
thieu = {"xep_lai_g1": thieu_g1, "tach_y": [q["id"] for q in cau if not vd[q["id"]]],
         "khai_niem": [q["id"] for q, v in zip(cau, S.van_ban_viet_lai(cau, "kn")) if not v],
         "hyde": [q["id"] for q, v in zip(cau, S.van_ban_viet_lai(cau, "hyde")) if not v]}
xep = {i: [m for m, _ in v] for i, v in rank.items()}


# ---------- chấm ----------
def trung_binh(ds_cau: list[dict]) -> dict:
    """cham của evaluate (MRR, P@1, R@10); recall@20, @50 tính cùng công thức vì cham không có."""
    tong = collections.Counter()
    for q in ds_cau:
        ds, kq = xep[q["id"]], cham(xep[q["id"]], q["nhan"])
        tong.update({"MRR": kq["mrr"], "P@1": kq["precision@1"], "R@10": kq["recall@10"],
                     "R@20": sum(n in ds[:20] for n in q["nhan"]) / len(q["nhan"]),
                     "R@50": sum(n in ds for n in q["nhan"]) / len(q["nhan"])})
    return {"so_cau": len(ds_cau)} | {k: round(v / len(ds_cau), 4) for k, v in tong.items()}


def theo_nhan(cap: list[tuple[str, str]]) -> dict:
    """Recall tính trên nhãn: cap = [(id câu, mã Điều)]."""
    hang = [xep[i].index(m) + 1 for i, m in cap if m in xep[i]]
    return {"so_nhan": len(cap)} | {f"R@{k}": round(sum(h <= k for h in hang) / len(cap), 4) for k in CAC_K} | {
        "vi_tri_trung_binh": round(float(np.mean(hang)), 2), "vi_tri_trung_vi": float(np.median(hang)),
        "so_ngoai_top50": len(cap) - len(hang)}


cau_cua = {q["id"]: q for q in cau}
that = [r for r in csv.DictReader((GOC / "benchmark" / "dieu_di_kem.csv").open(encoding="utf-8-sig"))
        if r["loai"] == "that"]
assert all(r["id"] in cau_cua for r in that)
tach_so = re.compile(r"[\s;,]+")
chung, rieng = {}, {}  # (id, mã Điều) -> dòng; dict để bỏ trùng mà giữ thứ tự
for r in that:
    for cot, kho in (("dieu_chung", chung), ("dieu_rieng", rieng)):
        for so in filter(None, tach_so.split(r[cot].strip())):
            ma = f"{r['bo_luat']} - {so}"
            assert ma in cau_cua[r["id"]]["nhan"], (r["id"], ma)
            kho.setdefault((r["id"], ma), r)

ket = {"cau_hinh": {"trong_so_ung_vien": tom_tat["trong_so_ung_vien"], "b1": B1, "b2": B2},
       "thieu_cache": thieu, "toan_bo": trung_binh(cau),
       "toan_bo_bo_cau_thieu_xep_lai": trung_binh([q for q in cau if q["id"] not in thieu_g1]), "dieu_di_kem": {}}
for nhom, bo in (("BLHS", {"BLHS"}), ("BLDS", {"BLDS"}), ("ca_hai", {"BLHS", "BLDS"})):
    ids = {r["id"] for r in that if r["bo_luat"] in bo}
    ket["dieu_di_kem"][nhom] = {
        "moi_nhan": trung_binh([q for q in cau if q["id"] in ids]),
        "dieu_chung": theo_nhan([c for c in chung if c[1].split(" - ")[0] in bo]),
        "dieu_rieng": theo_nhan([c for c in rieng if c[1].split(" - ")[0] in bo])}
lech = {k: round(ket["toan_bo"][a] - chuan[k], 4) for k, a in
        (("mrr", "MRR"), ("precision@1", "P@1"), ("recall@10", "R@10"), ("recall@20", "R@20"), ("recall@50", "R@50"))}
ket["lech_so_voi_rerank_g1"] = lech

OUT.mkdir(exist_ok=True)
(OUT / "baseline_rank.json").write_text(json.dumps(rank, ensure_ascii=False), encoding="utf-8")
(OUT / "baseline_metrics.json").write_text(json.dumps(ket, ensure_ascii=False, indent=1), encoding="utf-8")
lot = []
for (i, m), r in chung.items():
    h = xep[i].index(m) + 1 if m in xep[i] else None
    if h is None or h > 20:
        lot.append({"id": i, "dieu_rieng": "; ".join(f"{r['bo_luat']} - {x}" for x in tach_so.split(r["dieu_rieng"].strip())),
                    "dieu_chung": m, "vi_tri": h or ">50", "top3": "; ".join(xep[i][:3])})
with (OUT / "baseline_miss.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["id", "dieu_rieng", "dieu_chung", "vi_tri", "top3"])
    w.writeheader()
    w.writerows(lot)

# ---------- in ----------
print(json.dumps(ket, ensure_ascii=False, indent=1))
print(f"{len(lot)} nhãn chung lọt khỏi top 20")
print("lọt nhiều nhất (lọt / tổng số lần là nhãn chung):")
tong_chung = collections.Counter(m for _, m in chung)
for m, n in collections.Counter(x["dieu_chung"] for x in lot).most_common(10):
    print(f"  {m}: {n}/{tong_chung[m]}  {van_ban_dieu[m][:70]}")
vt, hang_cau = {m: j for j, m in enumerate(ten)}, {q["id"]: n for n, q in enumerate(cau)}
tho = [int((diem[hang_cau[x["id"]]] > diem[hang_cau[x["id"]], vt[x["dieu_chung"]]]).sum()) + 1 for x in lot]
print("hạng của nhãn lọt trong điểm ứng viên trên mọi Điều:",
      {f"{a}-{b}": sum(a <= h <= b for h in tho) for a, b in ((1, 20), (21, 30), (31, 50), (51, 100), (101, 300), (301, 2107))})
