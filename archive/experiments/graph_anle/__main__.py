"""Đồ thị đồng viện dẫn từ bản án (bộ tmquan/anle-toaan-gov-vn, CC-BY-4.0, 1.844 văn bản 2020–2025).

Mỗi bản án -> tập Điều (4 bộ luật 2015) được viện dẫn. Cạnh u->v: P(v|u) = số án có cả u và v / số án có u.
Lan điểm: g(v) = Σ_{u ∈ N Điều đầu} s'(u) · P(v|u) / P(v)^β   (s' = điểm ứng viên min-max; β phạt Điều phổ biến
như án phí, vật chứng). Điểm cuối = s + a · g' (g' min-max). Đo trên benchmark sạch (1.114 câu, 2.107 Điều), dò chéo
hai nửa câu (dò nửa này, chấm nửa kia), mục tiêu MRR và R@50.
"""
import collections, itertools, json, pathlib, re
import numpy as np
import pandas as pd
from experiments.evaluate import doc_chunks, doc_cau_hoi, ma_dieu
from experiments.fusion_all import signals as S
from experiments.query_decompose import signals as QD

D = pathlib.Path(__file__).parent
OUT = D / "data"; OUT.mkdir(exist_ok=True)
TRONG_SO = {"tach_y": 1.3, "kn_hyb": 0.7, "kn_bm": 0.3, "hyde_bm": 0.3, "ten_bm": 0.1}
BO = {"hình sự": "BLHS", "bộ luật hình sự": "BLHS", "tố tụng hình sự": "BLTTHS", "bộ luật tố tụng hình sự": "BLTTHS",
      "dân sự": "BLDS", "bộ luật dân sự": "BLDS", "tố tụng dân sự": "BLTTDS", "bộ luật tố tụng dân sự": "BLTTDS"}

# ---------- đồ thị ----------
ten = S.dieu(); assert ten == QD.dieu(); vt = {t: i for i, t in enumerate(ten)}
d = pd.read_parquet(D / "raw" / "documents.parquet")
d = d[d["year"].fillna(0) >= 2018]
an = []
for cl in d["citations_law"]:
    s = set()
    for x in cl if cl is not None else []:
        bo = BO.get(str(x.get("law_name") or "").strip().lower())
        so = re.sub(r"[^0-9a-z]", "", str(x.get("article") or "").lower())
        if bo and so and f"{bo} - {so}" in vt:
            s.add(vt[f"{bo} - {so}"])
    if len(s) >= 2:
        an.append(s)
n_dieu = len(ten)
dem = np.zeros(n_dieu); cung = np.zeros((n_dieu, n_dieu), dtype=np.float32)
for s in an:
    s = list(s); dem[s] += 1
    for u, v in itertools.permutations(s, 2):
        cung[u, v] += 1
P = cung / np.maximum(dem[:, None], 1)                 # P(v|u), hàng u
P[dem < 2] = 0                                          # u xuất hiện < 2 án: bỏ
pv = dem / len(an)
print(f"{len(an)} bản án có ≥2 Điều thuộc 4 bộ luật; {int((dem > 0).sum())} Điều xuất hiện; "
      f"theo bộ: { {b: int(((dem > 0) & np.array([t.startswith(b + ' ') for t in ten])).sum()) for b in ['BLHS', 'BLTTHS', 'BLDS', 'BLTTDS']} }")

# ---------- ứng viên (bậc thang trước reranking) ----------
chunks = doc_chunks()
cau = doc_cau_hoi("thuc_te", {ma_dieu(c) for c in chunks})
th = {"tach_y": QD.tin_hieu(cau, "max", 0.0), "kn_hyb": S.kn_hyb(cau), "kn_bm": S.kn_bm(cau),
      "hyde_bm": S.hyde_bm(cau), "ten_bm": S.ten_bm(cau)}
s = S.nen(cau).astype(np.float64)
for k, w in TRONG_SO.items():
    s += w * th[k]
NHAN = [{vt[n] for n in q["nhan"] if n in vt} for q in cau]
phu = np.mean([len([c for c in nh if dem[c] > 0]) / len(nh) for nh in NHAN])
print(f"{len(cau)} câu; tỉ lệ nhãn có mặt trong đồ thị: {phu:.3f}")
CHUNG = [{c for c in nh if ten[c].startswith("BLHS - ") and int(re.sub(r'\D', '', ten[c].split(' - ')[1]) or 999) <= 89}
         for nh in NHAN]


def chi_so(diem, idx):
    t = np.argpartition(-diem, 50, axis=1)[:, :50]
    t = np.take_along_axis(t, np.argsort(-np.take_along_axis(diem, t, 1), 1, kind="stable"), 1)
    kq = collections.defaultdict(list)
    for x, i in zip(t, idx):
        nh, ch = NHAN[i], CHUNG[i]; h = {c: r for r, c in enumerate(x)}
        kq["P@1"].append(float(x[0] in nh))
        for k in (5, 10, 20, 50):
            kq[f"R@{k}"].append(sum(h.get(c, 99) < k for c in nh) / len(nh))
        r = [h[c] for c in nh if c in h]; kq["MRR"].append(1 / (min(r) + 1) if r else 0.0)
        if ch: kq["R@20_chung_BLHS"].append(sum(h.get(c, 99) < 20 for c in ch) / len(ch))
    return {k: round(float(np.mean(v)), 4) for k, v in kq.items()}


def lan(idx, N, beta):
    x = s[idx]
    top = np.argpartition(-x, N, axis=1)[:, :N]
    v = np.take_along_axis(x, top, 1)
    v = (v - v.min(1, keepdims=True)) / np.ptp(v, 1, keepdims=True).clip(1e-9)
    Pb = P / np.maximum(pv, 1e-9)[None, :] ** beta
    g = np.einsum("qn,qnv->qv", v, Pb[top]) if N <= 20 else sum(v[:, j:j + 1] * Pb[top[:, j]] for j in range(N))
    return (g - g.min(1, keepdims=True)) / np.ptp(g, 1, keepdims=True).clip(1e-9)


def diem(idx, N, beta, a):
    x = s[idx]; x = (x - x.min(1, keepdims=True)) / np.ptp(x, 1, keepdims=True).clip(1e-9)
    return x + a * lan(idx, N, beta) if a else x


LUOI = [(N, b, a) for N in (3, 5, 10, 20) for b in (0, 0.5, 1.0) for a in (0.02, 0.05, 0.1, 0.2, 0.4)]


def do_tim(idx, muc):
    tot, cfg = chi_so(diem(idx, 5, 0, 0), idx)[muc], (5, 0, 0)
    for N, b, a in LUOI:
        m = chi_so(diem(idx, N, b, a), idx)[muc]
        if m > tot + 1e-6: tot, cfg = m, (N, b, a)
    return cfg


tat = np.arange(len(cau)); chan, le = tat[tat % 2 == 0], tat[tat % 2 == 1]
bang = {"ứng viên (bậc thang trước reranking)": chi_so(diem(tat, 5, 0, 0), tat)}
for muc in ("MRR", "R@50"):
    kq = []
    for dt, ch in [(chan, le), (le, chan)]:
        cfg = do_tim(dt, muc); kq.append((len(ch), chi_so(diem(ch, *cfg), ch), cfg))
    bang[f"+ đồ thị, dò theo {muc} (dò chéo)"] = {k: round(sum(n * r[k] for n, r, _ in kq) / len(cau), 4) for k in kq[0][1]}
    cfg = do_tim(tat, muc)
    bang[f"+ đồ thị, dò theo {muc} (dò cả bộ) cfg N,beta,a={cfg}"] = chi_so(diem(tat, *cfg), tat)
for k, v in bang.items():
    print(f"{k}\n   {v}")
(OUT / "ket_qua.json").write_text(json.dumps({"so_ban_an": len(an), "phu_nhan": round(float(phu), 4), "bang": bang},
                                             ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- giữ nguyên K Điều đầu của ứng viên, đồ thị chỉ sắp lại phần sau (để không hại P@1, phục vụ reranking) ----------
def giu_dau(idx, K, N, beta, a):
    x = diem(idx, N, beta, a)
    b = diem(idx, 5, 0, 0)
    top = np.argpartition(-b, K, axis=1)[:, :K]
    x = x.copy(); np.put_along_axis(x, top, 100 + np.take_along_axis(b, top, 1), 1)
    return x


bang2 = {}
for K in (10, 20):
    kq = []
    for dt, ch in [(chan, le), (le, chan)]:
        tot, cfg = -1, None
        for N, b, a in LUOI:
            m = chi_so(giu_dau(dt, K, N, b, a), dt)["R@50"]
            if m > tot: tot, cfg = m, (N, b, a)
        kq.append((len(ch), chi_so(giu_dau(ch, K, *cfg), ch), cfg))
    bang2[f"giữ {K} đầu + đồ thị cho phần sau (dò chéo theo R@50), cfg={[c for _, _, c in kq]}"] = {
        k: round(sum(n * r[k] for n, r, _ in kq) / len(cau), 4) for k in kq[0][1]}
for k, v in bang2.items():
    print(f"{k}\n   {v}")
j = json.loads((OUT / "ket_qua.json").read_text(encoding="utf-8")); j["giu_dau"] = bang2
(OUT / "ket_qua.json").write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
