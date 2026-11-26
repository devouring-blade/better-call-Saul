"""Đọc nguon.yaml (đặc tả mục 1.2) và xác định cơ quan ban hành từ số hiệu (mục 1.3)."""
from __future__ import annotations

import glob
import re
from functools import lru_cache
from pathlib import Path

import yaml

GOC_DU_AN = Path(__file__).resolve().parent.parent
FILE_NGUON = Path(__file__).resolve().parent / "nguon.yaml"


@lru_cache(maxsize=1)
def doc_nguon() -> dict:
    with open(FILE_NGUON, encoding="utf-8") as f:
        return yaml.safe_load(f)


def duong_dan(mau: str) -> Path:
    """Giải đường dẫn (cho phép *) tương đối với gốc dự án; phải khớp đúng 1 file."""
    p = GOC_DU_AN / mau
    if "*" not in mau:
        return p
    ds = sorted(glob.glob(str(p)))
    if len(ds) != 1:
        raise FileNotFoundError(f"Mẫu {mau!r} khớp {len(ds)} file (cần đúng 1): {ds[:3]}")
    return Path(ds[0])


def tim(nhom: str, so_hieu: str) -> dict:
    for vb in doc_nguon().get(nhom) or []:
        if vb["so_hieu"] == so_hieu:
            return vb
    raise KeyError(f"Không có {so_hieu!r} trong nhóm {nhom!r} của nguon.yaml")


# --- 1.3 Cơ quan ban hành từ đuôi số hiệu ---
THAM_QUYEN = [
    (re.compile(r"/QH\d+$"), "Quốc hội", "dieu_luat"),
    (re.compile(r"/NQ-HĐTP$"), "Hội đồng Thẩm phán TANDTC", "huong_dan"),
    (re.compile(r"/VBHN-VPQH"), "Văn phòng Quốc hội (hợp nhất)", None),
    (re.compile(r"/AL$"), "Án lệ", None),
]


def co_quan(so_hieu: str) -> tuple[str, str | None]:
    """Trả (tên cơ quan, bảng được sửa). Không khớp -> E09."""
    for mau, ten, bang in THAM_QUYEN:
        if mau.search(so_hieu):
            return ten, bang
    raise ValueError(f"E09_KHONG_DU_THAM_QUYEN: không xác định được cơ quan ban hành của {so_hieu}")
