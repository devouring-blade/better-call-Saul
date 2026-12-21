"""Bảng tra "Điều đi kèm" từ bản án (luật kết hợp) và ghép vào hệ cơ sở. Không gọi LLM. Thiết kế: thiet_ke_bang_tra.md.

Mỗi bản án là một tập Điều T thuộc 4 bộ luật. Với cạnh u -> v:
  support n(u,v) = số bản án có cả u và v;  confidence P(v|u) = n(u,v) / n(u);  lift = P(v|u) / P(v), P(v) = n(v) / N.
Chỉ giữ cạnh có n(u) >= 5 và n(u,v) >= 3. Bản án trùng nguyên văn (một bản án đăng nhiều lần) chỉ đếm một lần.
Ghép: g(v) = tổng trên các Điều neo u của s'(u) · P(v|u) · lift^gamma; f(v) = s'(v) + a · g'(v).
Vòng 2, đo riêng rồi đo chung trên nền neo 10:
  (A) thêm lớp cạnh dựng từ các Điều trong phần nhận định: w = w_quyết_định + lambda · w_nhận_định;
  (B) Điều của BLTTHS, BLTTDS không được chèn từ ngoài 50 ứng viên; biến thể _lift chỉ chèn Điều có một cạnh từ Điều neo
      với lift >= 1,5. Điểm của Điều đã có trong 50 ứng viên không đổi.
Ghi data/cooc.json (hai loại án cộng n), cooc_hinh_su.json, cooc_dan_su.json, cooc_nhan_dinh.json, cooc_stats.json,
cooc_metrics.json (vòng 2 ở khóa vong_2), cooc_miss.csv (vòng 1), cooc_miss_v2.csv (hệ đã chốt).
"""
import collections
import csv
import json
import random
import re
from pathlib import Path

import numpy as np

from experiments.evaluate import GOC, cham, doc_cau_hoi, doc_chunks, ma_dieu
from experiments.judgment_corpus.parse import rut_dieu_nhan_dinh

OUT = Path(__file__).parent / "data"
BO = ("BLHS", "BLTTHS", "BLDS", "BLTTDS")
N_U, N_UV = 5, 3  # ngưỡng support ở kho tham chiếu; kho lớn hơn thì nâng cùng tỉ lệ, nếu không Điều hiếm lift cao lấn Điều đi kèm thật
KHO_THAM_CHIEU = 3377
TEN_LOAI = {"hinh_su": "HS", "dan_su": "DS"}

chunks = doc_chunks()
ten_dieu = {ma_dieu(c): c["ten_dieu"] for c in chunks}
ten = sorted(ten_dieu)
vt = {m: i for i, m in enumerate(ten)}


# ---------- 1. đọc và lọc bản án ----------
def tap_dieu(dieu: list[dict]) -> set[str]:
    return {f"{d['bo']} - {d['dieu']}{d.get('hau_to', '')}" for d in dieu if d["bo"] in BO}


def doc_ban_an() -> tuple[list[dict], dict]:
    """Bản án đã bỏ bản trùng benchmark và bản trùng nguyên văn, kèm số đếm."""
    ds = [json.loads(l) for l in (OUT / "judgments.jsonl").open(encoding="utf-8")]
    so_hieu = set()
    for r in csv.DictReader((GOC / "benchmark" / "benchmark.csv").open(encoding="utf-8-sig")):
        so_hieu |= {(int(a), b, c) for a, b, c in re.findall(r"(\d+)/(\d{4})/(HS|DS)", r["tra_loi"])}
    dem = {"tong": collections.Counter(), "trung_benchmark": collections.Counter(), "trung_nguyen_van": collections.Counter(),
           "dung": collections.Counter(), "khong_co_dieu_4_bo": collections.Counter()}
    giu, thay = [], set()
    for r in ds:
        loai = r["loai"]
        dem["tong"][loai] += 1
        m = re.search(r"số\s+(\d+)\D.*?ngày\s+\d+/\d+/(\d{4})", r["so_ngay_toa"] or "")  # null: PDF không có dòng index
        if m and (int(m[1]), m[2], TEN_LOAI[loai]) in so_hieu:
            dem["trung_benchmark"][loai] += 1
            continue
        khoa = tuple(" ".join((r[k] or "").split()) for k in ("noi_dung", "nhan_dinh", "quyet_dinh"))
        if any(khoa) and khoa in thay:
            dem["trung_nguyen_van"][loai] += 1
            continue
        thay.add(khoa)
        r["tap"] = tap_dieu(r["dieu"])
        r["tap_nhan_dinh"] = tap_dieu(rut_dieu_nhan_dinh(r["nhan_dinh"], loai))
        dem["dung"][loai] += 1
        dem["khong_co_dieu_4_bo"][loai] += not r["tap"]
        giu.append(r)
    return giu, {"so_hieu_trong_benchmark": sorted(f"{a}/{b}/{c}" for a, b, c in so_hieu)} | dem


# ---------- 2. bảng tra ----------
class Bang:
    """n(u), support, confidence, lift dạng ma trận trên mọi Điều của kho; cạnh dưới ngưỡng bằng 0."""

    def __init__(self, cac_tap: list[set[str]], n_u: int | None = None, n_uv: int | None = None):
        tile = max(1.0, len(cac_tap) / KHO_THAM_CHIEU)
        self.n_u = round(N_U * tile) if n_u is None else n_u
        self.n_uv = round(N_UV * tile) if n_uv is None else n_uv
        n_u, n_uv = self.n_u, self.n_uv
        X = np.zeros((len(cac_tap), len(ten)), dtype=np.float32)
        for i, t in enumerate(cac_tap):
            X[i, [vt[m] for m in t if m in vt]] = 1
        self.N, self.n = len(cac_tap), X.sum(0).astype(np.float64)
        sup = (X.T @ X).astype(np.float64)
        np.fill_diagonal(sup, 0)
        sup[self.n < n_u] = 0
        sup[sup < n_uv] = 0
        self.sup = sup
        self.conf = sup / np.maximum(self.n, 1)[:, None]
        self.lift = self.conf * self.N / np.maximum(self.n, 1)[None, :]

    def w(self, gamma: float) -> np.ndarray:
        return self.conf * np.where(self.sup > 0, self.lift, 0) ** gamma if gamma else self.conf

    def to_table(self) -> dict:
        ra = {}
        for u in np.flatnonzero(self.sup.any(1)):
            vs = sorted(np.flatnonzero(self.sup[u]), key=lambda v: (-self.conf[u, v], v))
            ra[ten[u]] = {ten[v]: [int(self.sup[u, v]), round(self.conf[u, v], 4), round(self.lift[u, v], 3)] for v in vs}
        return ra

    def ghi(self, f: Path) -> None:
        f.write_text(json.dumps(self.to_table(), ensure_ascii=False), encoding="utf-8")

    def in_mau(self, u: str, cung_bo: bool = False, k: int = 8) -> None:
        i, bo = vt[u], u.split(" - ")[0] + " - "
        print(f"\n{u} {ten_dieu[u][:60]} | n(u) = {int(self.n[i])}" + (" | chỉ Điều cùng bộ luật" if cung_bo else ""))
        vs = [v for v in np.flatnonzero(self.sup[i]) if not cung_bo or ten[v].startswith(bo)]
        for v in sorted(vs, key=lambda v: (-self.conf[i, v], v))[:k]:
            print(f"  {ten[v]:13} support {int(self.sup[i, v]):4}  confidence {self.conf[i, v]:.3f}  lift {self.lift[i, v]:6.2f}"
                  f"  {ten_dieu[ten[v]][:60]}")


def thong_ke(b: Bang) -> dict:
    ra = {"N": b.N, "so_dieu_xuat_hien": int((b.n > 0).sum()), "so_canh": int((b.sup > 0).sum())}
    for bo in BO:
        n = b.n[[i for i, m in enumerate(ten) if m.startswith(bo + " ")]]
        c = n[n > 0]
        ra[bo] = {"so_dieu_trong_kho": len(n), "xuat_hien": len(c), f"n_u>={b.n_u}": int((n >= b.n_u).sum()),
                  "phan_bo_n_u": {f"{x}-{y}": int(((n >= x) & (n <= y)).sum()) for x, y in
                                  ((1, 4), (5, 9), (10, 49), (50, 199), (200, 9999))},
                  "trung_vi_n_u": float(np.median(c)) if len(c) else 0}
    return ra


def xay_bang() -> tuple[dict[str, Bang], dict]:
    an, dem = doc_ban_an()
    bang = {l: Bang([r["tap"] for r in an if r["loai"] == l]) for l in TEN_LOAI} | {
        "chung": Bang([r["tap"] for r in an]), "nhan_dinh": Bang([r["tap_nhan_dinh"] for r in an])}
    ngoai = collections.Counter(m for r in an for m in r["tap"] if m not in vt)
    st = {"loc": dem, "dieu_ngoai_kho": dict(ngoai.most_common())} | {l: thong_ke(b) for l, b in bang.items()}
    for l, b in bang.items():
        b.ghi(OUT / ("cooc.json" if l == "chung" else f"cooc_{l}.json"))
    (OUT / "cooc_stats.json").write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    return bang, st


def in_bang_mau(bang: dict[str, Bang], st: dict) -> None:
    print(json.dumps(st, ensure_ascii=False, indent=1))
    for so in (318, 173, 134, 249):
        bang["hinh_su"].in_mau(f"BLHS - {so}")
    b = bang["dan_su"]
    for i in sorted((i for i, m in enumerate(ten) if m.startswith("BLDS ")), key=lambda i: -b.n[i])[:3]:
        b.in_mau(ten[i])
        b.in_mau(ten[i], cung_bo=True)


# ---------- 3. ghép vào hệ cơ sở ----------
LUOI = [(g, a) for g in (0, 0.5, 1) for a in (0.25, 0.5, 1, 2)]
CAU_HINH = {"neo_10": (10, 10), "neo_5": (5, 10), "sap_lai_toan_bo": (10, 0)}  # (số Điều neo, số Điều đầu giữ nguyên)
CAC_K = (10, 20, 50)
LAMBDA = (0.25, 0.5, 1)
NGUONG_LIFT = 1.5
THU_TUC = np.array([m.startswith(("BLTTHS ", "BLTTDS ")) for m in ten])
VONG_2 = {"A": (True, False, False), "B": (False, True, False), "B_lift": (False, True, True),  # (nhận định, chặn thủ tục, ngưỡng lift)
          "A+B": (True, True, False), "A+B_lift": (True, True, True),
          "B_co_dinh": (False, True, False), "A+B_co_dinh": (True, True, False)}
LUOI_CO_DINH = [(1, 1)]  # _co_dinh: giữ gamma, a mà vòng 1 đã chọn, chỉ dò lambda, để tách phần lợi của chặn khỏi phần do dò lại
CHOT = "A+B_co_dinh"  # hệ đã chốt; lambda cuối cùng dò trên cả tập đo, ghi ở khóa chot của cooc_metrics.json
MUC_TIEU = [f"BLHS - {x}" for x in (9, 12, 14, 19, 40)] + [f"BLDS - {x}" for x in (116, 117, 119, 149)]


def ghep(co_so: list, W: np.ndarray, neo: int, giu: int, a: float, cam=None, lift=None) -> list[str]:
    """50 Điều sau khi ghép. Điều có g > 0 ngoài 50 ứng viên được chèn với s' = 0, trừ Điều thuộc cam (mặt nạ) và,
    khi có lift, Điều không có cạnh nào từ Điều neo đạt NGUONG_LIFT."""
    idx = np.array([vt[m] for m, _ in co_so])
    s = np.array([x for _, x in co_so])
    s = (s - s.min()) / (np.ptp(s) or 1)
    g = s[:neo] @ W[idx[:neo]]
    f = np.where(g > 0, 0.0, -np.inf)
    if cam is not None:
        f[cam] = -np.inf
    if lift is not None:
        f[lift[idx[:neo]].max(0) < NGUONG_LIFT] = -np.inf
    f[idx] = s
    f += a * (g - g.min()) / (np.ptp(g) or 1)
    f[idx[:giu]] = -np.inf
    hang_cu = np.full(len(ten), 99)
    hang_cu[idx] = np.arange(len(idx))
    sau = np.lexsort((hang_cu, -f))[:len(idx) - giu]
    return [ten[i] for i in idx[:giu]] + [ten[i] for i in sau]


def do_thi_an_le() -> Bang:
    """Đồ thị của graph_anle: cùng nguồn và cùng bộ lọc (từ 2018, từ 2 Điều, n(u) >= 2). Chép phần dựng tập Điều vì
    graph_anle.__main__ chạy cả thí nghiệm khi import."""
    import pandas as pd
    luat = {"hình sự": "BLHS", "tố tụng hình sự": "BLTTHS", "dân sự": "BLDS", "tố tụng dân sự": "BLTTDS"}
    d = pd.read_parquet(GOC / "experiments" / "graph_anle" / "raw" / "documents.parquet", columns=["year", "citations_law"])
    an = []
    for cl in d[d["year"].fillna(0) >= 2018]["citations_law"]:
        t = set()
        for x in cl if cl is not None else []:
            bo = luat.get(str(x.get("law_name") or "").strip().lower().removeprefix("bộ luật "))
            m = f"{bo} - {re.sub(r'[^0-9a-z]', '', str(x.get('article') or '').lower())}"
            if m in vt:
                t.add(m)
        if len(t) >= 2:
            an.append(t)
    return Bang(an, n_u=2, n_uv=1)


# ---------- 4. chấm (cùng định nghĩa với baseline.py) ----------
def doc_nhan_di_kem() -> tuple[dict, dict]:
    """(id, mã Điều) -> dòng của dieu_di_kem.csv, cho Điều chung và Điều riêng."""
    chung, rieng = {}, {}
    for r in csv.DictReader((GOC / "benchmark" / "dieu_di_kem.csv").open(encoding="utf-8-sig")):
        if r["loai"] == "that":
            for cot, kho in (("dieu_chung", chung), ("dieu_rieng", rieng)):
                for so in re.findall(r"\w+", r[cot]):
                    kho.setdefault((r["id"], f"{r['bo_luat']} - {so}"), r)
    return chung, rieng


def cham_cau(ds: list[str], nhan: list[str]) -> np.ndarray:
    kq = cham(ds, nhan)
    return np.array([kq["mrr"], kq["precision@1"]] + [sum(n in ds[:k] for n in nhan) / len(nhan) for k in CAC_K])


TEN_COT = ["MRR", "P@1", "R@10", "R@20", "R@50"]


def recall_nhan(xep, cap: list) -> dict:
    """xep(id) -> 50 Điều. Recall tính trên nhãn."""
    h = [(xep(i).index(m) + 1 if m in xep(i) else 999) for i, m in cap]
    return {"so_nhan": len(cap)} | {f"R@{k}": round(sum(x <= k for x in h) / len(cap), 4) for k in CAC_K} | {
        "so_ngoai_top50": sum(x == 999 for x in h)}


def danh_gia(bang: dict[str, Bang]) -> None:
    rank = json.loads((OUT / "baseline_rank.json").read_text(encoding="utf-8"))
    co_so_kq = json.loads((OUT / "baseline_metrics.json").read_text(encoding="utf-8"))
    cau = doc_cau_hoi("thuc_te", set(ten))
    assert {q["id"] for q in cau} == set(rank)
    chung, rieng = doc_nhan_di_kem()
    id_do = sorted({i for i, _ in chung})
    random.Random(0).shuffle(id_do)
    nua = {i: int(n >= len(id_do) // 2) for n, i in enumerate(id_do)}  # id -> 0 / 1

    b = bang["chung"]
    trong_bang = {m for i, m in enumerate(ten) if m.startswith("BLHS ") and b.n[i] > 0}
    giao = len(trong_bang & {m for v in rank.values() for m, _ in v}) / len(trong_bang)
    print(f"Điều BLHS của bảng tra có trong ứng viên hệ cơ sở: {giao:.1%}")
    assert giao >= 0.9

    b2 = bang["nhan_dinh"]
    ten_he = {"an_le_cu_neo_10": (do_thi_an_le(), "neo_10")} | {k: (b, k) for k in CAU_HINH} | {k: (b, "neo_10") for k in VONG_2}
    print(f"đồ thị án lệ cũ: {ten_he['an_le_cu_neo_10'][0].N} văn bản, {int((ten_he['an_le_cu_neo_10'][0].n > 0).sum())} Điều")
    goc = {i: [m for m, _ in v] for i, v in rank.items()}
    # he -> [(danh sách khi chấm bằng tham số thứ nhất), (thứ hai)]; câu thuộc tập đo chỉ dùng tham số dò trên nửa kia
    he = {"co_so": [goc, goc]}
    ket = {"so_cau_do_di_kem": len(id_do), "muc_tieu_do": "recall Điều chung @20, hòa thì @50", "tham_so": {}, "luoi_ca_tap": {}}
    for k, (bg, ch) in ten_he.items():
        neo, giu = CAU_HINH[ch]
        co_nd, chan, co_lift = VONG_2.get(k, (False, False, False))
        W = {(g, l): bg.w(g) + (l * b2.w(g) if l else 0) for g in (0, 0.5, 1) for l in (LAMBDA if co_nd else (0,))}
        cam = THU_TUC if chan else None
        lift = (np.maximum(b.lift, b2.lift) if co_nd else b.lift) if co_lift else None
        cac_c = [(g, a, l) for l in (LAMBDA if co_nd else (0,)) for g, a in (LUOI_CO_DINH if k.endswith("_co_dinh") else LUOI)]
        chay = lambda c, i: ghep(rank[i], W[c[0], c[2]], neo, giu, c[1], cam, lift)
        luoi = {c: {i: chay(c, i) for i in id_do} for c in cac_c}
        diem = lambda c, ids: tuple(recall_nhan(luoi[c].get, [x for x in chung if x[0] in ids])[m] for m in ("R@20", "R@50"))
        chon = [max(cac_c, key=lambda c: diem(c, {i for i in id_do if nua[i] == n})) for n in (0, 1)]
        ket["tham_so"][k] = {f"do_nua_{n + 1}": {"gamma": c[0], "a": c[1]} | ({"lambda": c[2]} if co_nd else {})
                             for n, c in enumerate(chon)}
        ket["luoi_ca_tap"][k] = {f"gamma={c[0]}, a={c[1]}" + (f", lambda={c[2]}" if co_nd else ""):
                                 {bo: recall_nhan(luoi[c].get, [x for x in chung if x[1].startswith(bo + " ")])
                                  for bo in ("BLHS", "BLDS")} for c in cac_c}
        he[k] = [{i: chay(c, i) for i in rank} for c in chon]
        if k == CHOT:
            c = max(cac_c, key=lambda c: diem(c, set(id_do)))
            ket["chot"] = {"he": k, "gamma": c[0], "a": c[1], "lambda": c[2], "neo": neo, "giu": giu, "chan_thu_tuc": chan}
            print("cấu hình chốt:", ket["chot"], {x[2]: diem(x, set(id_do)) for x in cac_c})

    def lay(k):  # câu đo: tham số dò trên nửa kia
        return lambda i: he[k][1 - nua[i]][i]

    def diem_cau(k, q):  # câu ngoài tập đo: trung bình hai bộ tham số
        if q["id"] in nua:
            return cham_cau(lay(k)(q["id"]), q["nhan"])
        return (cham_cau(he[k][0][q["id"]], q["nhan"]) + cham_cau(he[k][1][q["id"]], q["nhan"])) / 2

    nhom_cau = {"toan_bo": cau, "tap_di_kem": [q for q in cau if q["id"] in nua]} | {
        f"cau_co_nhan_{bo}": [q for q in cau if any(n.startswith(bo + " ") for n in q["nhan"])] for bo in ("BLHS", "BLDS")}
    nhom_tt = {"cau_co_nhan_to_tung": [q for q in cau if any(n.startswith(("BLTTHS ", "BLTTDS ")) for n in q["nhan"])]}
    hang = lambda k, i, m: lay(k)(i).index(m) + 1 if m in lay(k)(i) else 999

    def so_voi(k, goc_so):
        """Nhãn vào thêm / rơi ra so với hệ goc_so, và khoảng tin cậy 95% của chênh lệch (bootstrap theo câu)."""
        ra = {}
        for bo in ("BLHS", "BLDS", "ca_hai"):
            cap = [x for x in chung if bo == "ca_hai" or x[1].startswith(bo + " ")]
            for K in (20, 50):
                d = collections.defaultdict(list)
                for i, m in cap:
                    d[i].append(int(hang(k, i, m) <= K) - int(hang(goc_so, i, m) <= K))
                tong, dem = np.array([sum(v) for v in d.values()]), np.array([len(v) for v in d.values()])
                mau = np.random.default_rng(0).integers(0, len(tong), (5000, len(tong)))
                lech = tong[mau].sum(1) / dem[mau].sum(1)
                ra[f"{bo}@{K}"] = {
                    "vao_them": sum(x > 0 for v in d.values() for x in v), "roi_ra": sum(x < 0 for v in d.values() for x in v),
                    "chenh": round(float(tong.sum() / dem.sum()), 4), "ktc95": np.round(np.percentile(lech, [2.5, 97.5]), 4).tolist()}
        for t, ds in nhom_cau.items():
            lech = np.array([diem_cau(k, q) - diem_cau(goc_so, q) for q in ds])
            mau = np.random.default_rng(0).integers(0, len(ds), (5000, len(ds)))
            for c in ("R@20", "R@50"):
                x = lech[:, TEN_COT.index(c)]
                ra[f"{t} {c}"] = {"chenh": round(float(x.mean()), 4),
                                  "ktc95": np.round(np.percentile(x[mau].mean(1), [2.5, 97.5]), 4).tolist()}
        return ra

    ket["he"], v2 = {}, {"he": {}}
    for k in he:
        r = {t: {"so_cau": len(ds)} | dict(zip(TEN_COT, np.round(np.mean([diem_cau(k, q) for q in ds], 0), 4).tolist()))
             for t, ds in nhom_cau.items()}
        for t, nh in (("dieu_chung", chung), ("dieu_rieng", rieng)):
            r[t] = {bo: recall_nhan(lay(k), [x for x in nh if bo == "ca_hai" or x[1].startswith(bo + " ")])
                    for bo in ("BLHS", "BLDS", "ca_hai")}
        r["so_voi_co_so"] = so_voi(k, "co_so")
        ket["he"][k] = r
        if k in VONG_2 or k in ("co_so", "neo_10"):
            v2["he"][k] = {t: {"so_cau": len(ds)} | dict(zip(TEN_COT, np.round(np.mean([diem_cau(k, q) for q in ds], 0), 4).tolist()))
                           for t, ds in nhom_tt.items()} | ({"so_voi_vong_1": so_voi(k, "neo_10")} if k in VONG_2 else {})
    # hàm chấm phải cho lại đúng số của hệ cơ sở
    for c in TEN_COT:
        assert abs(ket["he"]["co_so"]["toan_bo"][c] - co_so_kq["toan_bo"][c]) < 1e-3, c
    for bo in ("BLHS", "BLDS", "ca_hai"):
        for c in ("so_nhan", "R@10", "R@20", "R@50"):
            for t in ("dieu_chung", "dieu_rieng"):
                assert ket["he"]["co_so"][t][bo][c] == co_so_kq["dieu_di_kem"][bo][t][c], (bo, t, c)

    # ---------- phân tích nhãn còn lọt của cấu hình chính ----------
    rieng_cua = collections.defaultdict(set)
    for i, m in rieng:
        rieng_cua[i].add(m)

    def nguyen_nhan(i, m):
        vao = rieng_cua[i] & set(goc[i][:10])
        if not vao:
            return "khong_vao_top10"
        return "canh_yeu" if any(b.sup[vt[u], vt[m]] for u in vao) else "khong_co_canh"

    cu = {r["id"] + r["dieu_chung"]: r for r in csv.DictReader((OUT / "baseline_miss.csv").open(encoding="utf-8-sig"))}
    lot = []
    for (i, m), r in chung.items():
        h = hang("neo_10", i, m)
        if h > 20:
            lot.append({"id": i, "dieu_rieng": "; ".join(f"{r['bo_luat']} - {x}" for x in re.findall(r"\w+", r["dieu_rieng"])),
                        "dieu_chung": m, "vi_tri": h if h < 999 else ">50", "top3": "; ".join(goc[i][:3]),
                        "nguyen_nhan": nguyen_nhan(i, m)})
    with (OUT / "cooc_miss.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(lot[0]))
        w.writeheader()
        w.writerows(lot)
    dem_nn = collections.Counter((x["dieu_chung"].split(" - ")[0], x["nguyen_nhan"]) for x in lot)
    ket["nguyen_nhan"] = {bo: {n: dem_nn[bo, n] for n in ("khong_vao_top10", "khong_co_canh", "canh_yeu")} for bo in ("BLHS", "BLDS")}
    # vì sao không có cạnh, xét theo thứ tự: v quá hiếm, mọi Điều riêng trong neo quá hiếm, cặp hiếm
    ly_do = collections.Counter()
    for x in lot:
        if x["nguyen_nhan"] == "khong_co_canh":
            i, m = x["id"], x["dieu_chung"]
            u_du = any(b.n[vt[u]] >= b.n_u for u in rieng_cua[i] & set(goc[i][:10]))
            ly_do[m.split(" - ")[0], "n_v=0" if b.n[vt[m]] == 0 else f"n_v<{b.n_uv}" if b.n[vt[m]] < b.n_uv
                  else f"cap_duoi_{b.n_uv}" if u_du else f"n_u<{b.n_u}"] += 1
    ket["khong_co_canh_vi"] = {bo: {k: n for (b_, k), n in ly_do.most_common() if b_ == bo} for bo in ("BLHS", "BLDS")}
    # nhãn vốn ngoài 50 ứng viên: bao nhiêu có g > 0 để chèn được, bao nhiêu vào tới top 20 / top 50
    ket["nhan_vang_mat"] = {}
    for bo in ("BLHS", "BLDS"):
        cap = [(i, m) for i, m in chung if m.startswith(bo + " ") and m not in goc[i]]
        ket["nhan_vang_mat"][bo] = {
            "so_nhan": len(cap), "co_g_duong": sum(any(b.sup[vt[u], vt[m]] for u in goc[i][:10]) for i, m in cap),
            "vao_top20": sum(hang("neo_10", i, m) <= 20 for i, m in cap), "vao_top50": sum(hang("neo_10", i, m) <= 50 for i, m in cap)}
    tong = collections.Counter(m for _, m in chung)
    for t, ds in (("truoc", cu.values()), ("sau", lot)):
        ket[f"lot_nhieu_nhat_{t}"] = {bo: [[m, n, tong[m], int(b.n[vt[m]])] for m, n in collections.Counter(
            x["dieu_chung"] for x in ds if x["dieu_chung"].startswith(bo + " ")).most_common(10)] for bo in ("BLHS", "BLDS")}
    # độ phủ: nhãn chung có cạnh từ một Điều riêng của chính câu đó (bất kể hệ cơ sở có tìm ra Điều riêng hay không)
    ket["phu_nhan_chung"] = {}
    for bo in ("BLHS", "BLDS"):
        cap = [x for x in chung if x[1].startswith(bo + " ")]
        ket["phu_nhan_chung"][bo] = {
            "so_nhan": len(cap), "dieu_khong_xuat_hien": sum(int(b.n[vt[m]] == 0) for _, m in cap),
            f"n_v<{b.n_uv}": sum(int(b.n[vt[m]] < b.n_uv) for _, m in cap),
            "co_canh_tu_dieu_rieng": sum(any(b.sup[vt[u], vt[m]] for u in rieng_cua[i]) for i, m in cap),
            "co_canh_tu_neo_10": sum(any(b.sup[vt[u], vt[m]] for u in goc[i][:10]) for i, m in cap)}

    # ---------- vòng 2: cùng phân tích cho từng hệ ----------
    def lot_cua(k):
        co_nd, _, co_lift = VONG_2.get(k, (False, False, False))
        canh = (b.sup > 0) | (b2.sup > 0) if co_nd else b.sup > 0
        lift = np.maximum(b.lift, b2.lift) if co_nd else b.lift
        ds, vang = [], {}
        for (i, m), r in chung.items():
            h = hang(k, i, m)
            if h > 20:
                vao = [vt[u] for u in rieng_cua[i] & set(goc[i][:10])]
                ds.append({"id": i, "dieu_rieng": "; ".join(sorted(rieng_cua[i])), "dieu_chung": m, "vi_tri": h if h < 999 else ">50",
                           "top3": "; ".join(goc[i][:3]),
                           "nguyen_nhan": "khong_vao_top10" if not vao else "canh_yeu" if canh[vao, vt[m]].any() else "khong_co_canh"})
        for bo in ("BLHS", "BLDS"):
            cap = [(i, m) for i, m in chung if m.startswith(bo + " ") and m not in goc[i]]
            co = [x for x in cap if canh[[vt[u] for u in goc[x[0]][:10]], vt[x[1]]].any()]
            if co_lift:
                co = [x for x in co if lift[[vt[u] for u in goc[x[0]][:10]], vt[x[1]]].max() >= NGUONG_LIFT]
            vang[bo] = {"so_nhan": len(cap), "chen_duoc": len(co)} | {f"vao_top{K}": sum(hang(k, i, m) <= K for i, m in cap) for K in (20, 50)}
        nn = collections.Counter((x["dieu_chung"].split(" - ")[0], x["nguyen_nhan"]) for x in ds)
        # Điều tố tụng nằm trong top 20 / top 50 của tập đo, và bao nhiêu trong đó là chèn từ ngoài vào
        tt = {f"top{K}": round(sum(m.startswith("BLTT") for i in id_do for m in lay(k)(i)[:K]) / len(id_do), 2) for K in (20, 50)}
        return ds, {"nhan_lot_top20": len(ds), "nguyen_nhan": {bo: {n: nn[bo, n] for n in ("khong_vao_top10", "khong_co_canh", "canh_yeu")}
                                                               for bo in ("BLHS", "BLDS")},
                    "nhan_vang_mat": vang, "dieu_to_tung_moi_cau": tt,
                    "lot_nhieu_nhat": {bo: [[m, n, tong[m], int(b.n[vt[m]]), int(b2.n[vt[m]])] for m, n in collections.Counter(
                        x["dieu_chung"] for x in ds if x["dieu_chung"].startswith(bo + " ")).most_common(10)] for bo in ("BLHS", "BLDS")},
                    "lot_nhieu_nhat_ca_hai": [[m, n, tong[m]] for m, n in collections.Counter(x["dieu_chung"] for x in ds).most_common(10)]}

    for k in v2["he"]:
        ds, pt = lot_cua(k)
        v2["he"][k] |= pt
        if k == "neo_10":  # phải trùng phân tích vòng 1
            assert pt["nguyen_nhan"] == ket["nguyen_nhan"]
        if k == CHOT:
            with (OUT / "cooc_miss_v2.csv").open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(ds[0]))
                w.writeheader()
                w.writerows(ds)
    v2["dieu_muc_tieu"] = {m: {"so_nhan": tong[m], "n_quyet_dinh": int(b.n[vt[m]]), "n_nhan_dinh": int(b2.n[vt[m]]),
                               "canh_vao_quyet_dinh": int((b.sup[:, vt[m]] > 0).sum()), "canh_vao_nhan_dinh": int((b2.sup[:, vt[m]] > 0).sum()),
                               "vao_top20": {k: sum(hang(k, i, x) <= 20 for i, x in chung if x == m) for k in v2["he"]},
                               "vao_top50": {k: sum(hang(k, i, x) <= 50 for i, x in chung if x == m) for k in v2["he"]}} for m in MUC_TIEU}
    ket["vong_2"] = v2
    (OUT / "cooc_metrics.json").write_text(json.dumps(ket, ensure_ascii=False, indent=1), encoding="utf-8")
    in_ket(ket)


def in_ket(ket: dict) -> None:
    print("tham số:", json.dumps(ket["tham_so"]))
    for t in ("toan_bo", "cau_co_nhan_BLHS", "cau_co_nhan_BLDS", "tap_di_kem"):
        print(f"\n{t} ({ket['he']['co_so'][t]['so_cau']} câu)")
        for k, r in ket["he"].items():
            print(f"  {k:18}" + "  ".join(f"{c} {r[t][c]:.4f}" for c in TEN_COT))
    for t in ("dieu_chung", "dieu_rieng"):
        for bo in ("BLHS", "BLDS", "ca_hai"):
            print(f"\n{t} {bo}")
            for k, r in ket["he"].items():
                print(f"  {k:18}{r[t][bo]}", *([r["so_voi_co_so"][f"{bo}@{K}"] for K in (20, 50)] if t == "dieu_chung" else []))
    for k in ("nguyen_nhan", "khong_co_canh_vi", "nhan_vang_mat", "phu_nhan_chung", "lot_nhieu_nhat_truoc", "lot_nhieu_nhat_sau"):
        print(f"\n{k}: {json.dumps(ket[k], ensure_ascii=False)}")
    g, m = ket["he"]["co_so"]["toan_bo"], ket["he"]["neo_10"]["toan_bo"]
    print("\n===== vòng 2 =====")
    for k, r in ket["vong_2"]["he"].items():
        print(f"\n{k}", *(f"\n  {t}: {json.dumps(x, ensure_ascii=False)}" for t, x in r.items()))
    for ma, x in ket["vong_2"]["dieu_muc_tieu"].items():
        print(ma, json.dumps(x, ensure_ascii=False))
    print("\nkiểm không giảm quá 0,005 (neo_10):", {c: round(m[c] - g[c], 4) for c in ("MRR", "P@1")})


if __name__ == "__main__":
    bang, st = xay_bang()
    in_bang_mau(bang, st)
    danh_gia(bang)
