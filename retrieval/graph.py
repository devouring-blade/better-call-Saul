"""Đồ thị dẫn chiếu giữa các Điều hiện hành: Điều A nhắc tới Điều B thì có cạnh hai chiều. Agent dùng để không sót
quy định đi kèm.

Bắt cả "Điều 51", "các điều 282, 299 và 304", "từ Điều 664 đến Điều 671". Mỗi lần nhắc thuộc về văn bản được gọi tên
ngay sau nó trong cùng câu: "của Bộ luật này" hoặc không gọi tên -> cùng bộ luật; "Bộ luật hình sự / tố tụng hình sự /
dân sự / tố tụng dân sự" -> bộ luật đó; "Luật ...", "Nghị định ..." -> văn bản ngoài kho, bỏ.
"""
from __future__ import annotations

import re
from collections import defaultdict

from retrieval.chunk import ma

CAU = re.compile(r"[.;\n]")
NHAC = re.compile(r"(?i)\bđiều\s+(\d+[a-z]?(?:\s*(?:,|và|hoặc|đến)\s*(?:điều\s+)?\d+[a-z]?)*)")
VAN_BAN = [   # thứ tự quan trọng: "tố tụng hình sự" phải xét trước "hình sự"
    (re.compile(r"(?i)bộ luật này"), "nay"),
    (re.compile(r"(?i)bộ luật tố tụng hình sự"), "BLTTHS"),
    (re.compile(r"(?i)bộ luật tố tụng dân sự"), "BLTTDS"),
    (re.compile(r"(?i)bộ luật hình sự"), "BLHS"),
    (re.compile(r"(?i)bộ luật dân sự"), "BLDS"),
    (re.compile(r"\b(Luật|Nghị định|Nghị quyết|Thông tư|Pháp lệnh|Hiến pháp|Bộ luật)\b"), None),
]


def _so_trong(cum: str) -> list[str]:
    """'282, 299 và 304' -> 3 số; '664 đến Điều 671' -> 664..671."""
    so = re.findall(r"\d+[a-z]?", cum)
    if re.search(r"(?i)đến", cum) and len(so) == 2 and so[0].isdigit() and so[1].isdigit() and 0 < int(so[1]) - int(so[0]) <= 50:
        return [str(i) for i in range(int(so[0]), int(so[1]) + 1)]
    return so


def dan_chieu_trong(cau: str, bo_cua_dieu: str) -> list[tuple[str, str]]:
    """Các (bộ luật, số Điều) được nhắc trong một câu."""
    ten = sorted((m.start(), i, m.end(), bo) for i, (mau, bo) in enumerate(VAN_BAN) for m in mau.finditer(cau))
    loc, het = [], -1          # bỏ tên bị chồng: "Bộ luật" của mẫu chung nằm trong "Bộ luật hình sự"
    for vt, _, cuoi, bo in ten:
        if vt >= het:
            loc.append((vt, bo))
            het = cuoi
    kq = []
    for m in NHAC.finditer(cau):
        bo = next((bo for vt, bo in loc if vt >= m.end()), "nay")
        if bo:
            kq += [(bo_cua_dieu if bo == "nay" else bo, so) for so in _so_trong(m.group(1))]
    return kq


def dung(ds_dieu: list[dict]) -> dict[str, set[str]]:
    """{mã Điều: tập Điều có dẫn chiếu với nó}."""
    co, g = {ma(d) for d in ds_dieu}, defaultdict(set)
    for d in ds_dieu:
        a = ma(d)
        for cau in CAU.split(d["noi_dung"] or ""):
            for bo, so in dan_chieu_trong(cau, d["bo_luat"]):
                b = f"{bo} - {so}"
                if b in co and b != a:
                    g[a].add(b)
                    g[b].add(a)
    return g
