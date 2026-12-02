"""Xác nhận quyết định tự duyệt, kiểm tra độ đầy đủ, chấm liên kết hướng dẫn. Cần DB thử đã chạy lawdata.chay_thu.
Mọi thay đổi trên DB đều rollback."""
from datetime import date

import psycopg
import pytest

from lawdata.nen import db
from lawdata.amendments import xac_nhan as XN
from lawdata.kiem_chung import do_day_du as DD
from lawdata.kiem_chung import lien_ket as LK
from lawdata.dung_lai import dau_vet


@pytest.fixture
def conn():
    db.chon_db("thu")
    with db.ket_noi() as c:
        if not c.execute("SELECT 1 FROM de_xuat WHERE nguoi_duyet='chay_thu' LIMIT 1").fetchone():
            pytest.skip("DB thử chưa chạy lawdata.chay_thu")
        yield c


def _mot_de_xuat(c, trang_thai="da_duyet"):
    return c.execute("SELECT * FROM de_xuat WHERE nguoi_duyet='chay_thu' AND trang_thai=%s AND noi_dung_de_xuat IS NOT NULL"
                     " ORDER BY id LIMIT 1", (trang_thai,)).fetchone()


def test_xac_nhan_ghi_nguoi_that_va_luu(conn):
    with conn.transaction():
        dx = _mot_de_xuat(conn)
        truoc = XN.thong_ke(conn)["de_xuat_may"]
        XN.xac_nhan(conn, dx["id"], "nguoi_kiem_thu")
        moi = conn.execute("SELECT * FROM de_xuat WHERE id=%s", (dx["id"],)).fetchone()
        assert moi["nguoi_duyet"] == "nguoi_kiem_thu"
        pb = conn.execute(f"SELECT nguoi_duyet FROM {dx['bang_dich']} WHERE so_hieu=%s AND so_dieu=%s AND valid_from=%s"
                          " AND noi_dung=%s", (dx["so_hieu"], dx["so_dieu"], dx["valid_from"], dx["noi_dung_de_xuat"])).fetchone()
        assert pb["nguoi_duyet"] == "nguoi_kiem_thu"
        luu = conn.execute("SELECT du_lieu FROM duyet_da_luu WHERE loai='de_xuat' AND khoa=%s", (dau_vet(dx),)).fetchone()
        assert luu["du_lieu"]["nguoi_duyet"] == "nguoi_kiem_thu" and luu["du_lieu"]["trang_thai"] == "da_duyet"
        assert XN.thong_ke(conn)["de_xuat_may"] == truoc - 1
        with pytest.raises(XN.LoiXacNhan):  # đã có người xác nhận thì không còn là quyết định của máy
            XN.xac_nhan(conn, dx["id"], "nguoi_khac")
        raise psycopg.Rollback()


def test_khong_dong_y_luu_quyet_dinh_nguoc_lai(conn):
    from lawdata.dung_lai import luu_ket_qua_duyet
    with conn.transaction():
        dx = _mot_de_xuat(conn)
        with pytest.raises(XN.LoiXacNhan):
            XN.khong_dong_y(conn, dx["id"], "nguoi_kiem_thu", "  ")
        XN.khong_dong_y(conn, dx["id"], "nguoi_kiem_thu", "sai vị trí khoản")
        # lần lưu trước khi dựng lại không được ghi đè quyết định mới bằng trạng thái cũ trên de_xuat
        luu_ket_qua_duyet(conn)
        luu = conn.execute("SELECT du_lieu FROM duyet_da_luu WHERE loai='de_xuat' AND khoa=%s", (dau_vet(dx),)).fetchone()
        assert luu["du_lieu"]["trang_thai"] == "tu_choi" and luu["du_lieu"]["ly_do"] == "sai vị trí khoản"
        assert XN.thong_ke(conn)["khong_dong_y"] >= 1
        raise psycopg.Rollback()


def test_khong_cho_may_tu_xac_nhan(conn):
    dx = _mot_de_xuat(conn)
    with pytest.raises(XN.LoiXacNhan):
        XN.xac_nhan(conn, dx["id"], "chay_thu")


def test_do_day_du_vbhn_khop_nguon(conn):
    assert DD.tu_vbhn(conn, DD._da_khai_bao()) == []


def test_mau_do_sua_doi_chi_lay_so_hieu_sat_ten_bo_luat():
    rx = DD._mau_sua("Bộ luật Tố tụng dân sự")
    cau = ("khoản 2 Điều 37 của Bộ luật Tố tụng dân sự đã được sửa đổi, bổ sung một số điều theo Luật số 85/2025/QH15, "
           "Điều 7 của Luật Trọng tài thương mại đã được sửa đổi, bổ sung một số điều theo Luật số 81/2025/QH15")
    assert [m.group(1) for r in rx for m in r.finditer(cau)] == ["85/2025/QH15"]
    rx = DD._mau_sua("Bộ luật Hình sự")
    assert [m.group(1) for r in rx for m in r.finditer("Luật số 37/2009/QH12 sửa đổi, bổ sung một số điều của Bộ luật Hình sự")] \
        == ["37/2009/QH12"]


def test_so_tra_qua_han(tmp_path, monkeypatch):
    f = tmp_path / "kiem_tra_du.yaml"
    f.write_text('tra_cuu:\n  - {bo_luat: "91/2015/QH13", ngay_tra: 2026-11-01}\n'
                 '  - {bo_luat: "92/2015/QH13", ngay_tra: 2026-11-25}\n', encoding="utf-8")
    monkeypatch.setattr(DD, "FILE_SO_TRA", f)
    ds = {x["bo_luat"]: x["van_de"] for x in DD.tu_so_tra(date(2026, 12, 15))}
    assert "92/2015/QH13" not in ds                      # tra 20 ngày trước: còn hạn
    assert "44 ngày" in ds["91/2015/QH13"]               # quá hạn 30 ngày
    assert ds["100/2015/QH13"] == "chưa từng tra lược đồ văn bản"


def test_lien_ket_mau_co_dinh_va_dem_du(conn):
    ds = LK.tat_ca_lien_ket(conn)
    m1, m2 = LK.mau(ds), LK.mau(list(reversed(ds)))
    assert [x["khoa"] for x in m1] == [x["khoa"] for x in m2]
    kq = LK.cham(conn)
    assert kq["nguon"]["tu_neu"]["lien_ket"] + kq["nguon"]["pham_vi"]["lien_ket"] == kq["tong_lien_ket"] == len(ds)


def test_wilson():
    lo, hi = LK.wilson(27, 30)
    assert 0.73 < lo < 0.75 and 0.96 < hi < 0.97
