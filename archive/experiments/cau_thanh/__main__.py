"""Truy xuất theo cấu thành pháp lý (thử trên BLHS).

Phiếu Điều: bản Opus phân xử (phan_xu/ket_qua) nếu có, còn lại bản Sonnet. Phiếu câu hỏi: Sonnet.
Điểm cấu thành của (câu, Điều) = trung bình có trọng số cos(embedding vn_law) theo từng trường mà cả hai
phiếu đều có, cộng γ nếu con số trong câu hỏi rơi đúng khoảng định lượng của một khung trong Điều.

Đánh giá công bằng: chỉ xếp hạng trong 409 Điều BLHS và chỉ tính nhãn BLHS (bỏ lợi thế "đã biết câu thuộc
BLHS" cho cả nền lẫn cấu thành). Trọng số dò bằng 2 nửa chéo (dò nửa này, chấm nửa kia) để khỏi đẹp giả.
"""
import itertools, json, pathlib, re
import numpy as np
from experiments.evaluate import doc_chunks, doc_cau_hoi, ma_dieu
from experiments.fusion_all import signals as S
from experiments.query_decompose import signals as QD
from experiments.level4_embedding.embedding import ma_hoa

D = pathlib.Path(__file__).parent
OUT = D / "data"; OUT.mkdir(exist_ok=True)
TRONG_SO_NEN = {"tach_y": 1.3, "kn_hyb": 0.7, "kn_bm": 0.3, "hyde_bm": 0.3, "ten_bm": 0.1}
TRUONG = ["hanh_vi", "khach_the", "hau_qua", "chu_the", "tinh_tiet", "xu_ly", "dan"]


def doc_jsonl(thu_muc, khoa):
    out = {}
    for f in sorted(thu_muc.glob("lo_*.jsonl")):
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip():
                try:
                    j = json.loads(l); out[j[khoa]] = j
                except Exception:
                    pass
    return out


def chu(*xs):
    out = []
    for x in xs:
        if x is None: continue
        if isinstance(x, list): out += [str(v) for v in x if v]
        elif str(x).strip() and str(x).lower() != "null": out.append(str(x))
    return "; ".join(out)


def truong_dieu(j):
    khung = j.get("cac_khung") or []
    return {"hanh_vi": chu(j.get("ten"), j.get("hanh_vi"), j.get("doi_tuong_tac_dong")),
            "khach_the": chu(j.get("khach_the")), "hau_qua": chu(j.get("hau_qua")),
            "chu_the": chu(j.get("chu_the"), j.get("ap_dung_cho")),
            "tinh_tiet": chu(j.get("dieu_kien_khac"), *[k.get("tinh_tiet") for k in khung]),
            "xu_ly": chu(j.get("van_de_xu_ly"), j.get("dieu_kien"), j.get("he_qua_phap_ly")),
            "dan": chu(j.get("cach_nguoi_dan_noi"))}


def truong_cau(j):
    return {"hanh_vi": chu(j.get("hanh_vi"), j.get("doi_tuong_tac_dong"), j.get("muc_dich_dong_co")),
            "khach_the": chu(j.get("khach_the")), "hau_qua": chu(j.get("hau_qua")),
            "chu_the": chu(j.get("chu_the")), "tinh_tiet": chu(j.get("tinh_tiet")),
            "xu_ly": chu(j.get("van_de_xu_ly")), "dan": chu(j.get("cach_nguoi_dan_noi"))}


def so(x):
    try: return float(x)
    except Exception: return None


def khop_so(q, j):
    """1 nếu có con số trong câu hỏi rơi đúng khoảng [tu, den] cùng đại lượng của một khung."""
    for a in q.get("dinh_luong") or []:
        v = so(a.get("gia_tri"))
        if v is None: continue
        for k in j.get("cac_khung") or []:
            for b in k.get("dinh_luong") or []:
                if b.get("dai_luong") != a.get("dai_luong") or a.get("dai_luong") in (None, "khac"): continue
                tu, den = so(b.get("tu")), so(b.get("den"))
                if (tu is None or v >= tu) and (den is None or v <= den) and (tu is not None or den is not None):
                    return 1.0
    return 0.0


def chi_so(diem, nhan):
    """diem: n×m (m = Điều BLHS), nhan: list tập chỉ số cột đúng."""
    thu_tu = np.argsort(-diem, axis=1, kind="stable")
    kq = {k: [] for k in ["P@1", "R@5", "R@10", "R@20", "R@50", "MRR", "R@10_chung"]}
    for t, nh, ch in zip(thu_tu, nhan, NHAN_CHUNG):
        hang = {c: i for i, c in enumerate(t[:50])}
        kq["P@1"].append(float(t[0] in nh))
        for k in (5, 10, 20, 50):
            kq[f"R@{k}"].append(len([c for c in nh if hang.get(c, 99) < k]) / len(nh))
        r = [hang[c] for c in nh if c in hang]
        kq["MRR"].append(1 / (min(r) + 1) if r else 0.0)
        if ch: kq["R@10_chung"].append(len([c for c in ch if hang.get(c, 99) < 10]) / len(ch))
    return {k: round(float(np.mean(v)), 4) for k, v in kq.items() if v}


# ---------- dữ liệu ----------
phieu = doc_jsonl(D / "ket_qua" / "sonnet", "dieu")
px = doc_jsonl(D / "phan_xu" / "ket_qua", "dieu")
phieu.update(px)
pq = doc_jsonl(D / "ket_qua_cau_hoi" / "sonnet", "id")

chunks = doc_chunks()
cau_all = doc_cau_hoi("thuc_te", {ma_dieu(c) for c in chunks})
ten = S.dieu(); assert ten == QD.dieu()
cot_hs = [i for i, t in enumerate(ten) if t.startswith("BLHS - ")]
ma_cot = {ten[i]: j for j, i in enumerate(cot_hs)}               # "BLHS - 134" -> cột trong ma trận BLHS
dieu_id = [f"BLHS_D{ten[i].split(' - ')[1]}" for i in cot_hs]
hang_cau = [i for i, q in enumerate(cau_all) if q["id"] in pq and any(n.startswith("BLHS - ") for n in q["nhan"])]
cau = [cau_all[i] for i in hang_cau]
NHAN = [{ma_cot[n] for n in q["nhan"] if n in ma_cot} for q in cau]
NHAN_CHUNG = [{c for c in nh if int(re.sub(r"\D", "", dieu_id[c]) or 999) <= 89} for nh in NHAN]
print(f"{len(cau)} câu BLHS, {len(dieu_id)} Điều BLHS, phiếu Điều: {len(phieu)} (Opus phân xử {len(px)})")

# ---------- nền (bậc thang trước reranking) ----------
th = {"tach_y": QD.tin_hieu(cau_all, "max", 0.0), "kn_hyb": S.kn_hyb(cau_all), "kn_bm": S.kn_bm(cau_all),
      "hyde_bm": S.hyde_bm(cau_all), "ten_bm": S.ten_bm(cau_all)}
nen = S.nen(cau_all).astype(np.float64)
for k, w in TRONG_SO_NEN.items():
    nen += w * th[k]
nen = nen[np.ix_(hang_cau, cot_hs)]
nen = (nen - nen.min(1, keepdims=True)) / np.ptp(nen, 1, keepdims=True).clip(1e-9)

# ---------- cấu thành ----------
TD = [truong_dieu(phieu.get(d, {})) for d in dieu_id]
TQ = [truong_cau(pq[q["id"]]) for q in cau]
COS, CO = {}, {}
for t in TRUONG:
    vd = [x[t] for x in TD]; vq = [x[t] for x in TQ]
    ed = ma_hoa("vn_law", [v or "-" for v in vd], f"cau_thanh_dieu_{t}")
    eq = ma_hoa("vn_law", [v or "-" for v in vq], f"cau_thanh_cau_{t}")
    COS[t] = eq @ ed.T
    CO[t] = np.outer([bool(v) for v in vq], [bool(v) for v in vd]).astype(np.float64)
SO = np.array([[khop_so(pq[q["id"]], phieu.get(d, {})) for d in dieu_id] for q in cau])
print("câu có khớp định lượng với ít nhất 1 Điều:", int((SO.sum(1) > 0).sum()))


def cau_thanh(w, g):
    tu = sum(w[t] * COS[t] * CO[t] for t in TRUONG)
    mau = sum(w[t] * CO[t] for t in TRUONG)
    x = np.where(mau > 0, tu / np.maximum(mau, 1e-9), 0.0) + g * SO
    return (x - x.min(1, keepdims=True)) / np.ptp(x, 1, keepdims=True).clip(1e-9)


def do(idx, w, g, a):
    d = nen[idx] + a * cau_thanh(w, g)[idx] if a is not None else cau_thanh(w, g)[idx]
    global NHAN_CHUNG
    luu = NHAN_CHUNG
    NHAN_CHUNG = [luu[i] for i in idx]
    kq = chi_so(d, [NHAN[i] for i in idx])
    NHAN_CHUNG = luu
    return kq


def do_tim(idx, a_co):
    w = {t: 1.0 for t in TRUONG}; g, a = 0.5, (0.5 if a_co else None)
    tot = do(idx, w, g, a)["MRR"]
    for _ in range(3):
        for t in TRUONG + ["g"] + (["a"] if a_co else []):
            for v in [0, 0.25, 0.5, 1, 1.5, 2, 3]:
                w2, g2, a2 = dict(w), g, a
                if t == "g": g2 = v
                elif t == "a": a2 = v
                else: w2[t] = v
                m = do(idx, w2, g2, a2)["MRR"]
                if m > tot + 1e-6: tot, w, g, a = m, w2, g2, a2
    return w, g, a


tat = np.arange(len(cau)); chan, le = tat[tat % 2 == 0], tat[tat % 2 == 1]
bang = {"nen (bậc thang trước reranking)": chi_so(nen, NHAN)}
for ten_dong, a_co in [("cấu thành riêng", False), ("nền + cấu thành", True)]:
    kq_cheo = []
    for dt, ch in [(chan, le), (le, chan)]:
        w, g, a = do_tim(dt, a_co)
        kq_cheo.append((len(ch), do(ch, w, g, a), {"w": w, "g": g, "a": a}))
    bang[ten_dong + " (dò chéo)"] = {k: round(sum(n * r[k] for n, r, _ in kq_cheo) / len(cau), 4)
                                     for k in kq_cheo[0][1]}
    w, g, a = do_tim(tat, a_co)
    bang[ten_dong + " (dò cả bộ)"] = do(tat, w, g, a)
    bang[ten_dong + " — trọng số cả bộ"] = {"w": w, "g": g, "a": a}
for k, v in bang.items():
    print(f"{k:42} {v}")
(OUT / "ket_qua.json").write_text(json.dumps({"so_cau": len(cau), "phan_xu": len(px), "bang": bang},
                                             ensure_ascii=False, indent=1), encoding="utf-8")
