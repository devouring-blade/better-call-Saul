"""Job cập nhật trạng thái hằng ngày (đặc tả 7.1). Chạy mỗi ngày lúc 00:05 giờ Việt Nam.

  python -m lawdata.query.job_trang_thai              # tính lại trang_thai theo hôm nay
  python -m lawdata.query.job_trang_thai --ngay 2026-01-01   # giả lập một ngày (kiểm thử)

Lập lịch trên Windows (Task Scheduler), ví dụ:
  schtasks /Create /SC DAILY /ST 00:05 /TN "phapluat_trang_thai" ^
    /TR "E:\\Work_Space\\better-call-Saul\\.venv\\Scripts\\python.exe -m lawdata.query.job_trang_thai"
valid_from / valid_to là nguồn sự thật: job chậm thì truy vấn theo ngày vẫn đúng.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date

from lawdata import db
from lawdata.thoi_gian import hom_nay

SQL = """
WITH moi AS (
  SELECT hash,
         CASE
           WHEN %(ngay)s < valid_from THEN 'chua_hieu_luc'
           WHEN valid_to IS NULL OR %(ngay)s < valid_to THEN 'hieu_luc'
           -- bai_bo chỉ khi cả Điều bị bãi bỏ: không có phiên bản nào bắt đầu sau phiên bản này
           WHEN lenh_ket_thuc->>'loai_lenh' = 'bai_bo' AND NOT EXISTS (
                SELECT 1 FROM {bang} s WHERE s.so_hieu = t.so_hieu AND s.so_dieu = t.so_dieu
                  AND s.valid_from >= t.valid_to AND s.hash <> t.hash) THEN 'bai_bo'
           ELSE 'het_hieu_luc'
         END AS tt
  FROM {bang} t)
UPDATE {bang} d SET trang_thai = moi.tt
FROM moi
WHERE d.hash = moi.hash AND d.trang_thai <> moi.tt
RETURNING d.hash
"""


def chay(ngay: date) -> dict[str, int]:
    out = {}
    with db.giao_dich() as conn:
        for bang in ("dieu_luat", "huong_dan"):
            ds = conn.execute(SQL.format(bang=bang), {"ngay": ngay}).fetchall()
            for r in ds:
                conn.execute("INSERT INTO su_kien (loai, bang, hash) VALUES ('doi_hieu_luc', %s, %s)", (bang, r["hash"]))
            out[bang] = len(ds)
    return out


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.query.job_trang_thai", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    p.add_argument("--ngay", type=date.fromisoformat)
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    ngay = a.ngay or hom_nay()
    kq = chay(ngay)
    print(f"[{db.ten_db()}] Ngày {ngay}: đổi trạng thái {kq['dieu_luat']} phiên bản Điều luật, {kq['huong_dan']} hướng dẫn.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
