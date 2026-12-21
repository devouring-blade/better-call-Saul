"""Đọc và ghi file JSON của kho luật. Dữ liệu nằm ngoài module, ở data/ của dự án:

  data/input/                 file Word tải về (codes, amendments, guidance, consolidated)
  data/law_store/1_original   bộ luật gốc đã cắt, không bao giờ sửa
  data/law_store/2_proposals  lệnh sửa do agent đề xuất + trạng thái duyệt từng Điều
  data/law_store/3_store      kho chính thức = gốc + các đề xuất ĐÃ DUYỆT
  data/law_store/guidance     văn bản hướng dẫn và các Điều nó hướng dẫn
Mỗi văn bản một file, tên file là số hiệu (100/2015/QH13 -> 100-2015-QH13.json).
"""
from __future__ import annotations

import json
from pathlib import Path

DU_LIEU = Path(__file__).resolve().parents[2] / "data"
DAU_VAO = DU_LIEU / "input"
THU_MUC = DU_LIEU / "law_store"
GOC, DE_XUAT, KHO, HUONG_DAN = "1_original", "2_proposals", "3_store", "guidance"      # thư mục con, theo thứ tự chạy
CHO, DUYET, TU_CHOI = "cho", "duyet", "tu_choi"                                         # trạng thái duyệt của một Điều


def ghi(loai: str, du_lieu: dict) -> None:
    f = THU_MUC / loai / (du_lieu["so_hieu"].replace("/", "-") + ".json")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(du_lieu, ensure_ascii=False, indent=1), encoding="utf-8")


def doc(loai: str, so_hieu: str) -> dict | None:
    f = THU_MUC / loai / (so_hieu.replace("/", "-") + ".json")
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def tat_ca(loai: str) -> list[dict]:
    """Mọi file của một loại; văn bản sửa đổi xếp theo ngày hiệu lực."""
    ds = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((THU_MUC / loai).glob("*.json"))]
    return sorted(ds, key=lambda v: v.get("ngay_hieu_luc") or "")
