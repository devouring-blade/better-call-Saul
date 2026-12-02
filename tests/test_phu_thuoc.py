"""Quy tắc phụ thuộc giữa các thư mục của lawdata/ (docs: thiết kế các cổng nạp).

Thư mục ở hàng trên được import thư mục ở hàng dưới, không import ngược lên. Cùng hàng thì được.
File ở gốc lawdata/ (dung_lai.py, chay_thu.py) điều phối mọi cổng nên được import tất cả.
"""
import ast
from pathlib import Path

LAWDATA = Path(__file__).resolve().parent.parent / "lawdata"
TANG = ["cong", "kiem_chung", "duyet", "ap_lenh", "truy_van", "doc", "nen"]  # trên -> dưới
HANG = {t: i for i, t in enumerate(TANG)}


def _dich(node) -> list[str]:
    """Các thư mục con của lawdata mà một câu import trỏ tới."""
    out = []
    if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("lawdata"):
        phan = node.module.split(".")
        if len(phan) >= 2:
            out.append(phan[1])
        else:  # from lawdata import x, y
            out += [a.name for a in node.names]
    elif isinstance(node, ast.Import):
        out += [a.name.split(".")[1] for a in node.names if a.name.startswith("lawdata.")]
    return out


def test_khong_import_nguoc_len():
    vi_pham = []
    for tang in TANG:
        thu_muc = LAWDATA / tang
        if not thu_muc.exists():
            continue
        for f in thu_muc.rglob("*.py"):
            for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                for d in _dich(node):
                    if d not in HANG:
                        if d in ("dung_lai", "chay_thu"):
                            vi_pham.append(f"{f.relative_to(LAWDATA)} import lawdata.{d} (file điều phối)")
                        continue
                    if HANG[d] < HANG[tang]:
                        vi_pham.append(f"{f.relative_to(LAWDATA)} ({tang}) import lawdata.{d}")
    assert not vi_pham, "Import ngược tầng:\n" + "\n".join(sorted(set(vi_pham)))
