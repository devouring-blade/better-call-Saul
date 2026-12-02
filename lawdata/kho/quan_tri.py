"""Quản trị DB: tạo bảng, xóa sạch làm lại, xem số dòng từng bảng.

  python -m lawdata.kho.quan_tri tao_bang
  python -m lawdata.kho.quan_tri reset --db thu --dong-y     # xóa SẠCH mọi bảng rồi tạo lại (bắt buộc ghi rõ --db;
                                                        # DB chính được tự sao lưu trước, xem lawdata/kho/sao_luu.py)
  python -m lawdata.kho.quan_tri trang_thai
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from lawdata.kho import db

BANG = ["job_lan_chay", "duyet_da_luu", "su_kien", "de_xuat", "chi_dan", "van_ban_hop_nhat", "an_le", "huong_dan",
        "nghi_quyet_hdtp", "van_ban_sua_doi", "dieu_luat", "bo_luat"]


def tao_bang() -> None:
    sql = (Path(__file__).parent / "schema.sql").read_text(encoding="utf-8")
    with db.giao_dich() as conn:
        conn.execute(sql)


def xoa_het() -> None:
    with db.giao_dich() as conn:
        conn.execute("DROP TABLE IF EXISTS " + ", ".join(BANG) + " CASCADE")


def dem_dong() -> dict[str, int]:
    out = {}
    with db.ket_noi() as conn:
        for b in reversed(BANG):
            r = conn.execute("SELECT to_regclass(%s) AS t", (b,)).fetchone()
            out[b] = conn.execute(f"SELECT count(*) AS n FROM {b}").fetchone()["n"] if r["t"] else -1
    return out


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.kho.quan_tri")
    db.them_tham_so_db(p)
    p.add_argument("lenh", choices=["tao_bang", "reset", "trang_thai"])
    p.add_argument("--dong-y", action="store_true", help="xác nhận xóa sạch khi reset")
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    if a.lenh == "tao_bang":
        tao_bang()
        print(f"[{db.ten_db()}] Đã tạo bảng (bảng đã có thì giữ nguyên).")
    elif a.lenh == "reset":
        import os
        if not a.db and not os.environ.get("DULIEU_DSN"):
            print("Reset phải ghi rõ DB: --db thu (DB thử) hoặc --db chinh (DB chính). Không có mặc định để tránh xóa nhầm.")
            return 1
        if not a.dong_y:
            print(f"Reset sẽ XÓA SẠCH mọi dữ liệu của DB {db.ten_db()}. Chạy lại với --dong-y để xác nhận.")
            return 1
        from lawdata.kho.sao_luu import LoiSaoLuu, tu_sao_luu_neu_chinh
        try:
            tu_sao_luu_neu_chinh("reset")
        except LoiSaoLuu as e:
            print(f"LỖI: không sao lưu được DB chính nên KHÔNG reset: {e}")
            return 1
        xoa_het()
        tao_bang()
        print(f"[{db.ten_db()}] Đã xóa sạch và tạo lại toàn bộ bảng.")
    print(f"\n[{db.ten_db()}] Số dòng mỗi bảng:")
    for b, n in dem_dong().items():
        print(f"  {b:18s} {'(chưa tạo)' if n < 0 else n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
