"""Module 4 - chấm bằng văn bản hợp nhất (VBHN).

Mỗi VBHN là bộ luật tại một thời điểm: bản gốc đã gộp một số văn bản sửa đổi nhất định. Với từng VBHN: dựng bộ luật
từ kho với ĐÚNG những văn bản VBHN đó đã gộp, rồi so từng Điều. VBHN chỉ để chấm, không dùng để sửa kho.

  khop   giống VBHN            lech   khác VBHN (agent sửa sai hoặc sót chỉ dẫn)
  thieu  VBHN có, kho không    thua   kho có (còn hiệu lực), VBHN không

So bỏ qua khác biệt biên tập: viết hoa, cách bỏ dấu "thoả/thỏa", dấu câu, dòng giữ chỗ "(được bãi bỏ)".

Đọc VBHN: chú thích ("Khoản này được sửa đổi theo Luật số ...") phải gỡ khỏi chữ trước khi so. Hai kiểu file:
  - chú thích Word thật: đọc footnotes.xml, chỗ có chú thích ghi thành "[số]";
  - chuyển từ .doc cũ: số chú thích dính vào chữ ("năm 20181"), nội dung nằm cuối văn bản; tìm lần lượt 1, 2, 3…
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from datetime import date
from pathlib import Path

from kho_luat import kho
from kho_luat.van_ban import RE_NGAY, RE_SO_HIEU, cat, chu_thich_word, doc_file, so_hieu

# ---------------------------------------------------------------------------------------------- đọc VBHN

# "1. Luật số 12/2017/QH14 ngày ... của Quốc hội ..., có hiệu lực kể từ ngày 01 tháng 01 năm 2018"
RE_LUAT_GOP = re.compile(r"^(?:\d+\.\s*|-\s*)?(?:Bộ luật|Luật)\b.*?\bsố (" + RE_SO_HIEU.pattern + r").*?có hiệu lực (?:thi hành )?"
                         r"(?:kể )?từ ngày (\d{1,2}) tháng (\d{1,2}) năm (\d{4})")
# "Bộ luật Hình sự số 100/2015/QH13 ngày ..., có hiệu lực kể từ ngày 01 tháng 01 năm 2018, được sửa đổi, bổ sung bởi"
RE_GOC = re.compile(r"^Bộ luật .*?số (\d+/\d{4}/QH\d+) ngày .*?có hiệu lực (?:thi hành )?(?:kể )?từ ngày "
                    r"(\d{1,2}) tháng (\d{1,2}) năm (\d{4})")
RE_KET_THUC = re.compile(r"^(?:VĂN PHÒNG QUỐC HỘI|XÁC THỰC VĂN BẢN HỢP NHẤT|Nơi nhận:?|\[1\] )")
RE_KY_HIEU = re.compile(r"\s*\[(\d+)\]")


def _ngay(d: str, m: str, y: str) -> str:
    return date(int(y), int(m), int(d)).isoformat()


def danh_dau_so_dinh(dong: list[str]) -> tuple[list[str], dict[str, str]]:
    """VBHN kiểu .doc cũ -> (các dòng có ký hiệu "[n]", {n: nội dung chú thích}). Không nhận ra thì trả nguyên, {}."""
    def dai(i: int) -> int:
        n = 0
        for s in dong[i:]:
            if re.match(rf"^{n + 1}\s+\S", s):
                n += 1
        return n

    ung_vien = [(dai(i), i) for i, s in enumerate(dong) if re.match(r"^1\s+\S", s)]
    n_ct, bd = max(ung_vien, default=(0, None))
    if bd is None or n_ct < 10:
        return dong, {}
    than, vt, out = "\n".join(dong[:bd]), 0, []
    for n in range(1, n_ct + 1):
        # số n dính liền sau chữ / dấu câu / năm 4 chữ số; sau nó là khoảng trắng, dấu câu, hết dòng hoặc số kế tiếp
        rx = re.compile(rf"(?:(?<=[^\W\d_])|(?<=[)\]”’'\"%.,;:])|(?<=\b(?:19|20)\d\d)){n}(?=[\s,.;:)”\"]|$|{n + 1})"
                        rf"|(?<=[^\W\d_] ){n}(?=\n|$)")
        m = next((x for x in rx.finditer(than, vt)
                  if not (than[max(0, x.start() - 2):x.start()] in ("(m", " m") and n in (2, 3))), None)
        if m is None:
            continue    # ký hiệu bị mất trong file nguồn: bỏ qua
        out.append(than[vt:m.start()] + f"[{n}]")
        vt = m.end()
    out.append(than[vt:])
    ghi, cho, hien = {}, 1, None
    for s in dong[bd:]:
        if re.match(rf"^{cho}\s+\S", s):
            hien, cho = str(cho), cho + 1
            ghi[hien] = s.split(None, 1)[1]
        elif hien:
            ghi[hien] += " " + s
    return "".join(out).split("\n") + ["[1] (hết thân văn bản)"], ghi


def _don_ky_hieu(s: str) -> str:
    """Đưa ký hiệu về cuối dòng để không làm hỏng "Điều 5[3]. ...", "2[4]. ..."."""
    ky = RE_KY_HIEU.findall(s)
    return (RE_KY_HIEU.sub("", s).strip() + "".join(f" [{k}]" for k in ky)) if ky else s


def _lam_sach(d: dict) -> dict:
    """Ghi các ký hiệu chú thích của Điều vào d["chu_thich"], xóa ký hiệu khỏi chữ."""
    ky = RE_KY_HIEU.findall(d["tieu_de"] + "\n" + d["noi_dung"])
    d["chu_thich"] = list(dict.fromkeys(ky))
    d["tieu_de"], d["noi_dung"] = RE_KY_HIEU.sub("", d["tieu_de"]), RE_KY_HIEU.sub("", d["noi_dung"])
    for k in d["khoan"]:
        k["noi_dung"] = RE_KY_HIEU.sub("", k["noi_dung"])
        for p in k["diem"]:
            p["noi_dung"] = RE_KY_HIEU.sub("", p["noi_dung"])
    return d


def doc_vbhn(path: str | Path) -> dict:
    ghi = chu_thich_word(path) if str(path).lower().endswith(".docx") else {}
    ghi = {k: v for k, v in ghi.items() if v and int(k) > 0}    # bỏ chú thích ngăn cách (id -1, 0) của Word
    if len(ghi) >= 3:
        dong = doc_file(path, danh_dau_chu_thich=True)
    else:
        dong = doc_file(path)
        cuoi = [i for i, s in enumerate(dong) if re.match(r"^\[1\]\s", s)]
        if cuoi:    # ký hiệu đã có sẵn "[n]" trong chữ, nội dung chú thích ở cuối dạng "[n] ..."
            ghi, hien = {}, None
            for s in dong[cuoi[-1]:]:
                if m := re.match(r"^\[(\d+)\]\s*(.*)", s):
                    hien, ghi[m.group(1)] = m.group(1), m.group(2)
                elif hien:
                    ghi[hien] += " " + s
        else:
            dong, ghi = danh_dau_so_dinh(dong)
    goc, ngay_goc, gop = None, None, []
    for s in dong[:40]:
        s2 = RE_KY_HIEU.sub("", s)
        if not goc and (m := RE_GOC.match(s2)):
            goc, ngay_goc = m.group(1), _ngay(*m.groups()[1:])
            continue
        if goc and (m := RE_LUAT_GOP.match(s2)):
            so, d, th, y = m.group(1), *m.groups()[-3:]
            if so != goc and so not in [x["so_hieu"] for x in gop]:
                gop.append({"so_hieu": so, "ngay_hieu_luc": _ngay(d, th, y)})
    bd = next(i for i, s in enumerate(dong) if re.match(r"(?i)^(phần thứ|chương i\b)", s))
    kt = next((i for i in range(bd, len(dong)) if RE_KET_THUC.match(dong[i])), len(dong))
    dieu = [_lam_sach(d) for d in cat([_don_ky_hieu(s) for s in dong[bd:kt]])]

    so = so_hieu(dong) or next((m.group(1) for s in dong if (m := re.match(r"^Số:\s*(\S*VBHN\S*)", s))), None)
    if so and re.search(r"__(\d{4})$", Path(path).stem):
        so = f"{so} ({Path(path).stem[-4:]})"     # hai VBHN trùng số (số đánh lại mỗi năm)
    ky = next((RE_NGAY.search(s) for s in dong if s.startswith("Hà Nội, ngày")), None)
    return {"so_hieu": so or Path(path).stem, "bo_luat": goc, "ngay_hieu_luc_goc": ngay_goc,
            "luat_gop": gop, "ngay_ky": _ngay(*ky.groups()) if ky else None, "file": Path(path).name,
            "chu_thich": {k: ghi[k] for d in dieu for k in d["chu_thich"] if k in ghi}, "dieu": dieu}


# ---------------------------------------------------------------------------------------------- so từng Điều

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


def cham(vbhn: dict, cac_vb: list[dict] | None = None) -> dict:
    """So một VBHN với bộ luật dựng từ kho (tính cả đề xuất đang chờ duyệt, để chấm được agent trước khi duyệt)."""
    goc = kho.doc("goc", vbhn["bo_luat"])
    cac_vb = kho.tat_ca("de_xuat") if cac_vb is None else cac_vb
    tap = {x["so_hieu"] for x in vbhn["luat_gop"]}
    dieu, loi = kho.dung(goc, cac_vb, nhan=(kho.DUYET, kho.CHO), chi_gom=tap)
    ta, vb = {so: c[-1] for so, c in dieu.items()}, {d["so"]: d for d in vbhn["dieu"]}
    kq = {"khop": [], "lech": [], "thieu": [], "thua": []}
    chi_tiet = {}
    for so in sorted(set(ta) | set(vb), key=kho.thu_tu):
        a, b = ta.get(so), vb.get(so)
        if a is None or _bai_bo(a):
            kq["khop" if b is None or _bai_bo(b) else "thieu"].append(so)
        elif b is None or _bai_bo(b):
            kq["thua"].append(so)
        elif khoa(a["tieu_de"], a["noi_dung"]) == khoa(b["tieu_de"], b["noi_dung"]):
            kq["khop"].append(so)
        else:
            kq["lech"].append(so)
            chi_tiet[so] = {"nguon": a["nguon"], "khac": _khac(a, b)}
    tong = sum(map(len, kq.values()))
    return {"vbhn": vbhn["so_hieu"], "bo_luat": vbhn["bo_luat"], "ngay_ky": vbhn["ngay_ky"], "luat_gop": sorted(tap),
            "chua_co": sorted(tap - {v["so_hieu"] for v in cac_vb}), "tong": tong,
            "ty_le_khop": round(len(kq["khop"]) / tong, 4), **kq, "chi_tiet_lech": chi_tiet, "loi_ap": loi}


def cham_tat_ca(thu_muc: str | Path) -> list[dict]:
    """Chấm mọi VBHN trong thư mục (mỗi bộ luật một thư mục con), lưu data/cham.json."""
    kq = [cham(doc_vbhn(f)) for f in sorted(Path(thu_muc).glob("*/*.docx"))]
    kq.sort(key=lambda k: (k["bo_luat"], k["ngay_ky"] or ""))
    kho.ghi("", {"so_hieu": "cham", "ket_qua": kq})
    return kq
