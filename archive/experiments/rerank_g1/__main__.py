"""Haiku chấm lại 20 Điều ứng viên đầu (G1 của window_rerank) trên cả 1114 câu thật, rồi cộng thưởng vào điểm.

Ứng viên, đề bài, hạt giống xáo trộn và câu lệnh hệ thống giống hệt experiments/window_rerank (nhóm G1) để dùng lại
các câu trả lời đã có (data/g1.json chép từ window_rerank/data/cua_so.json; khóa gồm mã băm đề bài).
Gộp: final = s + b2 · [muc 2] + b1 · [muc 1], s = điểm ứng viên min-max về [0, 1] trên 50 Điều.
Báo (a) trọng số cố định từ lượt 200 câu (b1 0,3, b2 0,6) và (b) b1, b2 ∈ {0..1,5} chọn lại theo MRR trên cả bộ.
Chạy thử SO_THU câu chưa có trong cache, ước tính theo token thật; tổng dự kiến vượt TRAN thì dừng.
Ghi data/sweep.csv, data/summary.json, data/usage.json.
"""
import csv
import itertools
import json
import random

import numpy as np

from experiments.evaluate import doc_chunks, doc_cau_hoi, ma_dieu
from experiments.fusion_all import signals as S
from experiments.query_decompose import signals as QD
from experiments.rerank_g1 import llm_call

DATA = llm_call.DATA
TRAN, SO_THU = 1.00, 20  # USD cho cả việc này
TEN = "g1"
TOI_DA = 800
SO_TU = 150
TEN_BO = {"BLHS": "Bộ luật Hình sự", "BLTTHS": "Bộ luật Tố tụng hình sự", "BLDS": "Bộ luật Dân sự",
          "BLTTDS": "Bộ luật Tố tụng dân sự"}
TRONG_SO = {"tach_y": 1.3, "kn_hyb": 0.7, "kn_bm": 0.3, "hyde_bm": 0.3, "ten_bm": 0.1}
CAC_B = [round(i * 0.1, 1) for i in range(16)]
B_CO_DINH = (0.3, 0.6)
CHI_SO = ["precision@1", "precision@3", "precision@5", "recall@3", "recall@5", "recall@10", "recall@20",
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

van_ban_dieu = {}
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
print(f"ứng viên, {len(cau)} câu:", kq_ca_bo)

top = np.argpartition(-diem, 50, axis=1)[:, :50]
top = np.take_along_axis(top, np.lexsort((top, -np.take_along_axis(diem, top, 1)), axis=1), 1)
ung_vien = {q["id"]: [ten[j] for j in t] for q, t in zip(cau, top)}
s01 = {}
for q, t, d in zip(cau, top, diem):
    x = d[t]
    s01[q["id"]] = (x - x.min()) / (x.max() - x.min() if x.max() > x.min() else 1)

# ---------- đề bài (giống window_rerank, nhóm G1) ----------
vd = QD.van_de(cau)


def de_bai(q: dict) -> tuple[str, list[str]]:
    ds = ung_vien[q["id"]][0:20]
    random.Random(f"{q['id']}|G1").shuffle(ds)
    dong = [f"[{i}] {TEN_BO[m.split(' - ')[0]]} - {' '.join(van_ban_dieu[m].split()[:SO_TU])}"
            for i, m in enumerate(ds, 1)]
    van = vd[q["id"]]
    goi_y = "\n".join(f"- {t}" + (f" ({b_})" if b_ else "") for t, b_ in van) or "- (không có)"
    return (f"Câu hỏi: {q['cau_hoi']}\n\nCác vấn đề pháp lý đã tách:\n{goi_y}\n\nCác Điều luật:\n"
            + "\n".join(dong)), ds


viec, thu_tu = {}, {}
for q in cau:
    noi_dung, ds = de_bai(q)
    viec[f"{q['id']}#G1"] = (HE_THONG, noi_dung)
    thu_tu[f"{q['id']}#G1"] = ds

# ---------- gọi LLM có trần ----------
import hashlib  # noqa: E402

cache = json.loads((DATA / f"{TEN}.json").read_text(encoding="utf-8"))
moi = [k for k, v in viec.items() if f"{k}|{hashlib.sha1(''.join(v).encode()).hexdigest()[:12]}" not in cache]
print(f"G1: {len(viec)} việc, {len(viec) - len(moi)} đã có trong cache, {len(moi)} cần gọi")
if len(viec) - len(moi) < 200:
    raise SystemExit("đề bài không khớp cache của window_rerank, dừng")
thu = {moi[round(x)] for x in np.linspace(0, len(moi) - 1, min(SO_THU, len(moi)))} if moi else set()
llm_call.chay_nhieu(TEN, {k: viec[k] for k in thu}, TOI_DA)
uoc = llm_call.du_kien(TEN, len(moi))
print(f"  ước tính cho {len(moi)} lần gọi mới: {uoc:.4f} USD (trần {TRAN})")
if uoc > TRAN:
    raise SystemExit("vượt trần, dừng")
tra = llm_call.chay_nhieu(TEN, viec, TOI_DA)


def lam_sach(k: str) -> dict[str, int] | None:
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


chon = {q["id"]: lam_sach(f"{q['id']}#G1") for q in cau}
hong = sum(v is None for v in chon.values())
rong = sum(v == {} for v in chon.values())
nhan = {q["id"]: set(q["nhan"]) for q in cau}
do_chinh_xac_muc = {}
for m in (1, 2):
    ds = [(i, d) for i, v in chon.items() for d, x in (v or {}).items() if x == m]
    dung = sum(d in nhan[i] for i, d in ds)
    do_chinh_xac_muc[f"muc_{m}"] = {"so_dieu": len(ds), "la_nhan": dung,
                                    "ti_le": round(dung / len(ds), 4) if ds else None}
print("hỏng:", hong, "rỗng:", rong, "độ chính xác theo mức:", do_chinh_xac_muc)


# ---------- gộp và chấm ----------
def xep(q: dict, b1: float, b2: float) -> list[str]:
    uv, muc, s = ung_vien[q["id"]], chon[q["id"]] or {}, s01[q["id"]]
    f = [s[i] + (b2 if muc.get(m) == 2 else b1 if muc.get(m) == 1 else 0.0) for i, m in enumerate(uv)]
    return [uv[i] for i in sorted(range(50), key=lambda i: (-f[i], i))]


def cham(ds_cau: dict[str, list[str]]) -> dict:
    tong = dict.fromkeys(CHI_SO, 0.0)
    for q in cau:
        ds = ds_cau[q["id"]]
        hang = [ds.index(n) + 1 for n in q["nhan"] if n in ds]
        for k in (1, 3, 5):
            tong[f"precision@{k}"] += sum(h <= k for h in hang) / k
        for k in (3, 5, 10, 20, 50):
            tong[f"recall@{k}"] += sum(h <= k for h in hang) / len(q["nhan"])
        tong["mrr"] += 1 / min(hang) if hang else 0.0
    return {c: round(v / len(cau), 4) for c, v in tong.items()}


def hai(ds_cau: dict[str, list[str]]) -> dict:
    """Nhãn đang ở top 10 ứng viên bị đẩy ra, và nhãn ngoài top 10 được kéo vào."""
    roi = vao = 0
    for q in cau:
        uv, ds = ung_vien[q["id"]][:10], ds_cau[q["id"]][:10]
        roi += sum(n in uv and n not in ds for n in q["nhan"])
        vao += sum(n not in uv and n in ds for n in q["nhan"])
    return {"nhan_roi_khoi_top10": roi, "nhan_vao_top10": vao,
            "cau_co_nhan_roi": sum(any(n in ung_vien[q["id"]][:10] and n not in ds_cau[q["id"]][:10]
                                       for n in q["nhan"]) for q in cau)}


kq_goc = cham(ung_vien)
assert all(abs(kq_goc[c] - kq_ca_bo[c]) < 1e-4 for c in CHI_SO), (kq_goc, kq_ca_bo)

dong = [{"cach": "ung_vien", "b1": "", "b2": ""} | kq_goc]
for b1, b2 in itertools.product(CAC_B, CAC_B):
    dong.append({"cach": "G1", "b1": b1, "b2": b2} | cham({q["id"]: xep(q, b1, b2) for q in cau}))
with (DATA / "sweep.csv").open("w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dong[0]))
    w.writeheader()
    w.writerows(dong)

co_dinh = next(d for d in dong if d["cach"] == "G1" and (d["b1"], d["b2"]) == B_CO_DINH)
chinh_lai = max((d for d in dong if d["cach"] == "G1"), key=lambda d: (d["mrr"], -d["b1"], -d["b2"]))
ket = {}
for k, d in (("co_dinh", co_dinh), ("chinh_lai_theo_mrr", chinh_lai)):
    ket[k] = d | hai({q["id"]: xep(q, d["b1"], d["b2"]) for q in cau})
    print(k, ket[k])

dung = json.loads((DATA / "usage.json").read_text(encoding="utf-8"))
(DATA / "summary.json").write_text(json.dumps({
    "so_cau": len(cau), "trong_so_ung_vien": TRONG_SO, "so_tu": SO_TU,
    "so_goi_g1": len(viec), "dung_lai_cache": len(viec) - len(moi), "goi_moi": len(moi),
    "ung_vien": kq_goc, "sau_rerank": ket,
    "so_loi_hoac_thieu": hong, "so_tra_rong": rong, "ti_le_rong": round(rong / len(cau), 4),
    "ti_le_loi_hoac_rong": round((hong + rong) / len(cau), 4), "do_chinh_xac_theo_muc": do_chinh_xac_muc,
    "chi_phi_usd": round(sum(t["usd"] for t in dung.values()), 4), "usage": dung,
}, ensure_ascii=False, indent=1), encoding="utf-8")
