"""Bước 2: lấy thông tin chung của văn bản, chỉ bằng code (không LLM).

Ngày hiệu lực: lấy MỘT ngày chung cho cả văn bản, từ câu "... này có hiệu lực (thi hành) từ ngày ...".
Ngoại lệ ("trừ các quy định sau ...") cố ý bỏ qua: mọi Điều dùng chung ngày này.
Mục nào không đọc được thì để None, không đoán.
"""
from __future__ import annotations

import re
from datetime import date

LOAI = ["BỘ LUẬT", "LUẬT", "NGHỊ QUYẾT", "PHÁP LỆNH", "NGHỊ ĐỊNH", "THÔNG TƯ LIÊN TỊCH", "THÔNG TƯ",
        "QUYẾT ĐỊNH", "VĂN BẢN HỢP NHẤT"]
RE_SO_HIEU = re.compile(r"\d+/\d{4}/[A-ZĐ0-9]+(?:-[A-ZĐ0-9]+)*|\d+/VBHN-[A-ZĐ]+")
RE_NGAY = re.compile(r"ngày (\d{1,2}) tháng (\d{1,2}) năm (\d{4})")
# Câu phải MỞ ĐẦU bằng "<loại> này ... có hiệu lực" (bỏ câu "Bộ luật X số ... hết hiệu lực kể từ ngày Bộ luật này có hiệu lực").
# Nghị quyết HĐTP viết "Nghị quyết này đã được ... thông qua ngày ... và có hiệu lực thi hành kể từ ngày ...".
RE_CAU_HIEU_LUC = re.compile(r"^(?:\d+\.\s*)?(?:Bộ luật|Luật|Nghị quyết|Pháp lệnh|Nghị định|Thông tư|Quyết định) này\b.*?có hiệu lực",
                             re.I)
RE_TU_NGAY_KY = re.compile(r"(?:kể )?từ ngày (?:ký|ban hành|công bố|được .*thông qua)", re.I)


def _ngay(m: re.Match | None) -> date | None:
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def _viet_thuong(s: str) -> str:
    """'BỘ LUẬT TỐ TỤNG HÌNH SỰ' -> 'Bộ luật tố tụng hình sự' (giữ nguyên từ có số)."""
    s = " ".join(t if re.search(r"\d", t) else t.lower() for t in s.split())
    return s[:1].upper() + s[1:]


def so_hieu(dong: list[str]) -> str | None:
    for s in dong[:15]:
        if re.search(r"(?i)\bsố\s*:", s):
            m = RE_SO_HIEU.search(s)
            if m:
                return m.group(0)
    return None


def co_quan(dong: list[str]) -> str | None:
    """Các dòng đầu, trước quốc hiệu."""
    phan = []
    for s in dong[:6]:
        if s.upper().startswith(("CỘNG HÒA", "CỘNG HOÀ")) or re.search(r"(?i)số\s*:", s):
            break
        phan.append(s)
    return " ".join(phan) or None


RE_HET_TEN = re.compile(r"(?i)^(?:căn cứ|điều 1\b|chương i\b|phần thứ)|^(?:QUỐC HỘI|HỘI ĐỒNG|CHÍNH PHỦ|BỘ TRƯỞNG|ỦY BAN)")


def loai_va_ten(dong: list[str]) -> tuple[str | None, str | None]:
    """Dòng loại (BỘ LUẬT, NGHỊ QUYẾT...) và các dòng trích yếu ngay sau nó."""
    for i, s in enumerate(dong[:25]):
        if s in LOAI:
            phan = []
            for t in dong[i + 1:i + 5]:
                if RE_HET_TEN.search(t):
                    break
                phan.append(t)
            trich_yeu = " ".join(phan)
            if trich_yeu.isupper():
                trich_yeu = _viet_thuong(trich_yeu)
            trich_yeu = trich_yeu[:1].lower() + trich_yeu[1:]
            return _viet_thuong(s), f"{_viet_thuong(s)} {trich_yeu}".strip()
    return None, None


def ngay_ban_hanh(dong: list[str]) -> date | None:
    """'Hà Nội, ngày ...' ở đầu văn bản; luật của Quốc hội thì lấy 'thông qua ngày ...' ở cuối."""
    for s in dong[:20]:
        if "ngày" in s and re.match(r"^[^,]{2,30}, ngày", s):
            return _ngay(RE_NGAY.search(s))
    for s in reversed(dong):
        if "thông qua ngày" in s:
            return _ngay(RE_NGAY.search(s[s.index("thông qua ngày"):]))
    return None


def hieu_luc(dong: list[str], ban_hanh: date | None) -> tuple[date | None, str | None]:
    """(ngày hiệu lực chung, câu ghi ngày đó). Lấy câu cuối cùng dạng '... này có hiệu lực ...'."""
    for s in reversed(dong):
        m = RE_CAU_HIEU_LUC.match(s)
        if not m:
            continue
        sau = s[m.end():]
        d = _ngay(RE_NGAY.search(sau))
        if d:
            return d, s
        if RE_TU_NGAY_KY.search(sau):  # "có hiệu lực kể từ ngày ký"
            return ban_hanh, s
    return None, None


# Câu thay thế chuẩn: "[2.] Bộ luật dân sự số 33/2005/QH11 [và Luật số ...] hết hiệu lực kể từ ngày Bộ luật này có hiệu lực"
RE_CAU_THAY = re.compile(r"hết hiệu lực (?:thi hành )?(?:kể )?từ ngày (?:Bộ luật|Luật|Pháp lệnh|Nghị quyết|Nghị định) này có hiệu lực")
# Chỉ lấy số hiệu đứng ngay sau tên văn bản, mà tên đó mở đầu câu hoặc sau "và", ";", "theo"
# (bỏ "Nghị quyết số 109/2015/QH13 về việc thi hành Bộ luật Hình sự số 100/2015/QH13": bộ luật đó không bị thay).
RE_BI_THAY = re.compile(r"(?:^(?:\d+\.\s*)?|\bvà |; |\btheo )(?:Bộ luật|Luật|Pháp lệnh|Nghị quyết|Nghị định)(?:(?! số )[^,;]){0,60} số ("
                        + RE_SO_HIEU.pattern + ")")


def bi_thay_the(dong: list[str], so: str | None) -> list[str]:
    """Số hiệu các văn bản bị văn bản này thay thế (bộ luật cũ), đọc từ câu thay thế chuẩn."""
    out = []
    for s in dong:
        m = RE_CAU_THAY.search(s)
        if m:
            for x in RE_BI_THAY.findall(s[:m.start()].split("(sau đây gọi")[0]):
                if x != so and x not in out:
                    out.append(x)
    return out


def lay_thong_tin(dong: list[str]) -> dict:
    so = so_hieu(dong)
    loai, ten = loai_va_ten(dong)
    bh = ngay_ban_hanh(dong)
    hl, cau = hieu_luc(dong, bh)
    return {
        "so_hieu": so,
        "loai": loai,
        "ten": ten,
        "co_quan": co_quan(dong),
        "ngay_ban_hanh": bh.isoformat() if bh else None,
        "ngay_hieu_luc": hl.isoformat() if hl else None,
        "cau_hieu_luc": cau,
        "thay_the": bi_thay_the(dong, so),
    }
