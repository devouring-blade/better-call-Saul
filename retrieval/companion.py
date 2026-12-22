"""Bước 3 - Điều đi kèm: dùng bảng tra "tòa áp dụng Điều u thì hay áp dụng kèm Điều v" để đề cử thêm ứng viên.
Bảng dựng từ bản án ở index/companion_table.py; mỗi cạnh u -> v = [support, confidence, lift]. Không gọi LLM.

Điểm kéo: s' = điểm tìm đưa về [0, 1]; 10 Điều đầu làm neo;
    g(v) = Σ neo u  s'(u) · w(u→v),   w = confidence · lift ở bảng chung + LAMBDA lần ở bảng nhan_dinh
Điều thủ tục (BLTTHS, BLTTDS) không được đưa vào từ ngoài danh sách tìm.

  de_cu         cách hệ thống dùng: 35 Điều đầu của bộ tìm + 15 Điều ngoài được kéo mạnh nhất, đưa cho LLM lọc (filter.py).
                Bảng tra biết "hai Điều hay đi cùng nhau" chứ không biết Điều có hợp câu hỏi không, nên chỉ đề cử.
  dieu_di_kem   tra bảng cho một Điều, công cụ cùng tên của agent gọi
  ap_dung       không có LLM: f(v) = s'(v) + g(v) / max g; 10 Điều đầu đứng yên, phần sau xếp theo f. Giữ lại để so sánh.
"""
from __future__ import annotations

import json
from collections import defaultdict
from functools import cache

from retrieval.index.chunk import DATA

LAMBDA = 0.25   # trọng số bảng Nhận định, chọn trong thí nghiệm
THU_TUC = ("BLTTHS ", "BLTTDS ")


@cache
def bang() -> dict:
    return json.loads((DATA / "companion.json").read_text(encoding="utf-8"))


def _keo(ung_vien: list[tuple[str, float]], giu: int):
    """Từ danh sách tìm [(mã Điều, điểm)] trả ba thứ:
      s    {Điều: s'} điểm tìm đưa về [0, 1]
      g    {Điều v: g(v) / max g} mức các neo kéo v
      neo  {Điều v: {neo u: (phần u góp vào g(v), cạnh u -> v để giải thích)}}"""
    diem = [x for _, x in ung_vien]
    thap = min(diem)
    rong = max(diem) - thap
    s = {m: (x - thap) / rong if rong else 1.0 for m, x in ung_vien}
    cac_neo = list(s)[:giu]
    neo = defaultdict(dict)
    for ten_bang, he_so in (("chung", 1), ("nhan_dinh", LAMBDA)):
        for u in cac_neo:
            for v, (support, confidence, lift) in bang()[ten_bang].get(u, {}).items():
                gop = s[u] * he_so * confidence * lift
                if gop <= 0:
                    continue
                if u in neo[v]:                              # cạnh u -> v đã có ở bảng trước: cộng dồn, giữ cạnh cũ
                    da_gop, canh = neo[v][u]
                else:
                    da_gop = 0
                    canh = {"tu": u, "confidence": confidence, "support": support, "lift": lift, "bang": ten_bang}
                neo[v][u] = (da_gop + gop, canh)
    g = {v: sum(gop for gop, _ in cac_u.values()) for v, cac_u in neo.items()}
    g_max = max(g.values(), default=1)
    return s, {v: x / g_max for v, x in g.items()}, neo


def _ly_do(neo: dict, m: str) -> list[dict]:
    """Tối đa 3 cạnh kéo Điều m mạnh nhất."""
    manh_nhat = sorted(neo.get(m, {}).values(), key=lambda x: -x[0])[:3]
    return [canh for _, canh in manh_nhat]


def _duoc_them(m: str, s: dict) -> bool:
    """Điều thủ tục chỉ được có mặt khi chính bộ tìm đã tìm ra nó, không được đưa vào từ bảng tra."""
    return m in s or not m.startswith(THU_TUC)


def ap_dung(ung_vien: list[tuple[str, float]], giu: int = 10, k: int = 20) -> list[dict]:
    """k Điều sau khi ghép bảng tra vào ung_vien = [(mã Điều, điểm)] đã xếp. Mỗi Điều: ma, diem (= f), nguon
    (truy_xuat / di_kem / ca_hai) và ly_do = tối đa 3 cạnh góp nhiều điểm nhất."""
    if not ung_vien:
        return []
    s, g, neo = _keo(ung_vien, giu)
    hang = {m: i for i, m in enumerate(s)}
    dau = list(s)[:giu]                                              # các Điều đứng yên
    f = {m: s.get(m, 0) + g.get(m, 0) for m in s.keys() | g.keys()}
    sau = [m for m in f if m not in dau and _duoc_them(m, s)]
    sau.sort(key=lambda m: (-f[m], hang.get(m, len(s)), m))

    def nguon(m):
        if m not in s:
            return "di_kem"
        return "ca_hai" if m in g else "truy_xuat"

    return [{"ma": m, "diem": round(f[m], 4), "nguon": nguon(m), "ly_do": _ly_do(neo, m)} for m in (dau + sau)[:k]]


def de_cu(ung_vien: list[tuple[str, float]], n: int = 35, them: int = 15) -> list[dict]:
    """Danh sách đưa cho bước lọc (filter.py): n Điều đầu của bộ tìm, rồi `them` Điều ngoài n Điều đó được 10 Điều đầu
    kéo mạnh nhất. Bảng tra chỉ đề cử; Điều nào hợp câu hỏi là việc của bước lọc. Mỗi Điều: ma, nguon, ly_do."""
    if not ung_vien:
        return []
    s, g, neo = _keo(ung_vien, 10)
    dau = [m for m, _ in ung_vien[:n]]
    duoc_keo = [v for v in g if v not in dau and _duoc_them(v, s)]
    duoc_keo = sorted(duoc_keo, key=lambda v: -g[v])[:them]
    ket = [{"ma": m, "nguon": "ca_hai" if m in g else "truy_xuat", "ly_do": _ly_do(neo, m)} for m in dau]
    ket += [{"ma": m, "nguon": "di_kem", "ly_do": _ly_do(neo, m)} for m in duoc_keo]
    return ket


def dieu_di_kem(ma_dieu: str, loai_an: str | None = None, k: int = 10) -> list[dict]:
    """Các Điều (trừ Điều thủ tục) tòa áp dụng cùng ma_dieu trong phần Quyết định, sắp theo confidence · lift.
    loai_an: hinh_su, dan_su hoặc bỏ trống (cả hai). Rỗng khi kho bản án có quá ít vụ áp dụng Điều đó."""
    canh = []
    for v, (support, confidence, lift) in bang()[loai_an or "chung"].get(ma_dieu, {}).items():
        if not v.startswith(THU_TUC):
            canh.append((v, support, confidence, lift))
    canh.sort(key=lambda x: (-x[2] * x[3], x[0]))

    def muc(confidence):
        if confidence >= 0.8:
            return "gan_nhu_luon"
        return "tuy_tinh_tiet" if confidence >= 0.3 else "hiem"

    return [{"ma": v, "confidence": confidence, "support": support, "lift": lift, "muc": muc(confidence)}
            for v, support, confidence, lift in canh[:k]]
