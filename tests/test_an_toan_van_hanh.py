"""Vận hành an toàn: reset phải ghi rõ DB, tự sao lưu DB chính trước khi xóa, job trạng thái tự chạy khi sang ngày.
Không bài nào xóa dữ liệu thật: hàm xóa và hàm sao lưu được thay bằng hàm giả."""
from datetime import date

import psycopg
import pytest

from lawdata.nen import db, quan_tri, sao_luu
from lawdata.truy_van import job_trang_thai as J


@pytest.fixture
def khong_xoa_that(monkeypatch):
    goi = []
    monkeypatch.setattr(quan_tri, "xoa_het", lambda: goi.append("xoa_het"))
    monkeypatch.setattr(quan_tri, "tao_bang", lambda: goi.append("tao_bang"))
    monkeypatch.setattr(quan_tri, "dem_dong", lambda: {})
    monkeypatch.delenv("DULIEU_DSN", raising=False)
    yield goi
    db.chon_db("thu")


def test_reset_khong_ghi_db_thi_dung(khong_xoa_that):
    assert quan_tri.main(["reset", "--dong-y"]) == 1
    assert khong_xoa_that == []


def test_reset_db_chinh_sao_luu_truoc(khong_xoa_that, monkeypatch):
    monkeypatch.setattr(sao_luu, "tao", lambda ghi_chu="": khong_xoa_that.append(f"sao_luu:{ghi_chu}") or sao_luu.THU_MUC / "x.dump")
    monkeypatch.setattr(sao_luu.config, "GOC_DU_AN", sao_luu.THU_MUC.parent)
    assert quan_tri.main(["--db", "chinh", "reset", "--dong-y"]) == 0
    assert khong_xoa_that[:2] == ["sao_luu:reset", "xoa_het"]


def test_reset_khong_sao_luu_duoc_thi_khong_xoa(khong_xoa_that, monkeypatch):
    def loi(ghi_chu=""):
        raise sao_luu.LoiSaoLuu("docker tắt")
    monkeypatch.setattr(sao_luu, "tao", loi)
    assert quan_tri.main(["--db", "chinh", "reset", "--dong-y"]) == 1
    assert "xoa_het" not in khong_xoa_that


def test_reset_db_thu_khong_sao_luu(khong_xoa_that, monkeypatch):
    monkeypatch.setattr(sao_luu, "tao", lambda ghi_chu="": pytest.fail("không được sao lưu DB thử"))
    assert quan_tri.main(["--db", "thu", "reset", "--dong-y"]) == 0
    assert khong_xoa_that[0] == "xoa_het"


def test_job_tu_chay_khi_sang_ngay(monkeypatch):
    db.chon_db("thu")
    with db.ket_noi() as conn:
        if not conn.execute("SELECT to_regclass('job_lan_chay') AS t").fetchone()["t"]:
            pytest.skip("DB thử chưa có bảng job_lan_chay (chạy quan_tri --db thu tao_bang)")
        with conn.transaction():
            monkeypatch.setenv("DULIEU_HOM_NAY", "2030-01-01")
            kq = J.dam_bao_hom_nay(conn)
            assert kq is not None                                  # sang ngày mới: chạy
            assert J.dam_bao_hom_nay(conn) is None                 # cùng ngày: không chạy lại
            assert conn.execute("SELECT ngay FROM job_lan_chay WHERE ten='trang_thai'").fetchone()["ngay"] == date(2030, 1, 1)
            # Luật 11/2026/QH16 đã ban hành, có hiệu lực trước 2030: không còn phiên bản 'chua_hieu_luc' nào bắt đầu trước 2030
            assert conn.execute("SELECT count(*) AS n FROM dieu_luat WHERE trang_thai='chua_hieu_luc'"
                                " AND valid_from <= '2030-01-01'").fetchone()["n"] == 0
            raise psycopg.Rollback()
