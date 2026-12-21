"""Đọc văn bản hợp nhất (VBHN): bộ luật nào, đã gộp những luật sửa đổi nào (mỗi luật một ngày hiệu lực chung),
toàn văn các Điều sau khi gộp, và mỗi Điều mang những chú thích nào.

Chú thích VBHN ("Khoản này được sửa đổi, bổ sung theo quy định tại ... Luật số 12/2017/QH14 ...") cho biết luật nào
đã sửa Điều đó. Hai kiểu file:
  - chú thích Word thật: đọc footnotes.xml, chỗ có chú thích ghi thành "[số]";
  - chuyển từ .doc cũ: số chú thích dính vào chữ ("năm 20181", "trọng10"), nội dung chú thích nằm cuối văn bản dạng
    "1 Khoản này được sửa đổi…". Tìm lần lượt số 1, 2, 3… trong thân văn bản, ghi thành "[số]".
Sau khi biết Điều nào có chú thích nào, ký hiệu được xóa khỏi chữ.
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from experiments.data_processing.cat import cat
from experiments.data_processing.doc import chu_thich_word, doc_file
from experiments.data_processing.thong_tin import RE_NGAY, RE_SO_HIEU, so_hieu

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
    return {"so_hieu": so or Path(path).stem, "nhom": "vbhn", "bo_luat": goc, "ngay_hieu_luc_goc": ngay_goc,
            "luat_gop": gop, "ngay_ky": _ngay(*ky.groups()) if ky else None, "file": Path(path).name,
            "chu_thich": {k: ghi[k] for d in dieu for k in d["chu_thich"] if k in ghi}, "dieu": dieu}
