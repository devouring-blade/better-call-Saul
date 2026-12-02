"""Kiểm thử benchmark toàn bộ (chạy trên DB thử phapluat_test, cần chạy `python -m lawdata.chay_thu` trước).

Đạt khi:
  1. Ở mọi văn bản hợp nhất, không còn Điều không khớp nào CHƯA có kết luận của người quản trị.
  2. Không có kết luận "he_thong_sai" (nếu có: phải sửa code / dữ liệu rồi chạy lại).
  3. Kết quả lưu vào DB đủ để trang /benchmark hiện nguyên văn hai bên cho mọi Điều chưa khớp.
  4. Mọi chỗ đã sửa trực tiếp trong file nguồn vẫn còn trong file (không bị chép đè bằng file cũ).
Khi bài này hỏng: mở trang /benchmark, xem từng Điều "chưa xem" và ghi kết luận.
"""
import os

import psycopg
import pytest

from lawdata.kho import config, db
from lawdata.kiem_chung import ra_soat, sua_chinh_ta
from lawdata.kiem_chung.doi_chieu_vbhn import doi_chieu

DSN_THU = "postgresql://phapluat:phapluat@localhost:5433/phapluat_test"


@pytest.fixture(scope="module")
def conn():
    try:
        with psycopg.connect(DSN_THU) as c:
            n = c.execute("SELECT count(*) FROM van_ban_sua_doi WHERE trang_thai_xu_ly='da_xu_ly'").fetchone()[0]
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"chưa có DB thử: {e}")
    if n < len(config.doc_nguon()["van_ban_sua_doi"]):
        pytest.skip("DB thử chưa xử lý xong mọi văn bản sửa đổi: chạy python -m lawdata.chay_thu")
    cu = os.environ.get("DULIEU_DSN")
    os.environ["DULIEU_DSN"] = DSN_THU
    try:
        with db.ket_noi() as c:
            yield c
    finally:
        if cu is None:
            os.environ.pop("DULIEU_DSN", None)
        else:
            os.environ["DULIEU_DSN"] = cu


@pytest.fixture(scope="module")
def ket_qua(conn):
    return {v["so_hieu"]: doi_chieu(conn, v) for v in config.doc_nguon()["van_ban_hop_nhat"]}


def test_moi_dieu_khong_khop_deu_da_co_ket_luan(ket_qua):
    chua = {so: kq["chua_giai_thich"] for so, kq in ket_qua.items() if kq["chua_giai_thich"]}
    assert not chua, f"Điều không khớp chưa có kết luận (xem trang /benchmark): {chua}"


def test_khong_co_dieu_he_thong_sai(conn, ket_qua):
    sai = [(g["ten_bo_luat"], g["dieu"]) for g in ra_soat.cac_cho_khong_khop(conn) if g["ket_luan"] == "he_thong_sai"]
    assert not sai, f"Có Điều được kết luận là hệ thống sai: {sai}"


def test_ket_qua_luu_du_nguyen_van_hai_ben(conn, ket_qua):
    for v in ra_soat.tong_hop(conn):
        assert v["tong"] == ket_qua[v["so_hieu"]]["tong"]
        ct = ra_soat.chi_tiet(conn, v["so_hieu"])
        for h in ct["ds_khac"] + ct["ds_bien_tap"]:
            assert h["kho"] or h["vbhn"], (v["so_hieu"], h["so_dieu"])
            assert h["kho"] != h["vbhn"], (v["so_hieu"], h["so_dieu"])


def test_cho_da_sua_van_con_trong_file():
    chua = [(x["file"], x["dieu"], x["sai"]) for x in sua_chinh_ta.da_sua() if not x["da_sua"]]
    assert not chua, f"Chỗ đã sửa không còn trong file (file bị chép đè?): {chua}"
