"""Rà soát hướng dẫn khi Điều luật được hướng dẫn bị sửa (việc 1.3). Chạy trên DB thử sau `python -m lawdata.chay_thu`.

Ca dùng: NQ 03/2018/NQ-HĐTP (hiệu lực 01/7/2018) Điều 1 hướng dẫn Điều 74 BLTTDS; Điều 74 bị Luật 59/2020 sửa từ 01/01/2021
-> phải nằm trong danh sách cần rà soát.
"""
import os
from datetime import date

import psycopg
import pytest

from lawdata.nen import db
from lawdata.amendments import ra_soat_huong_dan as R
from lawdata.dung_lai import giu_ket_qua_ra_soat, luu_ket_qua_duyet

DSN_THU = "postgresql://phapluat:phapluat@localhost:5433/phapluat_test"
NQ, DIEU = "03/2018/NQ-HĐTP", "1"


def _xoa_ra_soat(conn, khoa):
    with conn.transaction():
        conn.execute("UPDATE huong_dan SET da_ra_soat_den=NULL, nguoi_ra_soat=NULL, ngay_ra_soat=NULL,"
                     " ghi_chu_ra_soat=NULL WHERE trim(hash)=%s", (khoa,))
        conn.execute("DELETE FROM duyet_da_luu WHERE loai='ra_soat' AND khoa=%s", (f"huong_dan|{khoa}",))
    R.tinh_lai(conn)


@pytest.fixture(scope="module")
def conn():
    try:
        with psycopg.connect(DSN_THU) as c:
            ok = c.execute("SELECT 1 FROM huong_dan WHERE so_hieu=%s", (NQ,)).fetchone()
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"chưa có DB thử: {e}")
    if not ok:
        pytest.skip("DB thử chưa nạp nghị quyết HĐTP: chạy python -m lawdata.chay_thu")
    cu = os.environ.get("DULIEU_DSN")
    os.environ["DULIEU_DSN"] = DSN_THU
    with db.ket_noi() as c:
        khoa = c.execute("SELECT trim(hash) AS h FROM huong_dan WHERE so_hieu=%s AND so_dieu=%s AND valid_to IS NULL",
                         (NQ, DIEU)).fetchone()["h"]
        _xoa_ra_soat(c, khoa)
        yield c, khoa
        _xoa_ra_soat(c, khoa)
    if cu is None:
        os.environ.pop("DULIEU_DSN", None)
    else:
        os.environ["DULIEU_DSN"] = cu


def _co(c, khoa):
    return c.execute("SELECT can_ra_soat, da_ra_soat_den, nguoi_ra_soat FROM huong_dan WHERE trim(hash)=%s", (khoa,)).fetchone()


def test_huong_dan_bi_gan_co_vi_dieu_luat_sua_sau_khi_ra_doi(conn):
    c, khoa = conn
    assert _co(c, khoa)["can_ra_soat"]
    muc = next(r for r in R.danh_sach(c) if r["khoa"].strip() == khoa)
    assert [(x["so_dieu"], x["valid_from"], x["van_ban"]) for x in muc["lan_sua"]] == [("74", date(2021, 1, 1), ["59/2020/QH14"])]
    assert muc["lan_sua"][0]["ban_truoc"]["valid_from"] == date(2016, 7, 1)   # bản gốc Điều 74, ngay trước lần sửa


def test_da_ra_soat_tat_co_va_co_bat_lai_khi_co_lan_sua_moi_hon(conn):
    c, khoa = conn
    R.da_ra_soat(c, "huong_dan", khoa, "nguoi_A", "còn phù hợp")
    r = _co(c, khoa)
    assert not r["can_ra_soat"] and r["da_ra_soat_den"] == date(2021, 1, 1) and r["nguoi_ra_soat"] == "nguoi_A"
    R.tinh_lai(c)
    assert not _co(c, khoa)["can_ra_soat"], "tính lại không được bật cờ khi không có lần sửa mới"
    # Giả lập: lần rà soát trước chỉ xem tới 2020 -> lần sửa 2021 là mới -> cờ bật lại
    with c.transaction():
        c.execute("UPDATE huong_dan SET da_ra_soat_den='2020-01-01' WHERE trim(hash)=%s", (khoa,))
    R.tinh_lai(c)
    assert _co(c, khoa)["can_ra_soat"]


def test_ket_qua_ra_soat_duoc_giu_khi_dung_lai(conn):
    c, khoa = conn
    R.da_ra_soat(c, "huong_dan", khoa, "nguoi_B", "")
    luu_ket_qua_duyet(c)
    with c.transaction():   # giả lập tầng 1 vừa được dựng lại: phiên bản hướng dẫn có cùng vân tay, chưa có rà soát
        c.execute("UPDATE huong_dan SET da_ra_soat_den=NULL, nguoi_ra_soat=NULL, ngay_ra_soat=NULL WHERE trim(hash)=%s", (khoa,))
    R.tinh_lai(c)
    assert _co(c, khoa)["can_ra_soat"]
    giu_ket_qua_ra_soat(c)
    r = _co(c, khoa)
    assert not r["can_ra_soat"] and r["nguoi_ra_soat"] == "nguoi_B" and r["da_ra_soat_den"] == date(2021, 1, 1)
