"""Một file -> văn bản: thông tin chung + danh sách Điều + cảnh báo. Dùng cho bước 1, 2, 3."""
from __future__ import annotations

from pathlib import Path

from experiments.data_processing.cat import cat, kiem_tra
from experiments.data_processing.doc import doc_file
from experiments.data_processing.thong_tin import lay_thong_tin


def doc_van_ban(path: str | Path) -> tuple[dict, list[str]]:
    """(văn bản, các dòng chữ). Chưa lưu."""
    dong = doc_file(path)
    vb = lay_thong_tin(dong)
    vb["file"] = Path(path).name
    vb["dieu"] = cat(dong)
    vb["canh_bao"] = kiem_tra(vb["dieu"]) + [f"không đọc được {k}" for k in ("so_hieu", "ten", "ngay_hieu_luc")
                                             if not vb[k]]
    return vb, dong


def cac_file(*duong_dan: str | Path) -> list[Path]:
    """Các file đưa vào: file, hoặc mọi file .docx / .txt nằm ngay trong thư mục (không vào thư mục con)."""
    out = []
    for p in map(Path, duong_dan):
        out += sorted(x for x in p.glob("*") if x.suffix.lower() in (".docx", ".txt")) if p.is_dir() else [p]
    return out
