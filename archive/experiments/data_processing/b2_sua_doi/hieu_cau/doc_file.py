"""Đọc file văn bản thành danh sách dòng (đặc tả mục 1.1).

Hỗ trợ DOCX (ưu tiên), TXT và HTML. Mỗi paragraph DOCX là một dòng; ngắt dòng mềm
(w:br) cũng tách dòng; w:tab thành khoảng trắng.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from experiments.data_processing.b2_sua_doi.hieu_cau.chuan_hoa import bo_chu_thich, chuan_hoa_cac_dong

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class LoiDocFile(Exception):
    """E00_FILE_KHONG_DOC_DUOC"""


def _dong_docx(path: Path) -> list[str]:
    import docx  # python-docx

    try:
        tai_lieu = docx.Document(str(path))
    except Exception as e:  # noqa: BLE001
        raise LoiDocFile(f"E00_FILE_KHONG_DOC_DUOC: {path}: {e}") from e
    out: list[str] = []
    for p in tai_lieu.element.body.iter(W + "p"):
        phan = [""]
        for el in p.iter():
            if el.tag == W + "t":
                phan[-1] += el.text or ""
            elif el.tag == W + "tab":
                phan[-1] += " "
            elif el.tag in (W + "br", W + "cr"):
                phan.append("")
        out.extend(phan)
    return out


def _dong_txt(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    # File TXT của bộ dữ liệu cũ có phần đầu mô tả, ngăn bằng dòng ====
    m = re.search(r"^={20,}\s*$", text, re.M)
    if m:
        text = text[m.end():]
    return text.split("\n")


def _dong_html(path: Path) -> list[str]:
    raw = path.read_bytes().decode("utf-8", errors="replace")
    raw = re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr|h\d)>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    return html.unescape(raw).split("\n")


def doc_dong(path: str | Path, bo_ky_hieu_chu_thich: bool = False) -> list[str]:
    """Đọc file, trả về danh sách dòng đã chuẩn hóa theo 3.1 (không còn dòng rỗng)."""
    path = Path(path)
    if not path.exists():
        raise LoiDocFile(f"E00_FILE_KHONG_DOC_DUOC: không thấy file {path}")
    ext = path.suffix.lower()
    if ext == ".docx":
        dong = _dong_docx(path)
    elif ext == ".txt":
        dong = _dong_txt(path)
    elif ext in (".html", ".htm"):
        dong = _dong_html(path)
    else:
        raise LoiDocFile(f"E00_FILE_KHONG_DOC_DUOC: định dạng {ext} chưa hỗ trợ ({path})")
    dong = chuan_hoa_cac_dong(dong)
    if bo_ky_hieu_chu_thich:
        dong = [d for d in (bo_chu_thich(x) for x in dong) if d]
    return dong
