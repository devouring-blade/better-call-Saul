"""Bước 2: câu trả lời mẫu → nhãn truy xuất: các Điều của 4 bộ luật 2015 được trích, dạng "BLHS - 173".

Quy tắc:
- "Điều N [, và, hoặc ... Điều M] [của] <tên văn bản>": các Điều đó thuộc văn bản đứng ngay sau.
- Không có tên văn bản ngay sau ("tại Điều 248)", "điều 351,") hoặc "Bộ luật này": lấy văn bản được nhắc gần nhất phía trước.
- Chỉ giữ BLHS, BLTTHS, BLDS, BLTTDS bản 2015. Bộ luật cũ (năm < 2015) và văn bản khác (nghị quyết, luật, nghị định...) bỏ.
- Bỏ qua chữ nằm trong ngoặc kép “...”: đó là lời trích luật, "Điều N" trong đó không phải chỗ người trả lời viện dẫn.
- Chỉ lấy đến Điều, gộp trùng, giữ thứ tự xuất hiện.
"""
from __future__ import annotations

import re

SO_HIEU = {"BLHS": "100/2015/QH13", "BLTTHS": "101/2015/QH13", "BLDS": "91/2015/QH13", "BLTTDS": "92/2015/QH13"}

# Tên văn bản. Thứ tự quan trọng: tố tụng trước, vì "Bộ luật Tố tụng hình sự" cũng chứa "hình sự".
_BO_LUAT = [
    ("BLTTHS", r"(?:Bộ [Ll]uật|BL)\s*[Tt]ố\s+[Tt]ụng\s+[Hh]ình\s+[Ss]ự|BLTTHS"),
    ("BLTTDS", r"(?:Bộ [Ll]uật|BL)\s*[Tt]ố\s+[Tt]ụng\s+[Dd]ân\s+[Ss]ự|BLTTDS"),
    ("BLHS", r"Bộ [Ll]uật\s+[Hh]ình\s+[Ss]ự|BLHS"),
    ("BLDS", r"Bộ [Ll]uật\s+[Dd]ân\s+[Ss]ự|BLDS"),
    ("NAY", r"Bộ [Ll]uật này"),
    ("KHAC", r"Bộ [Ll]uật|Luật|Nghị quyết|Nghị định|Thông tư|Pháp lệnh|Hiến pháp|Quyết định|Công văn|Hướng dẫn|"
             r"Văn bản|Án lệ|Công ước|Điều lệ|NQ|NĐ|TT|BLLĐ|LHNGĐ|Luật [A-ZĐ]"),
]
TEN = re.compile("|".join(f"(?P<{k}>{p})" for k, p in _BO_LUAT))
NAM = re.compile(r"\s*(?:\(\w+\)\s*)?(?:năm\s+|số\s+\S+\s+)?(\d{4})\b")

SO = r"\d+(?:[a-z](?![^\W\d_]))?(?![^\W\d_])"   # 217a được; "2sp" (lỗi gõ) thì bỏ
CHUOI_DIEU = re.compile(
    rf"[Đđ]iều\s+({SO})"
    rf"((?:\s*(?:,|;|và|hoặc|hay|đến|tới|-)\s*(?:các\s+)?(?:(?:điểm|khoản)\s+[\wđ]+\s*,?\s*)*(?:[Đđ]iều\s+)?{SO}\b)*)")
SAU_DIEU = re.compile(r"\s*[.,\-–]?\s*\(?\s*(?:của\s+|tại\s+|thuộc\s+|trong\s+)?")
TOI_SAU = re.compile(r"\s*[.:\-–]?\s*Tội\b")
NGOAC = re.compile(r"“[^”]{0,3000}”")


def _ten_tai(van_ban: str, i: int) -> tuple[str, int] | None:
    """Văn bản tên đứng đúng ở vị trí i → (mã, vị trí hết tên)."""
    m = TEN.match(van_ban, i)
    return (m.lastgroup, m.end()) if m else None


def _ma(van_ban: str, ten: str, het: int) -> str:
    """Mã bộ luật, hoặc KHAC nếu là bộ luật cũ (năm < 2015)."""
    if ten in SO_HIEU and (m := NAM.match(van_ban, het)) and int(m[1]) < 2015:
        return "KHAC"
    return ten


def rut_nhan(tra_loi: str, cau_hoi: str = "") -> list[str]:
    """Trả về các nhãn dạng 'BLHS - 173'."""
    # Câu hỏi đặt trước làm ngữ cảnh (để biết "Điều N" trơn thuộc bộ luật nào); chỉ rút nhãn từ câu trả lời.
    van_ban = NGOAC.sub(lambda m: " " * len(m[0]), cau_hoi + "\n" + tra_loi)
    bat_dau = len(cau_hoi) + 1
    # Mọi chỗ nhắc tên văn bản, theo vị trí: để tìm "văn bản gần nhất phía trước".
    cac_ten = [(m.start(), _ma(van_ban, m.lastgroup, m.end())) for m in TEN.finditer(van_ban)]
    nhan = []
    for m in CHUOI_DIEU.finditer(van_ban, bat_dau):
        so = [m[1]] + re.findall(rf"(?<![\wđ])({SO})\b", re.sub(r"(?:điểm|khoản)\s+[\wđ]+", "", m[2]))
        so = [s.lstrip("0") or s for s in so]   # "Điều 01" → "1"
        if re.search(r"đến|tới", m[2]) and len(so) == 2 and so[0].isdigit() and so[1].isdigit() \
                and 0 < int(so[1]) - int(so[0]) <= 10:
            so = [str(n) for n in range(int(so[0]), int(so[1]) + 1)]
        sau = SAU_DIEU.match(van_ban, m.end()).end()
        if t := _ten_tai(van_ban, sau):
            ma = _ma(van_ban, *t)
        elif TOI_SAU.match(van_ban, m.end()) or (van_ban[m.start() - 1] == "(" and "Tội" in van_ban[max(0, m.start() - 80):m.start()]):
            ma = "BLHS"   # "Điều 134: Tội cố ý gây thương tích", "Tội trộm cắp tài sản (Điều 173)"
        else:
            ma = "NAY"
        if ma == "NAY":   # tìm văn bản gần nhất phía trước (bỏ qua "Bộ luật này")
            truoc = [c for vt, c in cac_ten if vt < m.start() and c != "NAY"]
            ma = truoc[-1] if truoc else "KHAC"
        if ma in SO_HIEU:
            nhan += [f"{ma} - {s}" for s in so]
    return list(dict.fromkeys(nhan))
