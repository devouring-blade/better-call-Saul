"""Cơ sở dữ liệu của ứng dụng chat (SQLite, một file agent/data/app.db): tài khoản, phiên đăng nhập, hội thoại.

  nguoi_dung       tên đăng nhập, mật khẩu đã băm (PBKDF2-SHA256, mỗi người một muối); không lưu mật khẩu gốc
  phien_dang_nhap  mã phiên nằm trong cookie của trình duyệt, hết hạn sau 30 ngày
  hoi_thoai        mỗi cuộc trò chuyện của một người, tiêu đề lấy từ câu hỏi đầu
  tin_nhan         vai = "nguoi": noi_dung là câu hỏi; vai = "luat_su": noi_dung là JSON danh sách sự kiện của lượt trả
                   lời (công cụ đã gọi, câu trả lời, file, lỗi), đúng như đã gửi cho giao diện
Kho luật và chỉ mục tìm kiếm không nằm ở đây: chúng chỉ đọc, vẫn là file trong law_store/data và retrieval/data.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DUONG_DAN = Path(__file__).resolve().parent / "data" / "app.db"
HAN_PHIEN = 30 * 24 * 3600
BANG = """
create table if not exists nguoi_dung (id integer primary key, ten text unique not null, mat_khau blob not null,
                                       muoi blob not null, tao_luc real not null);
create table if not exists phien_dang_nhap (ma text primary key, nguoi_dung integer not null, het_han real not null);
create table if not exists hoi_thoai (id integer primary key, nguoi_dung integer not null, tieu_de text not null,
                                      cap_nhat real not null);
create table if not exists tin_nhan (id integer primary key, hoi_thoai integer not null, vai text not null,
                                     noi_dung text not null, luc real not null);
create index if not exists tin_nhan_hoi_thoai on tin_nhan (hoi_thoai, id);
"""


@contextmanager
def ket_noi():
    """Mở kết nối, ghi lại khi xong việc rồi đóng."""
    DUONG_DAN.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DUONG_DAN)
    c.row_factory = sqlite3.Row
    try:
        with c:
            c.executescript(BANG)
            yield c
    finally:
        c.close()


def _bam(mat_khau: str, muoi: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", mat_khau.encode(), muoi, 200_000)


# ---------- tài khoản ----------

def dang_ky(ten: str, mat_khau: str) -> int | None:
    """id người dùng mới, hoặc None nếu tên đã có người dùng."""
    muoi = secrets.token_bytes(16)
    with ket_noi() as c:
        try:
            return c.execute("insert into nguoi_dung (ten, mat_khau, muoi, tao_luc) values (?, ?, ?, ?)",
                             (ten, _bam(mat_khau, muoi), muoi, time.time())).lastrowid
        except sqlite3.IntegrityError:
            return None


def kiem_mat_khau(ten: str, mat_khau: str) -> int | None:
    with ket_noi() as c:
        r = c.execute("select id, mat_khau, muoi from nguoi_dung where ten = ?", (ten,)).fetchone()
    return r["id"] if r and hmac.compare_digest(r["mat_khau"], _bam(mat_khau, r["muoi"])) else None


def doi_mat_khau(nguoi: int, mat_khau: str) -> None:
    """Đặt mật khẩu mới và đăng xuất người đó khỏi mọi thiết bị."""
    muoi = secrets.token_bytes(16)
    with ket_noi() as c:
        c.execute("update nguoi_dung set mat_khau = ?, muoi = ? where id = ?", (_bam(mat_khau, muoi), muoi, nguoi))
        c.execute("delete from phien_dang_nhap where nguoi_dung = ?", (nguoi,))


def mo_phien(nguoi: int) -> str:
    ma = secrets.token_urlsafe(32)
    with ket_noi() as c:
        c.execute("delete from phien_dang_nhap where het_han < ?", (time.time(),))
        c.execute("insert into phien_dang_nhap values (?, ?, ?)", (ma, nguoi, time.time() + HAN_PHIEN))
    return ma


def dong_phien(ma: str) -> None:
    with ket_noi() as c:
        c.execute("delete from phien_dang_nhap where ma = ?", (ma,))


def nguoi_cua_phien(ma: str | None) -> dict | None:
    """{"id", "ten"} của người đang đăng nhập bằng mã phiên này."""
    if not ma:
        return None
    with ket_noi() as c:
        r = c.execute("select n.id, n.ten from phien_dang_nhap p join nguoi_dung n on n.id = p.nguoi_dung "
                      "where p.ma = ? and p.het_han > ?", (ma, time.time())).fetchone()
    return dict(r) if r else None


# ---------- hội thoại ----------

def cac_hoi_thoai(nguoi: int) -> list[dict]:
    with ket_noi() as c:
        return [dict(r) for r in c.execute("select id, tieu_de, cap_nhat from hoi_thoai where nguoi_dung = ? "
                                           "order by cap_nhat desc", (nguoi,))]


def tao_hoi_thoai(nguoi: int, cau_hoi: str) -> dict:
    tieu_de = " ".join(cau_hoi.split())[:70]
    with ket_noi() as c:
        id_ = c.execute("insert into hoi_thoai (nguoi_dung, tieu_de, cap_nhat) values (?, ?, ?)",
                        (nguoi, tieu_de, time.time())).lastrowid
    return {"id": id_, "tieu_de": tieu_de}


def cua_nguoi(nguoi: int, hoi_thoai: int) -> bool:
    with ket_noi() as c:
        return bool(c.execute("select 1 from hoi_thoai where id = ? and nguoi_dung = ?", (hoi_thoai, nguoi)).fetchone())


def xoa_hoi_thoai(hoi_thoai: int) -> None:
    with ket_noi() as c:
        c.execute("delete from tin_nhan where hoi_thoai = ?", (hoi_thoai,))
        c.execute("delete from hoi_thoai where id = ?", (hoi_thoai,))


def them_tin(hoi_thoai: int, vai: str, noi_dung) -> None:
    with ket_noi() as c:
        c.execute("insert into tin_nhan (hoi_thoai, vai, noi_dung, luc) values (?, ?, ?, ?)",
                  (hoi_thoai, vai, noi_dung if vai == "nguoi" else json.dumps(noi_dung, ensure_ascii=False, default=str),
                   time.time()))
        c.execute("update hoi_thoai set cap_nhat = ? where id = ?", (time.time(), hoi_thoai))


def cac_tin(hoi_thoai: int) -> list[dict]:
    """[{"vai": "nguoi", "noi_dung": câu hỏi} | {"vai": "luat_su", "noi_dung": [sự kiện]}] theo thứ tự."""
    with ket_noi() as c:
        ds = c.execute("select vai, noi_dung from tin_nhan where hoi_thoai = ? order by id", (hoi_thoai,)).fetchall()
    return [{"vai": r["vai"], "noi_dung": r["noi_dung"] if r["vai"] == "nguoi" else json.loads(r["noi_dung"])} for r in ds]


def co_file(nguoi: int, duong_dan: str) -> bool:
    """File Word này có nằm trong một hội thoại của người đó không."""
    with ket_noi() as c:
        return bool(c.execute("select 1 from tin_nhan t join hoi_thoai h on h.id = t.hoi_thoai where h.nguoi_dung = ? "
                              "and t.vai = 'luat_su' and instr(t.noi_dung, ?) > 0", (nguoi, json.dumps(duong_dan))).fetchone())
