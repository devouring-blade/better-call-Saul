"""Bước 4: văn bản hướng dẫn (nghị quyết HĐTP...): gắn mỗi văn bản vào những Điều nó hướng dẫn. Chỉ bằng code.

Đọc các cụm "Điều 51 của Bộ luật Hình sự", "Điều 66 và Điều 106 của Bộ luật Hình sự số 100/2015/QH13",
"khoản 3 Điều 7 Bộ luật hình sự". Văn bản hướng dẫn dùng nguyên bản, không bị sửa.
Kết quả: data/law_store/guidance/<số hiệu>.json = thông tin + các Điều + huong_dan_cho {bộ luật: [số Điều]}.
"""
from __future__ import annotations

import re
from pathlib import Path

from law_builder import store
from law_builder.parse.docx_reader import doc_file
from law_builder.parse.metadata import lay_thong_tin
from law_builder.parse.splitter import cat

RE_TEN = re.compile(r"Bộ luật (Tố tụng hình sự|Tố tụng dân sự|Hình sự|Dân sự)(?: số (\d+/\d{4}/QH\d+)| năm (\d{4}))?", re.I)
RE_CAC_DIEU = re.compile(r"\b(?:các )?[Đđ]iều (\d+[a-zđ]?(?:\s*(?:,|và)\s*\d+[a-zđ]?)*)")
RE_NGAT = re.compile(r"[.;]\s|Nghị quyết|Luật (?!sửa)|Bộ luật|Pháp lệnh|Nghị định")


def lien_ket(vb: dict, cac_bo_luat: list[dict]) -> dict[str, list[str]]:
    """{số hiệu bộ luật: [số Điều được hướng dẫn]} đọc từ tên văn bản và toàn văn các Điều của nó."""
    theo_ten = {b["ten"].lower(): b["so_hieu"] for b in cac_bo_luat}
    out: dict[str, list[str]] = {}
    cac_doan = [vb["ten"] or ""] + [f"{d['tieu_de']}\n{d['noi_dung']}" for d in vb["dieu"]]
    for doan in cac_doan:
        for s in doan.split("\n"):
            for m in RE_TEN.finditer(s):
                ten, so_hieu, nam = m.groups()                   # "Hình sự", "100/2015/QH13" hoặc None, "2015" hoặc None
                bo = so_hieu or theo_ten.get(f"bộ luật {ten.lower()}")
                if bo not in theo_ten.values() or (nam and nam != bo.split("/")[1]):
                    continue                                     # bộ luật cũ (1999, 2005...) không có trong kho
                truoc = s[:m.start()]                            # các "Điều N" đứng ngay trước tên bộ luật, cùng vế câu
                dau = max((x.end() for x in RE_NGAT.finditer(truoc)), default=0)
                for x in RE_CAC_DIEU.finditer(truoc[dau:]):
                    for so in re.split(r"\s*(?:,|và)\s*", x.group(1)):
                        if so not in out.setdefault(bo, []):
                            out[bo].append(so)
    return out


def nap(thu_muc: str | Path) -> list[dict]:
    """Nạp mọi văn bản hướng dẫn trong thư mục."""
    cac_bo_luat, ds = store.tat_ca(store.GOC), []
    for f in sorted(Path(thu_muc).glob("*.docx")):
        dong = doc_file(f)
        vb = {**lay_thong_tin(dong), "file": f.name, "dieu": cat(dong)}
        vb["huong_dan_cho"] = lien_ket(vb, cac_bo_luat)
        store.ghi(store.HUONG_DAN, vb)
        ds.append(vb)
    return ds
