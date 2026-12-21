"""Kho = các file JSON trong data_processing/data/, mỗi bước một thư mục:

  data/b1_goc/<số hiệu>.json         bộ luật gốc (thông tin + các Điều)
  data/b2_sua_doi/<số hiệu>.json     văn bản sửa đổi (thông tin + lệnh đọc được + chỉ dẫn không hiểu)
  data/b3_huong_dan/<số hiệu>.json   văn bản hướng dẫn (thông tin + các Điều + huong_dan_cho)
  data/b4_doi_chieu/<số VBHN>.json   kết quả chấm với một VBHN
  data/lich_su/<số hiệu>.json        lịch sử từng Điều của bộ luật sau khi áp sửa đổi

Thời điểm dùng chung: mọi Điều của một văn bản có hiệu lực từ ngày hiệu lực của văn bản; phần do một văn bản sửa đổi
viết lại có hiệu lực từ ngày hiệu lực của văn bản sửa đổi đó. Văn bản hết hiệu lực khi một văn bản khác trong kho
ghi nó trong thay_the ("... số X hết hiệu lực kể từ ngày ... này có hiệu lực") và đã tới ngày đó.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent / "data"
BUOC = ("b1_goc", "b2_sua_doi", "b3_huong_dan", "b4_doi_chieu")


def ten_file(so_hieu: str) -> str:
    return so_hieu.replace("/", "-").replace(" ", "_").replace("(", "").replace(")", "") + ".json"


def ghi(buoc: str, so_hieu: str, du_lieu) -> Path:
    f = THU_MUC / buoc / ten_file(so_hieu)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(du_lieu, ensure_ascii=False, indent=1), encoding="utf-8")
    xoa_bo_nho()
    return f


def xoa_bo_nho() -> None:
    tat_ca.cache_clear()
    lich_su.cache_clear()


def _doc(f: Path):
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


@lru_cache(maxsize=None)
def tat_ca(buoc: str) -> tuple[dict, ...]:
    return tuple(_doc(f) for f in sorted((THU_MUC / buoc).glob("*.json")))


def doc(buoc: str, so_hieu: str) -> dict | None:
    return _doc(THU_MUC / buoc / ten_file(so_hieu))


def het_hieu_luc_tu(so_hieu: str) -> str | None:
    """Ngày văn bản này bị một văn bản khác trong kho thay thế (None nếu chưa)."""
    ngay = [vb["ngay_hieu_luc"] for b in ("b1_goc", "b2_sua_doi", "b3_huong_dan") for vb in tat_ca(b)
            if so_hieu in vb.get("thay_the", []) and vb.get("ngay_hieu_luc")]
    return min(ngay) if ngay else None


def dung_lich_su(so_hieu: str) -> dict | None:
    """Áp mọi văn bản sửa đổi trong kho vào bộ luật gốc rồi lưu lịch sử Điều."""
    from experiments.data_processing.b2_sua_doi.ap_dung import ap
    goc = doc("b1_goc", so_hieu)
    if not goc or not goc.get("ngay_hieu_luc"):
        return None
    ls, loi = ap(goc, list(tat_ca("b2_sua_doi")), het_hieu_luc=het_hieu_luc_tu(so_hieu))
    kq = {"so_hieu": so_hieu, "loi_ap": loi, "dieu": ls}
    f = THU_MUC / "lich_su" / ten_file(so_hieu)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(kq, ensure_ascii=False, indent=1), encoding="utf-8")
    lich_su.cache_clear()
    return kq


@lru_cache(maxsize=None)
def lich_su(so_hieu: str) -> dict:
    return _doc(THU_MUC / "lich_su" / ten_file(so_hieu)) or {"so_hieu": so_hieu, "loi_ap": [], "dieu": {}}
