"""Liệt kê văn bản sửa đổi theo thứ tự phải xử lý (ngày hiệu lực sớm nhất), kèm trạng thái trong DB.

  python -m lawdata.amendments.thu_tu
"""
from __future__ import annotations

import argparse
import sys

from lawdata.nen import config, db
from lawdata.amendments.xu_ly_sua_doi import ngay_hieu_luc_som_nhat


def danh_sach(nhom: str = "van_ban_sua_doi") -> list[dict]:
    """Văn bản sửa đổi theo thứ tự xử lý. nhom = van_ban_sua_doi (luật sửa bộ luật)
    hoặc nghi_quyet_hdtp_sua_doi (nghị quyết HĐTP sửa nghị quyết HĐTP)."""
    out = []
    for vb in config.doc_nguon().get(nhom) or []:
        try:
            ngay = ngay_hieu_luc_som_nhat(vb["so_hieu"])
            loi = None
        except Exception as e:  # noqa: BLE001
            ngay, loi = None, str(e)[:120]
        out.append({**vb, "ngay": ngay, "loi_doc": loi})
    out.sort(key=lambda x: (x["ngay"] is None, x["ngay"] or 0, x["so_hieu"]))
    return out


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.amendments.thu_tu")
    db.them_tham_so_db(p)
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    with db.ket_noi() as conn:
        if not conn.execute("SELECT to_regclass('van_ban_sua_doi') AS t").fetchone()["t"]:
            print(f"[{db.ten_db()}] Chưa có bảng. Chạy trước: python -m lawdata.nen.quan_tri tao_bang")
            return 1
        tt = {r["so_hieu"]: r["trang_thai_xu_ly"] for r in conn.execute(
            "SELECT so_hieu, trang_thai_xu_ly FROM van_ban_sua_doi").fetchall()}
        bl = {r["so_hieu"] for r in conn.execute("SELECT so_hieu FROM bo_luat").fetchall()}
    print(f"[{db.ten_db()}] Bộ luật đã nạp: {sorted(bl) or 'chưa có'}")
    print(f"{'#':>2}  {'Số hiệu':15s} {'Hiệu lực':10s}  {'Bộ luật đích':32s} Trạng thái")
    for i, x in enumerate(danh_sach(), 1):
        print(f"{i:>2}  {x['so_hieu']:15s} {str(x['ngay'] or '?'):10s}  {', '.join(x.get('bo_luat', [])):32s} "
              f"{tt.get(x['so_hieu'], 'chưa nạp')}{'  LỖI ĐỌC: ' + x['loi_doc'] if x['loi_doc'] else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
