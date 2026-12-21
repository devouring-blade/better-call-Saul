"""Dùng bảng tra "Điều đi kèm" (cooc.py dựng từ bản án) cho hệ thống thật. Không gọi LLM. Thiết kế: thiet_ke_bang_tra.md.

  ap_dung(ung_vien, ...)     ghép bảng tra vào một danh sách Điều đã xếp: giữ các Điều đầu, xếp lại và chèn thêm phần sau
  dieu_di_kem(ma_dieu, ...)  tra thẳng: các Điều tòa hay áp dụng cùng một Điều

Bảng tra: {u: {v: [support n(u,v), confidence P(v|u), lift]}}, mã Điều dạng "BLHS - 318". Chỉ đọc khi gọi lần đầu.
"""
from __future__ import annotations

import json
import warnings
from collections import defaultdict
from functools import cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
TEP = {None: "cooc.json", "hinh_su": "cooc_hinh_su.json", "dan_su": "cooc_dan_su.json"}
THU_TUC = ("BLTTHS ", "BLTTDS ")
MAC_DINH = {"gamma": 1, "a": 1, "lambda": 0.5}


@cache
def _doc(tep: str) -> dict:
    return json.loads((DATA / tep).read_text(encoding="utf-8"))


def _bang(loai_an: str | None) -> dict:
    if loai_an not in TEP:
        raise ValueError("loai_an phải là hinh_su, dan_su hoặc bỏ trống")
    return _doc(TEP[loai_an])


@cache
def tham_so() -> dict:
    """gamma, a, lambda của cấu hình A+B đã chốt (khóa chot trong cooc_metrics.json)."""
    try:
        chot = _doc("cooc_metrics.json")["chot"]
        return {k: chot[k] for k in MAC_DINH}
    except (OSError, ValueError, KeyError, TypeError) as e:
        warnings.warn(f"không đọc được tham số bảng tra ({e!r}), dùng mặc định {MAC_DINH}")
        return MAC_DINH


@cache
def _ten_dieu() -> dict[str, str]:
    from experiments.proposed.step2_graph import doc_dieu, ma
    return {ma(d["bo_luat"], d["so_dieu"]): d["tieu_de"] for d in doc_dieu()}


def ap_dung(ung_vien: list[tuple[str, float]], loai_an: str | None = None, giu: int = 10, k: int = 20,
            *, local_tables: tuple[dict, dict] | None = None, beta: float = 0,
            global_tables: tuple[dict, dict] | None = None, law_table: dict | None = None, mu: float = 0) -> list[dict]:
    """k Điều sau khi ghép bảng tra vào ung_vien = [(mã Điều, điểm)] đã xếp.

    s' = điểm min-max trên ung_vien; g(v) = tổng trên giu Điều đầu u của s'(u) · w(u→v), w = confidence · lift^gamma ở
    bảng Quyết định + lambda lần bảng Nhận định; f(v) = s'(v) + a · g(v) / max g. giu Điều đầu đứng yên, phần sau xếp theo
    f (nên "diem" = f chỉ giảm dần từ vị trí giu + 1). Điều ngoài ung_vien có s' = 0; Điều thủ tục không được chèn.
    local_tables và global_tables đều theo thứ tự (Quyết định, Nhận định). beta trộn trọng số cạnh trước khi lan điểm.
    law_table (bảng tra từ văn bản luật) cộng thêm một lớp với hệ số mu.
    Trong ly_do, "bang" cho biết lớp cung cấp số liệu của cạnh được nêu."""
    if not ung_vien:
        return []
    ts = tham_so()
    bang, nhan_dinh = global_tables if global_tables is not None else (_bang(loai_an), _doc("cooc_nhan_dinh.json"))
    layers = [("quyet_dinh", bang, 1 - beta), ("nhan_dinh", nhan_dinh, (1 - beta) * ts["lambda"])]
    if beta:
        if local_tables is None or not 0 <= beta <= 1:
            raise ValueError("beta phải thuộc [0, 1] và cần bảng cục bộ khi beta khác 0")
        decision, reasoning = local_tables
        layers.extend((('quyet_dinh_cuc_bo', decision, beta), ('nhan_dinh_cuc_bo', reasoning, beta * ts['lambda'])))
    if mu and law_table:  # bảng tra từ văn bản luật (experiments/law_graph), cạnh dạng [1, trọng số, 1]
        layers.append(("luat", law_table, mu))
    diem = [x for _, x in ung_vien]
    thap, rong = min(diem), max(diem) - min(diem)
    # mọi điểm bằng nhau (hoặc chỉ có một Điều) thì coi các Điều neo ngang nhau, nếu không sẽ không lan được gì
    s = {m: (x - thap) / rong if rong else 1.0 for m, x in ung_vien}
    hang = {m: i for i, m in enumerate(s)}
    dau = list(s)[:giu]

    neo = defaultdict(dict)  # v -> {u: (phần u góp vào g(v), cạnh để giải thích)}
    for ten, b, he_so in layers:
        if not he_so:
            continue
        for u in dau:
            for v, (n, p, lift) in b.get(u, {}).items():
                gop = s[u] * he_so * p * lift ** ts["gamma"]
                if gop > 0:
                    cu, canh = neo[v].get(u, (0, {"tu": u, "confidence": p, "support": n, "lift": lift, "bang": ten}))
                    neo[v][u] = (cu + gop, canh)
    g = {v: sum(x for x, _ in cac_u.values()) for v, cac_u in neo.items()}
    g_max = max(g.values(), default=1)
    f = {m: s.get(m, 0) + ts["a"] * g.get(m, 0) / g_max for m in s.keys() | g.keys()}

    sau = [m for m in f if m not in dau and (m in s or not m.startswith(THU_TUC))]
    sau.sort(key=lambda m: (-f[m], hang.get(m, len(s)), m))
    return [{"ma": m, "diem": round(f[m], 4),
             "nguon": "di_kem" if m not in s else "ca_hai" if m in g else "truy_xuat",
             "ly_do": [canh for _, canh in sorted(neo.get(m, {}).values(), key=lambda x: -x[0])[:3]]}
            for m in (dau + sau)[:k]]


def dieu_di_kem(ma_dieu: str, loai_an: str | None = None, k: int = 10) -> list[dict]:
    """Các Điều (trừ Điều thủ tục) tòa áp dụng cùng ma_dieu trong phần Quyết định, sắp theo confidence · lift. Rỗng khi
    bảng tra không có Điều đó (dưới 5 bản án)."""
    canh = [(v, *x) for v, x in _bang(loai_an).get(ma_dieu, {}).items() if not v.startswith(THU_TUC)]
    canh.sort(key=lambda x: (-x[2] * x[3], x[0]))
    return [{"ma": v, "ten": _ten_dieu().get(v), "confidence": p, "support": n, "lift": lift,
             "muc": "gan_nhu_luon" if p >= 0.8 else "tuy_tinh_tiet" if p >= 0.3 else "hiem"}
            for v, n, p, lift in canh[:k]]


if __name__ == "__main__":
    print("tham số:", tham_so())
    for loai, ds in ((None, [("BLHS - 173", 1.0), ("BLHS - 174", 0.6), ("BLHS - 175", 0.5), ("BLHS - 168", 0.3)]),
                     ("hinh_su", [("BLHS - 318", 1.0), ("BLHS - 134", 0.8), ("BLHS - 58", 0.4), ("BLTTHS - 155", 0.2)]),
                     ("dan_su", [("BLDS - 463", 1.0), ("BLDS - 466", 0.9), ("BLDS - 357", 0.3), ("BLDS - 429", 0.1)])):
        print(f"\nap_dung({ds}, loai_an={loai}, giu=3, k=10)")
        for x in ap_dung(ds, loai, giu=3, k=10):
            print(f"  {x['ma']:13} {x['diem']:.4f} {x['nguon']:10}",
                  "; ".join(f"{r['tu']} p={r['confidence']} n={r['support']} lift={r['lift']} {r['bang']}" for r in x["ly_do"]))
    for m, loai in (("BLHS - 318", None), ("BLDS - 463", "dan_su")):
        print(f"\ndieu_di_kem({m!r}, {loai!r})")
        for x in dieu_di_kem(m, loai):
            print(f"  {x['ma']:11} p={x['confidence']:.3f} n={x['support']:3} lift={x['lift']:6.2f} {x['muc']:13} {x['ten']}")
