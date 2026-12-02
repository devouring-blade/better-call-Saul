"""Kết nối Postgres. Chọn DB bằng --db chinh|thu hoặc biến môi trường DULIEU_DSN."""
from __future__ import annotations

import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb  # noqa: F401  (dùng ở module khác)

DSN = {
    "chinh": "postgresql://phapluat:phapluat@localhost:5433/phapluat",
    "thu": "postgresql://phapluat:phapluat@localhost:5433/phapluat_test",
}
_db_hien_tai = os.environ.get("DULIEU_DB", "chinh")


def chon_db(ten: str) -> None:
    global _db_hien_tai
    if ten not in DSN:
        raise ValueError(f"--db phải là một trong {list(DSN)}")
    _db_hien_tai = ten


def dsn() -> str:
    return os.environ.get("DULIEU_DSN") or DSN[_db_hien_tai]


def ten_db() -> str:
    return "DULIEU_DSN" if os.environ.get("DULIEU_DSN") else _db_hien_tai


def ket_noi() -> psycopg.Connection:
    # autocommit: mỗi khối `with conn.transaction()` là một transaction thật (BEGIN ... COMMIT).
    return psycopg.connect(dsn(), row_factory=dict_row, autocommit=True)


@contextmanager
def giao_dich():
    """Một transaction: commit nếu khối chạy xong, rollback nếu có lỗi."""
    with ket_noi() as conn:
        with conn.transaction():
            yield conn


def them_tham_so_db(parser) -> None:
    parser.add_argument("--db", choices=list(DSN), default=None,
                        help="DB đích: chinh (mặc định) hoặc thu (DB thử)")


def ap_tham_so_db(args) -> None:
    if getattr(args, "db", None):
        chon_db(args.db)
