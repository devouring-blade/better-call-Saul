"""Dựng lại tầng 1 mà giữ kết quả đã duyệt (chạy trên DB riêng phapluat_dunglai).

Dữ liệu nhỏ: BLTTDS + 3 luật sửa đổi đầu tiên (45/2019, 59/2020 có một chỉ dẫn phải nhập tay, 13/2022).
1. "Người A" duyệt hết, nhập tay câu 59/2020, từ chối đề xuất của 13/2022.
2. Dựng lại khi không có gì thay đổi  -> mọi quyết định được áp lại y hệt, giữ người và ngày duyệt, không còn gì chờ.
3. Giả lập lần trước người duyệt đã duyệt một nội dung khác cho 59/2020 (như khi code vừa được sửa)
   -> chỉ đề xuất của 59/2020 vào hàng chờ; 45/2019 giữ nguyên; 13/2022 phải chờ (B0).
4. "Người B" duyệt đề xuất mới, chạy tiếp -> 13/2022 bị từ chối lại đúng lý do cũ.
"""
import copy
import os

import psycopg
import pytest

from lawdata.nen import config, db, quan_tri
from lawdata import dung_lai
from lawdata.amendments import xu_ly_sua_doi as X
from lawdata.amendments.duyet import duyet

DSN = "postgresql://phapluat:phapluat@localhost:5433/phapluat_dunglai"
BLTTDS = "92/2015/QH13"
LUAT = ["45/2019/QH14", "59/2020/QH14", "13/2022/QH15"]


class NguoiA(dung_lai.DuyetTatCa):
    def quyet_dinh(self, dx):
        if dx["so_hieu_nguon"] == "13/2022/QH15":
            return {"trang_thai": "tu_choi", "nguoi_duyet": "nguoi_A", "ly_do": "thử từ chối"}
        return {"trang_thai": "da_duyet", "nguoi_duyet": "nguoi_A"}


@pytest.fixture(scope="module")
def kho():
    try:
        with psycopg.connect("postgresql://phapluat:phapluat@localhost:5433/postgres", autocommit=True) as c:
            if not c.execute("SELECT 1 FROM pg_database WHERE datname='phapluat_dunglai'").fetchone():
                c.execute("CREATE DATABASE phapluat_dunglai OWNER phapluat")
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"chưa có Postgres: {e}")
    goc = copy.deepcopy(config.doc_nguon())
    moi = {**goc, "bo_luat": [b for b in goc["bo_luat"] if b["so_hieu"] == BLTTDS],
           "van_ban_sua_doi": [v for v in goc["van_ban_sua_doi"] if v["so_hieu"] in LUAT],
           "nghi_quyet_hdtp": [], "van_ban_hop_nhat": []}
    cu = os.environ.get("DULIEU_DSN")
    os.environ["DULIEU_DSN"] = DSN
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(config, "doc_nguon", lambda: moi)
        X._doc_van_ban.cache_clear()
        quan_tri.xoa_het()
        quan_tri.tao_bang()
        with db.ket_noi() as conn:
            dung_lai.chay_chuoi(conn, NguoiA("nguoi_A"), in_ra=lambda *_: None)
            yield conn
    X._doc_van_ban.cache_clear()
    if cu is None:
        os.environ.pop("DULIEU_DSN", None)
    else:
        os.environ["DULIEU_DSN"] = cu


def _phien_ban(conn) -> dict:
    return {(r["so_dieu"], r["valid_from"]): (r["hash"], r["nguoi_duyet"], r["ngay_duyet"]) for r in conn.execute(
        "SELECT so_dieu, valid_from, hash, nguoi_duyet, ngay_duyet FROM dieu_luat WHERE loai='sua_doi'").fetchall()}


def _cho(conn) -> list:
    return conn.execute("SELECT so_hieu_nguon, so_dieu FROM de_xuat WHERE trang_thai='cho_duyet'").fetchall()


def test_buoc_1_du_lieu_ban_dau(kho):
    assert _phien_ban(kho), "45/2019 và 59/2020 phải sinh ra phiên bản sửa đổi"
    assert not _cho(kho)
    tc = kho.execute("SELECT count(*) AS n FROM de_xuat WHERE so_hieu_nguon='13/2022/QH15' AND trang_thai='tu_choi'").fetchone()
    assert tc["n"] >= 1


def test_buoc_2_dung_lai_khi_khong_doi_giu_nguyen_moi_quyet_dinh(kho):
    truoc = _phien_ban(kho)
    assert dung_lai.main(["--dong-y"]) == 0
    assert _phien_ban(kho) == truoc, "cùng vân tay, cùng người duyệt, cùng ngày duyệt"
    assert not _cho(kho)
    tc = kho.execute("SELECT DISTINCT ly_do, nguoi_duyet FROM de_xuat WHERE so_hieu_nguon='13/2022/QH15'").fetchall()
    assert [(r["ly_do"], r["nguoi_duyet"]) for r in tc] == [("thử từ chối", "nguoi_A")]
    nt = kho.execute("SELECT trang_thai, lenh FROM chi_dan WHERE so_hieu_nguon='59/2020/QH14'"
                     " AND vi_tri='khoản 3 Điều 217'").fetchone()
    assert nt["trang_thai"] == "da_ap_dung" and nt["lenh"][0]["nguoi_nhap"] == "nguoi_A"


def test_buoc_3_va_4_chi_de_xuat_doi_noi_dung_moi_vao_hang_cho(kho):
    truoc = _phien_ban(kho)
    with kho.transaction():
        # Giả lập: lần trước người A duyệt một nội dung KHÁC cho 59/2020 (code lúc đó còn lỗi).
        kho.execute("DELETE FROM duyet_da_luu WHERE loai='de_xuat' AND du_lieu->>'so_hieu_nguon'='59/2020/QH14'")
        kho.execute("UPDATE de_xuat SET noi_dung_de_xuat = noi_dung_de_xuat || ' (bản cũ)'"
                    " WHERE so_hieu_nguon='59/2020/QH14' AND trang_thai='da_duyet'")
    assert dung_lai.main(["--dong-y"]) == 2, "còn đề xuất chờ người duyệt"
    cho = _cho(kho)
    assert cho and {r["so_hieu_nguon"] for r in cho} == {"59/2020/QH14"}
    sau = _phien_ban(kho)
    dieu_59 = {r["so_dieu"] for r in cho}
    assert not any(k[0] in dieu_59 for k in sau), "phiên bản của 59/2020 chưa được ghi khi chưa duyệt"
    assert sau and all(sau[k] == truoc[k] for k in sau), "phiên bản của 45/2019 giữ vân tay, người và ngày duyệt cũ"
    assert not kho.execute("SELECT 1 FROM van_ban_sua_doi WHERE so_hieu='13/2022/QH15'").fetchone(), "13/2022 chờ B0"

    for r in kho.execute("SELECT id FROM de_xuat WHERE trang_thai='cho_duyet'").fetchall():
        duyet(kho, r["id"], "nguoi_B")
    assert dung_lai.main(["--tiep"]) == 0
    assert not _cho(kho)
    nguoi = {v[1] for v in _phien_ban(kho).values()}
    assert nguoi == {"nguoi_A", "nguoi_B"}
    tc = kho.execute("SELECT DISTINCT ly_do FROM de_xuat WHERE so_hieu_nguon='13/2022/QH15' AND trang_thai='tu_choi'").fetchall()
    assert [r["ly_do"] for r in tc] == ["thử từ chối"]
