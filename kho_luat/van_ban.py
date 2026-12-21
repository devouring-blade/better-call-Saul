"""Đọc văn bản luật: file -> dòng sạch -> thông tin chung -> cắt 7 cấp. Chỉ bằng code, không LLM.

  1. doc_file()       file .docx / .txt -> danh sách dòng đã chuẩn hóa
  2. lay_thong_tin()  số hiệu, tên, ngày ban hành, ngày hiệu lực (MỘT ngày chung cho cả văn bản)
  3. cat()            Phần / Chương / Mục / Tiểu mục / Điều / khoản / điểm
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from pathlib import Path



# ====================================================================================================
# 1. ĐỌC FILE
# ====================================================================================================

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_THAY = str.maketrans({"Ð": "Đ", "ð": "đ", " ": " ", "\t": " ", " ": " ", " ": " ",
                       " ": " ", "​": "", "﻿": "", "­": ""})
_RAC = re.compile(r"^(\d+|CÔNG BÁO/Số .*|[_\-–—=.*\s]{4,})$")  # số trang, dòng gạch


def _doan(goc, danh_dau: bool) -> list[str]:
    """Các đoạn văn của một phần XML Word. danh_dau: chỗ có chú thích Word ghi thành "[số]"."""
    out: list[str] = []
    for p in goc.iter(W + "p"):
        phan = [""]
        for el in p.iter():
            if el.tag == W + "t":
                phan[-1] += el.text or ""
            elif el.tag == W + "tab":
                phan[-1] += " "
            elif el.tag in (W + "br", W + "cr"):
                phan.append("")
            elif el.tag == W + "footnoteReference" and danh_dau:
                phan[-1] += f"[{el.get(W + 'id')}]"
        out.extend(phan)
    return out


def _dong_docx(path: Path, danh_dau: bool = False) -> list[str]:
    import docx  # python-docx

    return _doan(docx.Document(str(path)).element.body, danh_dau)


def chu_thich_word(path: str | Path) -> dict[str, str]:
    """{số: nội dung} các chú thích Word thật (footnotes.xml) của file .docx; không có thì rỗng."""
    import zipfile
    from xml.etree import ElementTree as ET

    with zipfile.ZipFile(path) as z:
        if "word/footnotes.xml" not in z.namelist():
            return {}
        goc = ET.fromstring(z.read("word/footnotes.xml"))
    return {fn.get(W + "id"): " ".join(s.strip() for s in _doan(fn, False) if s.strip())
            for fn in goc.iter(W + "footnote")}


def doc_file(path: str | Path, danh_dau_chu_thich: bool = False) -> list[str]:
    """Đọc file, trả về các dòng đã chuẩn hóa (NFC, gộp khoảng trắng, bỏ dòng rỗng và dòng rác)."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"không thấy file {path}")
    ext = path.suffix.lower()
    if ext == ".docx":
        tho = _dong_docx(path, danh_dau_chu_thich)
    elif ext == ".txt":
        tho = path.read_text(encoding="utf-8").split("\n")
    else:
        raise ValueError(f"chưa đọc được file {ext} (chỉ .docx, .txt)")
    out = []
    for s in tho:
        s = re.sub(r" {2,}", " ", unicodedata.normalize("NFC", s).translate(_THAY)).strip()
        if s and not _RAC.match(s):
            out.append(s)
    return out


# ====================================================================================================
# 2. THÔNG TIN CHUNG
# ====================================================================================================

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


# ====================================================================================================
# 3. BỘ CẮT
# ====================================================================================================

RE_PHAN = re.compile(r"^(?i:Phần thứ)\s+(.+)$")
RE_CHUONG = re.compile(r"^(?i:Chương)\s+([IVXLC]+[a-z]?)\b\.?\s*(.*)$")
RE_MUC = re.compile(r"^(?i:Mục)\s+(\d+[a-z]?|[IVXLC]+)(?=[.\s]|$)\.?\s*(.*)$")
RE_TIEU_MUC = re.compile(r"^(?i:Tiểu mục)\s+(\d+)\.?\s*(.*)$")   # chỉ Bộ luật Dân sự có
RE_DIEU = re.compile(r"^Điều\s+(\d+[a-zđ]?)\s*\.\s*(.*)$")
RE_KHOAN = re.compile(r"^(\d+[a-z]?)\.\s+(.+)$")
RE_DIEM = re.compile(r"^([a-zđ]\d*)\)\s+(.+)$")
# Hết phần nội dung: câu thông qua của Quốc hội, nơi nhận, chữ ký.
RE_HET_VAN_BAN = re.compile(r"^(?:(?:Bộ luật|Luật|Nghị quyết|Pháp lệnh) này (?:đã )?được Quốc hội|Nơi nhận|CHỦ TỊCH|TM\. )")


def _chu_hoa(s: str) -> bool:
    chu = [c for c in s if c.isalpha()]
    return bool(chu) and all(c.isupper() for c in chu)


def _mo_ngoac(s: str) -> bool:
    """Dòng mở một đoạn trích mà chưa đóng trên cùng dòng."""
    return s.startswith(("“", '"')) and not re.search(r"[”\"][.;,]*$", s[1:])


def _dong_ngoac(s: str) -> bool:
    return bool(re.search(r"[”\"][.;,]*$", s))


def cat(dong: list[str]) -> list[dict]:
    """Danh sách Điều; mỗi Điều: so, tieu_de, phan, chuong, muc, tieu_muc, noi_dung, khoan[{so, noi_dung, diem[{so, noi_dung}]}]."""
    ds: list[dict] = []
    phan = chuong = muc = tieu_muc = None
    cho = None          # 'phan' | 'chuong' | 'muc': dòng sau là tiêu đề của nó
    vua = None          # tiêu đề vừa gán (tiêu đề chữ hoa dài bị xuống dòng thì nối tiếp)
    dieu = khoan = diem = None
    trong_ngoac = False

    def noi(loai: str, s: str, cach: str = " - "):
        nonlocal phan, chuong, muc
        if loai == "phan":
            phan = f"{phan}{cach}{s}"
        elif loai == "chuong":
            chuong = f"{chuong}{cach}{s}"
        else:
            muc = f"{muc}{cach}{s}"

    def them_chu(s: str):
        """Dòng không đánh số: vào điểm / khoản / phần mở đầu của Điều đang đọc."""
        if diem is not None:
            diem["dong"].append(s)
        elif khoan is not None:
            khoan["dong"].append(s)
        elif dieu is not None:
            if not dieu["mo_dau"] and s[:1].islower():   # tiêu đề Điều bị xuống dòng
                dieu["tieu_de"] += " " + s
            else:
                dieu["mo_dau"].append(s)

    for s in dong:
        if trong_ngoac:
            them_chu(s)
            trong_ngoac = not _dong_ngoac(s)
            continue
        if dieu is not None and _mo_ngoac(s):
            them_chu(s)
            trong_ngoac = True
            continue
        if RE_HET_VAN_BAN.match(s):
            break
        if m := RE_PHAN.match(s):                   # mở Phần mới: xóa chương, mục đang đọc; tên Phần ở dòng sau
            phan = f"Phần thứ {m.group(1)}"
            chuong = muc = tieu_muc = dieu = None
            cho, vua = "phan", None
            continue
        if m := RE_CHUONG.match(s):
            chuong = f"Chương {m.group(1)}"
            muc = tieu_muc = dieu = None
            if m.group(2):                          # tên chương nằm cùng dòng
                noi("chuong", m.group(2))
                cho, vua = None, "chuong"
            else:                                   # tên chương ở dòng sau
                cho, vua = "chuong", None
            continue
        if m := RE_MUC.match(s):
            muc = f"Mục {m.group(1)}"
            tieu_muc = dieu = None
            if m.group(2):
                noi("muc", m.group(2))
                cho, vua = None, "muc"
            else:
                cho, vua = "muc", None
            continue
        if m := RE_TIEU_MUC.match(s):
            tieu_muc = f"Tiểu mục {m.group(1)} - {m.group(2)}"
            dieu = cho = vua = None
            continue
        if m := RE_DIEU.match(s):
            dieu = {"so": m.group(1), "tieu_de": m.group(2).strip(), "phan": phan, "chuong": chuong, "muc": muc,
                    "tieu_muc": tieu_muc, "mo_dau": [], "khoan": []}
            ds.append(dieu)
            khoan = diem = cho = vua = None
            continue
        if cho:
            noi(cho, s)
            vua, cho = cho, None
            continue
        if vua and dieu is None and _chu_hoa(s):
            noi(vua, s, " ")
            continue
        vua = None
        if dieu is None:
            continue    # quốc hiệu, căn cứ... trước Điều 1
        if m := RE_KHOAN.match(s):
            khoan, diem = {"so": m.group(1), "dong": [m.group(2)], "diem": []}, None
            dieu["khoan"].append(khoan)
        elif (m := RE_DIEM.match(s)) and khoan is not None:
            diem = {"so": m.group(1), "dong": [m.group(2)]}
            khoan["diem"].append(diem)
        else:
            them_chu(s)

    return [_gon(d) for d in ds]


def _gon(d: dict) -> dict:
    """Đổi danh sách dòng thành chữ, thêm noi_dung đầy đủ của Điều."""
    toan_bo = list(d.pop("mo_dau"))
    for k in d["khoan"]:
        toan_bo += [f"{k['so']}. {k['dong'][0]}", *k["dong"][1:]]
        k["noi_dung"] = "\n".join(k.pop("dong"))
        for p in k["diem"]:
            toan_bo += [f"{p['so']}) {p['dong'][0]}", *p["dong"][1:]]
            p["noi_dung"] = "\n".join(p.pop("dong"))
    d["noi_dung"] = "\n".join(toan_bo)
    return d


def kiem_tra(ds: list[dict]) -> list[str]:
    """Cảnh báo: số Điều trùng hoặc nhảy cóc (4 -> 4a -> 5 là bình thường)."""
    loi, truoc = [], 0
    da_co = set()
    for d in ds:
        if d["so"] in da_co:
            loi.append(f"Điều {d['so']} xuất hiện hai lần")
        da_co.add(d["so"])
        so = int(re.match(r"\d+", d["so"]).group())
        if so not in (truoc, truoc + 1):
            loi.append(f"sau Điều {truoc} là Điều {d['so']}")
        truoc = so
        if not d["noi_dung"]:
            loi.append(f"Điều {d['so']} không có nội dung")
    return loi
