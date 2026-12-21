"""Chấm quá trình áp sửa đổi bằng văn bản hợp nhất (VBHN).

Với mỗi VBHN: lấy bản gốc, chỉ áp đúng những văn bản sửa đổi mà VBHN đó đã gộp, rồi so từng Điều với toàn văn VBHN.
So bỏ qua khác biệt chỉ do biên tập (viết hoa, cách bỏ dấu "thoả/thỏa", dấu câu cuối dòng, dấu phẩy, kiểu ngoặc kép).

  khop        giống VBHN
  lech        khác VBHN (máy áp sai, hoặc thiếu chỉ dẫn máy không hiểu)
  thieu       VBHN có Điều này, kho không có
  thua        kho có Điều này (còn hiệu lực), VBHN không có
"""
from __future__ import annotations

import difflib
import re
import unicodedata

from experiments.data_processing.b2_sua_doi.ap_dung import ap

RE_BAI_BO = re.compile(r"^\(?\s*(?:được|đã được|đã bị|bị)\s+bãi bỏ\s*\)?\.?$", re.I)
_DAU_THANH = {"̀", "́", "̃", "̉", "̣"}


def _khoa_tu(tu: str) -> str:
    """'thoả' và 'thỏa', 'sỹ' và 'sĩ' cho cùng một khóa (chỉ khác cách bỏ dấu)."""
    nfd = unicodedata.normalize("NFD", tu)
    thanh = "".join(sorted(c for c in nfd if c in _DAU_THANH))
    goc = unicodedata.normalize("NFC", "".join(c for c in nfd if c not in _DAU_THANH))
    return re.sub(r"(?<=[bcdđghklmnprstvx])y$", "i", goc) + thanh


# Dòng giữ chỗ VBHN chèn vào chỗ khoản / điểm đã bãi bỏ: "4. (được bãi bỏ)", "b) (được bãi bỏ)"
RE_GIU_CHO = re.compile(r"^(?:\d+[a-z]?\.?|[a-zđ]\d*\))\s*\(\s*(?:được|đã được)\s+bãi bỏ\s*\)\.?$", re.I | re.M)


def khoa(tieu_de: str, noi_dung: str) -> str:
    """Khóa so sánh: chỉ giữ chữ, bỏ qua viết hoa, cách bỏ dấu, dấu câu, ngắt dòng và dòng giữ chỗ "(được bãi bỏ)"."""
    s = RE_GIU_CHO.sub("", f"{tieu_de}\n{noi_dung}").lower()
    return " ".join(_khoa_tu(t) for t in re.findall(r"\w+", s))


def _bai_bo(d: dict) -> bool:
    return bool(d.get("bai_bo")) or bool(RE_BAI_BO.match(d["tieu_de"].strip())) or bool(RE_BAI_BO.match(d["noi_dung"].strip()))


def _khac(a: dict, b: dict) -> list[str]:
    """Chỗ khác nhau theo từng chữ, đã bỏ khác biệt biên tập: 'kho: «...» | VBHN: «...»' (tối đa 8 chỗ)."""
    A = RE_GIU_CHO.sub("", f"{a['tieu_de']}\n{a['noi_dung']}").split()
    B = RE_GIU_CHO.sub("", f"{b['tieu_de']}\n{b['noi_dung']}").split()
    kA, kB = [khoa("", t) for t in A], [khoa("", t) for t in B]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, kA, kB, autojunk=False).get_opcodes():
        if op != "equal":
            ngu = " ".join(A[max(0, i1 - 4):i1])
            out.append(f"…{ngu} kho: «{' '.join(A[i1:i2])}» | VBHN: «{' '.join(B[j1:j2])}»")
    return out[:8]


def cham(vbhn: dict, goc: dict, cac_sua_doi: list[dict]) -> dict:
    tap = {x["so_hieu"] for x in vbhn["luat_gop"]}
    co = {sd["so_hieu"] for sd in cac_sua_doi}
    ls, loi = ap(goc, cac_sua_doi, chi_gom=tap)
    kho = {so: ds[-1] for so, ds in ls.items()}
    vb = {d["so"]: d for d in vbhn["dieu"]}
    ket_qua = {"khop": [], "lech": [], "thieu": [], "thua": []}
    chi_tiet = {}
    for so in sorted(set(kho) | set(vb), key=lambda s: (int(re.match(r"\d+", s).group()), s)):
        a, b = kho.get(so), vb.get(so)
        if a is None or _bai_bo(a):
            if b is None or _bai_bo(b):
                ket_qua["khop"].append(so)
            else:
                ket_qua["thieu"].append(so)
        elif b is None or _bai_bo(b):
            ket_qua["thua"].append(so)
        elif khoa(a["tieu_de"], a["noi_dung"]) == khoa(b["tieu_de"], b["noi_dung"]):
            ket_qua["khop"].append(so)
        else:
            ket_qua["lech"].append(so)
            chi_tiet[so] = {"nguon_kho": a["nguon"], "khac": _khac(a, b)}
    tong = sum(len(v) for v in ket_qua.values())
    return {"vbhn": vbhn["so_hieu"], "bo_luat": goc["so_hieu"], "luat_gop": sorted(tap),
            "chua_nap": sorted(tap - co), "tong": tong, "ty_le_khop": round(len(ket_qua["khop"]) / tong, 4) if tong else 0,
            **{k: v for k, v in ket_qua.items()}, "chi_tiet_lech": chi_tiet, "loi_ap": loi}
