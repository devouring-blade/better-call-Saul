"""Đọc file .docx / .txt thành danh sách dòng chữ sạch (bỏ số trang, dòng gạch, ký tự lạ).

  doc_file()        file -> các dòng
  chu_thich_word()  các chú thích cuối trang của file Word (văn bản hợp nhất dùng)
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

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
