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

from law_store import store
from law_store.document import RE_NGAY, RE_SO_HIEU, cat, chu_thich_word, doc_file, so_hieu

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

    # 1. tìm chỗ bắt đầu phần chú thích ở cuối văn bản: dòng "1 ..." mà sau nó đếm được nhiều chú thích nhất
    ung_vien = [(dai(i), i) for i, s in enumerate(dong) if re.match(r"^1\s+\S", s)]
    so_chu_thich, bat_dau = max(ung_vien, default=(0, None))
    if bat_dau is None or so_chu_thich < 10:
        return dong, {}

    # 2. trong thân văn bản, tìm lần lượt số 1, 2, 3… dính vào chữ và đổi thành "[n]"
    than = "\n".join(dong[:bat_dau])
    vi_tri, cac_manh = 0, []
    for n in range(1, so_chu_thich + 1):
        # số n dính liền sau chữ / dấu câu / năm 4 chữ số; sau nó là khoảng trắng, dấu câu, hết dòng hoặc số kế tiếp
        mau = re.compile(rf"(?:(?<=[^\W\d_])|(?<=[)\]”’'\"%.,;:])|(?<=\b(?:19|20)\d\d)){n}(?=[\s,.;:)”\"]|$|{n + 1})"
                         rf"|(?<=[^\W\d_] ){n}(?=\n|$)")
        cho_dinh = None
        for x in mau.finditer(than, vi_tri):
            la_don_vi = than[max(0, x.start() - 2):x.start()] in ("(m", " m") and n in (2, 3)     # "m2", "m3"
            if not la_don_vi:
                cho_dinh = x
                break
        if cho_dinh is None:
            continue    # ký hiệu bị mất trong file nguồn: bỏ qua
        cac_manh.append(than[vi_tri:cho_dinh.start()] + f"[{n}]")
        vi_tri = cho_dinh.end()
    cac_manh.append(than[vi_tri:])

    # 3. đọc nội dung từng chú thích ở cuối văn bản
    ghi, so_cho, dang_doc = {}, 1, None
    for s in dong[bat_dau:]:
        if re.match(rf"^{so_cho}\s+\S", s):
            dang_doc = str(so_cho)
            so_cho += 1
            ghi[dang_doc] = s.split(None, 1)[1]
        elif dang_doc:
            ghi[dang_doc] += " " + s
    return "".join(cac_manh).split("\n") + ["[1] (hết thân văn bản)"], ghi


def _don_ky_hieu(s: str) -> str:
    """Đưa ký hiệu về cuối dòng để không làm hỏng "Điều 5[3]. ...", "2[4]. ..."."""
    ky = RE_KY_HIEU.findall(s)
    if not ky:
        return s
    return RE_KY_HIEU.sub("", s).strip() + "".join(f" [{k}]" for k in ky)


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


def _doc_dong_va_chu_thich(path: str | Path) -> tuple[list[str], dict[str, str]]:
    """Các dòng của VBHN (chỗ có chú thích ghi thành "[số]") và {số: nội dung chú thích}. Ba kiểu file."""
    ghi = chu_thich_word(path) if str(path).lower().endswith(".docx") else {}
    ghi = {k: v for k, v in ghi.items() if v and int(k) > 0}    # bỏ chú thích ngăn cách (id -1, 0) của Word
    if len(ghi) >= 3:                                           # kiểu 1: chú thích Word thật
        return doc_file(path, danh_dau_chu_thich=True), ghi
    dong = doc_file(path)
    dau_chu_thich = [i for i, s in enumerate(dong) if re.match(r"^\[1\]\s", s)]
    if not dau_chu_thich:                                       # kiểu 3: số chú thích dính vào chữ
        return danh_dau_so_dinh(dong)
    ghi, dang_doc = {}, None                                    # kiểu 2: ký hiệu "[n]" có sẵn, nội dung ở cuối
    for s in dong[dau_chu_thich[-1]:]:
        if m := re.match(r"^\[(\d+)\]\s*(.*)", s):
            dang_doc = m.group(1)
            ghi[dang_doc] = m.group(2)
        elif dang_doc:
            ghi[dang_doc] += " " + s
    return dong, ghi


def _doc_luat_gop(dong: list[str]) -> tuple[str | None, str | None, list[dict]]:
    """Phần đầu VBHN: (số hiệu bộ luật gốc, ngày hiệu lực của nó, các luật sửa đổi VBHN đã gộp)."""
    goc, ngay_goc, gop = None, None, []
    for s in dong[:40]:
        s = RE_KY_HIEU.sub("", s)
        if not goc and (m := RE_GOC.match(s)):
            goc, ngay_goc = m.group(1), _ngay(*m.groups()[1:])
            continue
        if goc and (m := RE_LUAT_GOP.match(s)):
            so = m.group(1)
            ngay, thang, nam = m.groups()[-3:]
            if so != goc and so not in [x["so_hieu"] for x in gop]:
                gop.append({"so_hieu": so, "ngay_hieu_luc": _ngay(ngay, thang, nam)})
    return goc, ngay_goc, gop


def doc_vbhn(path: str | Path) -> dict:
    dong, ghi = _doc_dong_va_chu_thich(path)
    goc, ngay_goc, gop = _doc_luat_gop(dong)

    # phần nội dung: từ "Phần thứ ..." / "Chương I" tới chỗ ký xác thực
    bat_dau = next(i for i, s in enumerate(dong) if re.match(r"(?i)^(phần thứ|chương i\b)", s))
    ket_thuc = next((i for i in range(bat_dau, len(dong)) if RE_KET_THUC.match(dong[i])), len(dong))
    dieu = [_lam_sach(d) for d in cat([_don_ky_hieu(s) for s in dong[bat_dau:ket_thuc]])]

    ten_file = Path(path).stem
    so = so_hieu(dong) or next((m.group(1) for s in dong if (m := re.match(r"^Số:\s*(\S*VBHN\S*)", s))), None)
    if so and re.search(r"__(\d{4})$", ten_file):
        so = f"{so} ({ten_file[-4:]})"            # hai VBHN trùng số (số đánh lại mỗi năm)
    ngay_ky = next((RE_NGAY.search(s) for s in dong if s.startswith("Hà Nội, ngày")), None)
    chu_thich = {k: ghi[k] for d in dieu for k in d["chu_thich"] if k in ghi}
    return {"so_hieu": so or ten_file, "bo_luat": goc, "ngay_hieu_luc_goc": ngay_goc, "luat_gop": gop,
            "ngay_ky": _ngay(*ngay_ky.groups()) if ngay_ky else None, "file": Path(path).name,
            "chu_thich": chu_thich, "dieu": dieu}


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
    """Chấm mọi VBHN trong thư mục (mỗi bộ luật một thư mục con), lưu data/cham.json."""
    kq = [cham(doc_vbhn(f)) for f in sorted(Path(thu_muc).glob("*/*.docx"))]
    kq.sort(key=lambda k: (k["bo_luat"], k["ngay_ky"] or ""))
    store.ghi("", {"so_hieu": "score", "ket_qua": kq})
    return kq
