"""Bước 3: sửa tay các nhãn mà nhan.py gán nhầm bộ luật, đã đọc câu trả lời để xác nhận.

Mỗi câu: {nhãn sai: nhãn đúng}; None = Điều đó thuộc văn bản khác, bỏ nhãn.
"""
from __future__ import annotations

SUA = {
    "DS-0274": {"BLDS - 74": None},                       # Luật Hôn nhân và gia đình 2014
    "DS-0292": {"BLDS - 32": None},                       # Luật Hôn nhân và gia đình 2014
    "DS-0321": {"BLDS - 132": None},                      # Luật Nhà ở 2014
    "DS-0324": {"BLDS - 8": None},                        # Quy chế tiền tiết kiệm, QĐ 1160/2004/QĐ-NHNN
    "VM-0151": {"BLHS - 48": None, "BLHS - 248": None, "BLHS - 249": None},   # BLHS 1999, theo Nghị quyết 01/2010
    "HS-0087": {"BLDS - 62": None},                       # BLTTHS 2015, đã có nhãn BLTTHS - 62
    "HS-0120": {"BLHS - 1": None},                        # "khoản 1", không phải Điều 1
    "HS-0198": {"BLHS - 1": None},                        # Luật sửa đổi BLHS 2017
    "HS-0199": {"BLHS - 2": None},                        # Luật sửa đổi BLHS 2017
    "HS-0207": {"BLHS - 2": None},                        # Luật sửa đổi BLHS 2017
    "HS-0291": {"BLHS - 48": None},                       # BLHS 1999
    "HS-0314": {"BLHS - 104": "BLHS - 141"},              # gõ nhầm, đoạn trích là Điều 141
    "HS-0367": {"BLHS - 73": "BLHS - 173"},               # gõ nhầm, đoạn trích là Điều 173
    "TV-0339": {"BLHS - 4": None, "BLHS - 5": None},      # Quy định 183-QĐ/TW năm 2024
    "TV-0408": {"BLHS - 7": "BLHS - 27"},                 # gõ nhầm, đoạn trích là Điều 27
    "TV-0442": {"BLHS - 2": None},                        # Luật sửa đổi BLHS 2017
    "TV-0489": {"BLHS - 93": None, "BLHS - 98": None, "BLHS - 100": None, "BLHS - 104": None},   # BLHS 1999
}


def sua_nhan(id_cau: str, nhan: list[str]) -> list[str]:
    sua = SUA.get(id_cau, {})
    if thieu := set(sua) - set(nhan):      # dữ liệu gốc hoặc nhan.py đã đổi: bảng trên không còn khớp
        raise ValueError(f"{id_cau}: không thấy nhãn cần sửa {sorted(thieu)}, xem lại SUA")
    return list(dict.fromkeys(m for n in nhan if (m := sua.get(n, n))))
