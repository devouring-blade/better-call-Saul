"""Sao lưu và khôi phục DB (pg_dump / pg_restore chạy trong container phapluat_db).

  python -m lawdata.nen.sao_luu tao [--db thu] [--ghi-chu "trước khi sửa X"]   # tạo bản sao lưu
  python -m lawdata.nen.sao_luu ds                                               # liệt kê bản sao lưu
  python -m lawdata.nen.sao_luu khoi_phuc --file sao_luu/phapluat_20261202-0800.dump --db thu --dong-y

Bản sao lưu nằm ở thư mục sao_luu/ (không đưa lên git), mỗi DB giữ GIU_LAI bản mới nhất.
Các lệnh xóa / dựng lại DB chính (quan_tri reset, dung_lai --dong-y, chay_thu --db chinh) tự sao lưu trước khi chạy.
Khôi phục ghi đè toàn bộ DB đích, nên bắt buộc --dong-y; DB đích cũng được sao lưu trước khi ghi đè.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict

from lawdata.nen import config, db

THU_MUC = config.GOC_DU_AN / "sao_luu"
CONTAINER = "phapluat_db"
GIU_LAI = 10


class LoiSaoLuu(Exception):
    pass


def _ten_csdl() -> tuple[str, str]:
    d = conninfo_to_dict(db.dsn())
    return d.get("dbname", "phapluat"), d.get("user", "phapluat")


def _docker() -> str:
    exe = shutil.which("docker")
    if not exe:
        raise LoiSaoLuu("không tìm thấy lệnh docker")
    return exe


def tao(ghi_chu: str = "") -> Path:
    """pg_dump định dạng custom (-Fc) ra sao_luu/<db>_<thời điểm>[_<ghi chú>].dump; xóa bản cũ quá GIU_LAI."""
    ten, user = _ten_csdl()
    THU_MUC.mkdir(exist_ok=True)
    duoi = ("_" + "".join(c if c.isalnum() else "-" for c in ghi_chu)[:40]) if ghi_chu else ""
    f = THU_MUC / f"{ten}_{datetime.now().strftime('%Y%m%d-%H%M%S')}{duoi}.dump"
    with open(f, "wb") as out:
        r = subprocess.run([_docker(), "exec", CONTAINER, "pg_dump", "-U", user, "-Fc", ten], stdout=out,
                           stderr=subprocess.PIPE)
    if r.returncode != 0 or f.stat().st_size == 0:
        f.unlink(missing_ok=True)
        raise LoiSaoLuu(f"pg_dump lỗi: {r.stderr.decode('utf-8', 'replace').strip()}")
    for cu in ds(ten)[GIU_LAI:]:
        cu.unlink()
    return f


def ds(ten: str | None = None) -> list[Path]:
    """Bản sao lưu, mới nhất trước (của một DB nếu có ten)."""
    if not THU_MUC.exists():
        return []
    mau = f"{ten}_*.dump" if ten else "*.dump"
    if ten:  # 'phapluat_*' cũng khớp 'phapluat_test_*': lọc đúng tên
        return sorted((p for p in THU_MUC.glob(mau) if p.name[len(ten) + 1:len(ten) + 2].isdigit()), reverse=True)
    return sorted(THU_MUC.glob(mau), key=lambda p: p.stat().st_mtime, reverse=True)


def khoi_phuc(file: Path) -> Path:
    """Sao lưu DB đích rồi ghi đè nó bằng bản sao lưu (pg_restore --clean). Trả bản sao lưu vừa tạo của DB đích."""
    if not file.exists():
        raise LoiSaoLuu(f"không có file {file}")
    truoc = tao("truoc-khoi-phuc")
    ten, user = _ten_csdl()
    with open(file, "rb") as vao:
        r = subprocess.run([_docker(), "exec", "-i", CONTAINER, "pg_restore", "-U", user, "-d", ten, "--clean",
                            "--if-exists", "--no-owner", "--single-transaction"], stdin=vao, stderr=subprocess.PIPE)
    if r.returncode != 0:
        raise LoiSaoLuu(f"pg_restore lỗi (DB đích không đổi nhờ --single-transaction; bản trước đó: {truoc.name}): "
                        f"{r.stderr.decode('utf-8', 'replace').strip()[:500]}")
    return truoc


def tu_sao_luu_neu_chinh(ly_do: str) -> Path | None:
    """Gọi trước lệnh xóa / dựng lại: sao lưu nếu đang ở DB chính. Không sao lưu được thì DỪNG (raise)."""
    if db.ten_db() != "chinh":
        return None
    f = tao(ly_do)
    print(f"[chinh] Đã sao lưu trước khi {ly_do}: {f.relative_to(config.GOC_DU_AN)}")
    return f


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.nen.sao_luu", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    sp = p.add_subparsers(dest="cmd", required=True)
    x = sp.add_parser("tao"); x.add_argument("--ghi-chu", default="")
    sp.add_parser("ds")
    x = sp.add_parser("khoi_phuc"); x.add_argument("--file", required=True); x.add_argument("--dong-y", action="store_true")
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    try:
        if a.cmd == "tao":
            f = tao(a.ghi_chu)
            print(f"[{db.ten_db()}] Đã sao lưu: {f.relative_to(config.GOC_DU_AN)} ({f.stat().st_size / 1e6:.1f} MB)")
        elif a.cmd == "ds":
            for f in ds():
                print(f"  {f.name:60s} {f.stat().st_size / 1e6:7.1f} MB")
        elif a.cmd == "khoi_phuc":
            ten, _ = _ten_csdl()
            if not a.dong_y:
                print(f"Khôi phục sẽ GHI ĐÈ toàn bộ DB {ten} ({db.ten_db()}). Chạy lại với --dong-y để xác nhận.")
                return 1
            truoc = khoi_phuc(Path(a.file))
            print(f"[{db.ten_db()}] Đã khôi phục từ {a.file}. Bản trước khi khôi phục: {truoc.name}")
    except LoiSaoLuu as e:
        print(f"LỖI: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
