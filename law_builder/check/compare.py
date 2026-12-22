"""So kho với văn bản hợp nhất, từng Điều một.

Với từng VBHN: dựng bộ luật từ kho với ĐÚNG những văn bản VBHN đó đã gộp, rồi so. VBHN chỉ để chấm, không sửa kho.

  khop   giống VBHN            lech   khác VBHN (agent sửa sai hoặc sót chỉ dẫn)
  thieu  VBHN có, kho không    thua   kho có (còn hiệu lực), VBHN không

So bỏ qua khác biệt biên tập: viết hoa, cách bỏ dấu "thoả/thỏa", dấu câu, dòng giữ chỗ "(được bãi bỏ)".
Kết quả ghi vào data/law_store/score.json.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from pathlib import Path

from law_builder import store
from law_builder.check.consolidated_reader import doc_vbhn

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
    """Điều đã bãi bỏ: có cờ bai_bo, hoặc tên / nội dung chỉ còn dòng "(được bãi bỏ)"."""
    if d.get("bai_bo"):
        return True
    return bool(RE_BAI_BO.match(d["tieu_de"].strip()) or RE_BAI_BO.match(d["noi_dung"].strip()))


def _khac(a: dict, b: dict) -> list[str]:
    """Chỗ khác nhau theo từng chữ, đã bỏ khác biệt biên tập: 'kho: «...» | VBHN: «...»' (tối đa 8 chỗ)."""
    chu_kho = RE_GIU_CHO.sub("", f"{a['tieu_de']}\n{a['noi_dung']}").split()
    chu_vbhn = RE_GIU_CHO.sub("", f"{b['tieu_de']}\n{b['noi_dung']}").split()
    khoa_kho = [khoa("", chu) for chu in chu_kho]            # so trên khóa, in ra chữ gốc
    khoa_vbhn = [khoa("", chu) for chu in chu_vbhn]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, khoa_kho, khoa_vbhn, autojunk=False).get_opcodes():
        if op != "equal":
            ngu_canh = " ".join(chu_kho[max(0, i1 - 4):i1])
            out.append(f"…{ngu_canh} kho: «{' '.join(chu_kho[i1:i2])}» | VBHN: «{' '.join(chu_vbhn[j1:j2])}»")
    return out[:8]


def cham(vbhn: dict, cac_vb: list[dict] | None = None) -> dict:
    """So một VBHN với bộ luật dựng từ kho (tính cả đề xuất đang chờ duyệt, để chấm được agent trước khi duyệt)."""
    goc = store.doc(store.GOC, vbhn["bo_luat"])
    cac_vb = store.tat_ca(store.DE_XUAT) if cac_vb is None else cac_vb
    tap = {x["so_hieu"] for x in vbhn["luat_gop"]}
    dieu, loi = store.dung(goc, cac_vb, nhan=(store.DUYET, store.CHO), chi_gom=tap)
    trong_kho = {so: cac_ban[-1] for so, cac_ban in dieu.items()}
    trong_vbhn = {d["so"]: d for d in vbhn["dieu"]}
    kq = {"khop": [], "lech": [], "thieu": [], "thua": []}
    chi_tiet = {}
    for so in sorted(set(trong_kho) | set(trong_vbhn), key=store.thu_tu):
        a, b = trong_kho.get(so), trong_vbhn.get(so)
        kho_khong_co = a is None or _bai_bo(a)
        vbhn_khong_co = b is None or _bai_bo(b)
        if kho_khong_co and vbhn_khong_co:
            kq["khop"].append(so)
        elif kho_khong_co:
            kq["thieu"].append(so)
        elif vbhn_khong_co:
            kq["thua"].append(so)
        elif khoa(a["tieu_de"], a["noi_dung"]) == khoa(b["tieu_de"], b["noi_dung"]):
            kq["khop"].append(so)
        else:
            kq["lech"].append(so)
            chi_tiet[so] = {"nguon": a["nguon"], "khac": _khac(a, b)}
    tong = sum(len(ds) for ds in kq.values())
    chua_co = sorted(tap - {v["so_hieu"] for v in cac_vb})      # văn bản VBHN đã gộp mà agent chưa xử lý
    return {"vbhn": vbhn["so_hieu"], "bo_luat": vbhn["bo_luat"], "ngay_ky": vbhn["ngay_ky"], "luat_gop": sorted(tap),
            "chua_co": chua_co, "tong": tong, "ty_le_khop": round(len(kq["khop"]) / tong, 4),
            **kq, "chi_tiet_lech": chi_tiet, "loi_ap": loi}


def cham_tat_ca(thu_muc: str | Path) -> list[dict]:
    """Chấm mọi VBHN trong thư mục (mỗi bộ luật một thư mục con), lưu data/law_store/score.json."""
    kq = [cham(doc_vbhn(f)) for f in sorted(Path(thu_muc).glob("*/*.docx"))]
    kq.sort(key=lambda k: (k["bo_luat"], k["ngay_ky"] or ""))
    store.ghi("", {"so_hieu": "score", "ket_qua": kq})
    return kq
