"""Kiểm thử tích hợp (đặc tả 9.3) trên DB THỬ: chạy toàn bộ chuỗi tự động rồi đối chiếu VBHN.

  python -m lawdata.chay_thu              # reset DB thử, nạp 4 bộ luật, xử lý + TỰ DUYỆT mọi văn bản, đối chiếu VBHN
  python -m lawdata.chay_thu --khong-reset

LUÔN chạy trên DB thử (phapluat_test). DB chính không bị đụng tới: ở DB chính, mọi đề xuất phải
do người duyệt (python -m lawdata.amendments.duyet hoặc trang web).

Lệnh nhập tay đã chuẩn bị sẵn nằm trong examples/nhap_tay/*.json: {"so_hieu_nguon", "vi_tri", "lenh": [...]}.
"""
from __future__ import annotations

import argparse
import sys
import time

from lawdata.nen import db, quan_tri
from lawdata.dung_lai import DuyetTatCa, chay_chuoi, doi_chieu_tat_ca


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.chay_thu", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--khong-reset", action="store_true")
    p.add_argument("--db", choices=["thu", "chinh"], default="thu",
                   help="mặc định DB thử; 'chinh' = nạp sẵn toàn bộ vào DB chính (cần --dong-y vì sẽ XÓA SẠCH DB chính)")
    p.add_argument("--dong-y", action="store_true")
    a = p.parse_args(argv)
    if a.db == "chinh" and not a.dong_y and not a.khong_reset:
        print("Lệnh này XÓA SẠCH DB chính rồi nạp lại toàn bộ (tự duyệt). Chạy lại với --dong-y để xác nhận.")
        return 1
    db.chon_db(a.db)
    t0 = time.time()
    if not a.khong_reset:
        from lawdata.nen.sao_luu import LoiSaoLuu, tu_sao_luu_neu_chinh
        try:
            tu_sao_luu_neu_chinh("chay-thu")
        except LoiSaoLuu as e:
            print(f"LỖI: không sao lưu được DB chính nên KHÔNG xóa: {e}")
            return 1
        quan_tri.xoa_het()
        quan_tri.tao_bang()
    with db.ket_noi() as conn:
        chay_chuoi(conn, DuyetTatCa())
        doi_chieu_tat_ca(conn)
    print(f"\nXong trong {time.time() - t0:.0f} giây. Chi tiết từng Điều: trang web Benchmark VBHN (/benchmark)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
