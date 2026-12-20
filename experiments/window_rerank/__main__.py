"""Haiku chấm lại 50 Điều ứng viên theo ba cửa sổ không chồng nhau, rồi cộng thưởng vào điểm ứng viên.

Ứng viên: điểm = nền + 1,3 · tách ý + 0,7 · kn_hyb + 0,3 · kn_bm + 0,3 · hyde_bm + 0,1 · ten_bm (các tín hiệu
của fusion_all/signals.py và query_decompose/signals.py, không gọi LLM); lấy 50 Điều đầu mỗi câu.
Cửa sổ: G1 = hạng 1-20, G2 = 21-35, G3 = 36-50, mỗi cửa sổ một lần gọi Haiku, gọi song song. Haiku nhận câu hỏi,
các vấn đề pháp lý đã tách (query_decompose), và các Điều của cửa sổ (tên bộ luật, tên Điều, nội dung cắt còn SO_TU
âm tiết), không có số Điều, không có hạng, xáo trộn theo hạt giống cố định của từng câu, đánh số 1..n.
Haiku trả {"chon": [{"so", "muc", "tinh_tiet"}]}: muc 2 = Điều dùng trực tiếp để trả lời, muc 1 = có thể cần;
danh sách rỗng là hợp lệ; mục không nêu tình tiết khớp thì bỏ.
Gộp: final = s + b2 · [muc 2] + b1 · [muc 1], s = điểm ứng viên min-max về [0, 1] trên 50 Điều; Điều muc 2 của G1
luôn đứng trên Điều muc 2 của G2/G3; tối đa M Điều của G2 ∪ G3 vào top 10, phần dư xếp ngay sau hạng 10.
Chọn (b1, b2, M) theo MRR (hòa thì tham số nhỏ hơn); báo thêm cấu hình tốt nhất theo recall@10.
Chạy thử SO_THU câu trước, ước tính cho tập con; vượt TRAN thì dừng. Chỉ bộ câu hỏi thật, không chia dev/test.
Tập con: SO_CAU_CON câu cách đều (bội số 5 trong thứ tự benchmark), gồm cả SO_THU câu chạy thử; mọi chỉ số, kể cả
dòng ứng viên, chấm trên tập con này. Ghi data/sweep.csv, data/summary.json.
"""
import csv
import itertools
import json
import random

import numpy as np

from experiments.evaluate import doc_chunks, doc_cau_hoi, ma_dieu
from experiments.fusion_all import signals as S
from experiments.query_decompose import signals as QD
from experiments.window_rerank import llm_call

DATA = llm_call.DATA
DATA.mkdir(exist_ok=True)
TRAN, SO_THU, SO_CAU_CON = 0.60, 20, 200  # USD
TEN = "cua_so"
TOI_DA = 800
SO_TU = 150  # như proposed/step3_rerank.py
TEN_BO = {"BLHS": "Bộ luật Hình sự", "BLTTHS": "Bộ luật Tố tụng hình sự", "BLDS": "Bộ luật Dân sự",
          "BLTTDS": "Bộ luật Tố tụng dân sự"}
NHOM = {"G1": (0, 20), "G2": (20, 35), "G3": (35, 50)}
TRONG_SO = {"tach_y": 1.3, "kn_hyb": 0.7, "kn_bm": 0.3, "hyde_bm": 0.3, "ten_bm": 0.1}
CAC_B = [round(i * 0.1, 1) for i in range(16)]
CAC_M = [0, 1, 2, 3]
CHI_SO = ["precision@1", "precision@3", "precision@5", "recall@5", "recall@10", "recall@20", "recall@30",
          "recall@50", "mrr"]

HE_THONG = """Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật, các vấn đề pháp lý đã tách từ câu hỏi
(chỉ để gợi ý cần tìm gì, có thể thiếu hoặc sai) và một danh sách Điều luật được đánh số, thuộc Bộ luật Hình sự,
Bộ luật Tố tụng hình sự, Bộ luật Dân sự hoặc Bộ luật Tố tụng dân sự 2015.
Chỉ chọn những Điều mà câu trả lời đúng cho câu hỏi phải viện dẫn:
  muc 2: Điều dùng trực tiếp để trả lời câu hỏi;
  muc 1: Điều có thể cần (ví dụ quy định chung đi kèm Điều chính).
Bỏ mọi Điều không liên quan. Với mỗi Điều chọn, ghi "tinh_tiet": tình tiết cụ thể trong câu hỏi khớp với Điều đó
(tối đa 10 từ); không chỉ ra được tình tiết khớp thì không chọn. Danh sách có thể không có Điều nào phù hợp: khi đó
trả danh sách rỗng.
Chỉ trả về đúng một đối tượng JSON {"chon": [{"so": n, "muc": 2, "tinh_tiet": "..."}]}.
Không giải thích, không viết gì trước hay sau JSON, không dùng ```."""

chunks = doc_chunks()
cau = doc_cau_hoi("thuc_te", {ma_dieu(c) for c in chunks})
ten = S.dieu()
assert ten == QD.dieu()

van_ban_dieu = {}  # như query_rewrite/__main__.py
for c in chunks:
    m = ma_dieu(c)
    if m not in van_ban_dieu:
        van_ban_dieu[m] = [c["ten_dieu"]] + ([c["cau_dan"]] if c["cau_dan"] else [])
    van_ban_dieu[m].append(c["noi_dung"])
van_ban_dieu = {m: " ".join(v) for m, v in van_ban_dieu.items()}

# ---------- ứng viên ----------
th = {"tach_y": QD.tin_hieu(cau, "max", 0.0), "kn_hyb": S.kn_hyb(cau), "kn_bm": S.kn_bm(cau),
      "hyde_bm": S.hyde_bm(cau), "ten_bm": S.ten_bm(cau)}
diem = S.nen(cau).astype(np.float64)
for k, w in TRONG_SO.items():
    diem += w * th[k]
kq_ca_bo = S.danh_gia(diem, cau)
print("ứng viên, cả bộ:", kq_ca_bo)

top = np.argpartition(-diem, 50, axis=1)[:, :50]  # cùng thứ tự với S.danh_gia
top = np.take_along_axis(top, np.lexsort((top, -np.take_along_axis(diem, top, 1)), axis=1), 1)
ung_vien = {q["id"]: [ten[j] for j in t] for q, t in zip(cau, top)}
s01 = {}
for q, t, d in zip(cau, top, diem):
    x = d[t]
    s01[q["id"]] = (x - x.min()) / (x.max() - x.min() if x.max() > x.min() else 1)

# ---------- tập con ----------
buoc = max(1, len(cau) // SO_THU)
chay_thu = set(range(len(cau))[::buoc][:SO_THU])
khac = [i for i in range(0, len(cau), 5) if i not in chay_thu]
chon_i = sorted(chay_thu | {khac[round(x)] for x in np.linspace(0, len(khac) - 1, SO_CAU_CON - len(chay_thu))})
assert len(chon_i) == SO_CAU_CON
kq_ung_vien = S.danh_gia(diem[chon_i], [cau[i] for i in chon_i])
cau_thu = [cau[i] for i in sorted(chay_thu)]
cau = [cau[i] for i in chon_i]
print(f"ứng viên, tập con {len(cau)} câu:", kq_ung_vien)

# ---------- đề bài ----------
vd = QD.van_de(cau)


def de_bai(q: dict, g: str) -> tuple[str, list[str]]:
    """Nội dung gửi Haiku và thứ tự Điều đã xáo (vị trí i ứng với số i + 1)."""
    a, b = NHOM[g]
    ds = ung_vien[q["id"]][a:b]
    random.Random(f"{q['id']}|{g}").shuffle(ds)
    dong = [f"[{i}] {TEN_BO[m.split(' - ')[0]]} - {' '.join(van_ban_dieu[m].split()[:SO_TU])}"
            for i, m in enumerate(ds, 1)]
    van = vd[q["id"]]
    goi_y = "\n".join(f"- {t}" + (f" ({b_})" if b_ else "") for t, b_ in van) or "- (không có)"
    return (f"Câu hỏi: {q['cau_hoi']}\n\nCác vấn đề pháp lý đã tách:\n{goi_y}\n\nCác Điều luật:\n"
            + "\n".join(dong)), ds


viec, thu_tu = {}, {}
for q in cau:
    for g in NHOM:
        noi_dung, ds = de_bai(q, g)
        viec[f"{q['id']}#{g}"] = (HE_THONG, noi_dung)
        thu_tu[f"{q['id']}#{g}"] = ds

# ---------- gọi LLM có trần ----------
thu = {f"{q['id']}#{g}" for q in cau_thu for g in NHOM}
llm_call.chay_nhieu(TEN, {k: v for k, v in viec.items() if k in thu}, TOI_DA)
uoc = llm_call.du_kien(TEN, len(viec))
print(f"  ước tính cho tập con {len(cau)} câu ({len(viec)} lần gọi): {uoc:.4f} USD (trần {TRAN})")
if uoc > TRAN:
    raise SystemExit("vượt trần, dừng")
tra = llm_call.chay_nhieu(TEN, viec, TOI_DA)


def lam_sach(k: str) -> dict[str, int] | None:
    """Câu trả lời -> {Điều: muc}; None nếu thiếu câu trả lời hoặc sai dạng."""
    kq = tra.get(k)
    ds = kq.get("chon") if isinstance(kq, dict) else None
    if not isinstance(ds, list):
        return None
    ra = {}
    for x in ds:
        if not isinstance(x, dict):
            continue
        so, muc, tt = x.get("so"), x.get("muc"), x.get("tinh_tiet")
        if isinstance(so, bool) or not isinstance(so, int) or not 1 <= so <= len(thu_tu[k]):
            continue
        if muc not in (1, 2) or isinstance(muc, bool) or not isinstance(tt, str) or not tt.strip():
            continue
        m = thu_tu[k][so - 1]
        ra[m] = max(ra.get(m, 0), muc)
    return ra


chon = {k: lam_sach(k) for k in viec}
hong = {g: sum(chon[f"{q['id']}#{g}"] is None for q in cau) for g in NHOM}
rong = {g: round(sum(chon[f"{q['id']}#{g}"] == {} for q in cau) / len(cau), 4) for g in NHOM}
so_chon = {g: {m: sum(v == m for q in cau for v in (chon[f"{q['id']}#{g}"] or {}).values()) for m in (1, 2)}
           for g in NHOM}
dai = [len(str(x.get("tinh_tiet", "")).split()) for k in viec if isinstance(tra.get(k), dict)
       for x in tra[k].get("chon") or [] if isinstance(x, dict)]
qua_10_tu = {"so_muc": len(dai), "qua_10_tu": sum(n > 10 for n in dai)}
print("hỏng:", hong, "rỗng:", rong, "số chọn:", so_chon, "tình tiết:", qua_10_tu)


# ---------- gộp và chấm ----------
def xep(q: dict, nhom: tuple[str, ...], b1: float, b2: float, m_toi_da: int | None) -> list[str]:
    uv = ung_vien[q["id"]]
    muc = {}
    for g in nhom:
        muc.update(chon[f"{q['id']}#{g}"] or {})
    s = s01[q["id"]]
    f = [s[i] + (b2 if muc.get(m) == 2 else b1 if muc.get(m) == 1 else 0.0) for i, m in enumerate(uv)]
    thu = sorted(range(50), key=lambda i: (-f[i], i))
    # Điều muc 2 của G1 luôn trên Điều muc 2 của G2/G3: xếp lại trong các vị trí muc 2
    vt2 = [p for p, i in enumerate(thu) if muc.get(uv[i]) == 2]
    hai = [thu[p] for p in vt2]
    hai = [i for i in hai if i < 20] + [i for i in hai if i >= 20]
    for p, i in zip(vt2, hai):
        thu[p] = i
    if m_toi_da is not None:  # trần số Điều của G2 ∪ G3 trong top 10
        dau, hoan, sau, dem = [], [], [], 0
        for i in thu:
            if len(dau) >= 10:
                sau.append(i)
            elif i >= 20 and dem >= m_toi_da:
                hoan.append(i)
            else:
                dem += i >= 20
                dau.append(i)
        thu = dau + hoan + sau
    return [uv[i] for i in thu]


def cham(ds_cau: dict[str, list[str]]) -> dict:
    tong = dict.fromkeys(CHI_SO, 0.0)
    for q in cau:
        ds = ds_cau[q["id"]]
        hang = [ds.index(n) + 1 for n in q["nhan"] if n in ds]
        for k in (1, 3, 5):
            tong[f"precision@{k}"] += sum(h <= k for h in hang) / k
        for k in (5, 10, 20, 30, 50):
            tong[f"recall@{k}"] += sum(h <= k for h in hang) / len(q["nhan"])
        tong["mrr"] += 1 / min(hang) if hang else 0.0
    return {c: round(v / len(cau), 4) for c, v in tong.items()}


def thang_giang(ds_cau: dict[str, list[str]]) -> dict:
    """Điều từ hạng 21-50 vào top 10 (bao nhiêu là nhãn), nhãn đang ở top 10 bị đẩy ra."""
    len_, dung, roi = 0, 0, 0
    for q in cau:
        uv, ds = ung_vien[q["id"]], ds_cau[q["id"]]
        moi = [m for m in ds[:10] if m in uv[20:]]
        len_ += len(moi)
        dung += sum(m in q["nhan"] for m in moi)
        roi += sum(n in uv[:10] and n not in ds[:10] for n in q["nhan"])
    return {"thang_hang_21_50": len_, "thang_la_nhan": dung,
            "do_chinh_xac_thang": round(dung / len_, 4) if len_ else None, "nhan_roi_khoi_top10": roi}


kq_goc = cham(ung_vien)
assert all(abs(kq_goc[c] - kq_ung_vien[c]) < 1e-4 for c in CHI_SO), (kq_goc, kq_ung_vien)

dong = [{"cach": "ung_vien", "b1": "", "b2": "", "M": ""} | kq_goc]
for b1, b2 in itertools.product(CAC_B, CAC_B):
    dong.append({"cach": "G1", "b1": b1, "b2": b2, "M": ""}
                | cham({q["id"]: xep(q, ("G1",), b1, b2, None) for q in cau}))
    for m in CAC_M:
        dong.append({"cach": "G1+G2+G3", "b1": b1, "b2": b2, "M": m}
                    | cham({q["id"]: xep(q, tuple(NHOM), b1, b2, m) for q in cau}))
with (DATA / "sweep.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dong[0]))
    w.writeheader()
    w.writerows(dong)


def tot_nhat(cach: str, theo: str) -> dict:
    ds = [d for d in dong if d["cach"] == cach]
    return max(ds, key=lambda d: (d[theo], d["mrr"], -d["b1"], -d["b2"], -(d["M"] or 0)))


ket = {}
for cach, nhom in (("G1", ("G1",)), ("G1+G2+G3", tuple(NHOM))):
    for theo in ("mrr", "recall@10"):
        d = tot_nhat(cach, theo)
        ds = {q["id"]: xep(q, nhom, d["b1"], d["b2"], d["M"] if d["M"] != "" else None) for q in cau}
        ket[f"{cach}|{theo}"] = d | thang_giang(ds)
        print(cach, "theo", theo, ket[f"{cach}|{theo}"])

dung = json.loads((DATA / "usage.json").read_text(encoding="utf-8"))
(DATA / "summary.json").write_text(json.dumps({
    "tap_con": f"tập con {len(cau)} câu cách đều của bộ thật (không phải cả bộ)", "so_cau": len(cau),
    "id_cau": [q["id"] for q in cau], "ung_vien_ca_bo": kq_ca_bo, "trong_so_ung_vien": TRONG_SO, "nhom": NHOM, "so_tu": SO_TU,
    "ung_vien": kq_goc, "tot_nhat": ket,
    "ti_le_tra_rong": rong, "tinh_tiet": qua_10_tu, "so_loi_hoac_thieu": hong, "so_dieu_chon": so_chon,
    "chi_phi_usd": round(sum(t["usd"] for t in dung.values()), 4), "usage": dung,
}, ensure_ascii=False, indent=1), encoding="utf-8")
