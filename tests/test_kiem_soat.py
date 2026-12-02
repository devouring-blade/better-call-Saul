"""Kiểm chứng các cơ chế kiểm soát (chạy trên DB riêng phapluat_kiemthu, không đụng DB chính / DB thử).

1. Văn bản rác (không sửa bộ luật nào)         -> B00, dừng trước khi ghi
2. Văn bản sai thẩm quyền (thông tư)           -> E09, dừng trước khi ghi
3. Văn bản đúng thể thức nhưng lệnh sai dữ liệu -> E01 / E03, không sinh đề xuất, tầng 1 không đổi
4. Xử lý văn bản muộn khi văn bản sớm chưa xong -> B0 chặn
5. Văn bản sớm đến SAU khi văn bản muộn đã duyệt -> E05 ở các Điều trùng, không tự chèn vào giữa lịch sử
"""
import copy
import os
from pathlib import Path

import docx
import psycopg
import pytest

from lawdata.nen import config, db, quan_tri
from lawdata.amendments import xu_ly_sua_doi as X
from lawdata.ingest.nap_bo_luat import chuan_bi, ghi as ghi_bo_luat
from lawdata.amendments.duyet import duyet

DSN_KIEM_THU = "postgresql://phapluat:phapluat@localhost:5433/phapluat_kiemthu"
HL = "Luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2027."


@pytest.fixture(scope="module")
def kho():
    """DB riêng, chỉ nạp BLHS gốc."""
    with psycopg.connect("postgresql://phapluat:phapluat@localhost:5433/postgres", autocommit=True) as c:
        if not c.execute("SELECT 1 FROM pg_database WHERE datname='phapluat_kiemthu'").fetchone():
            c.execute("CREATE DATABASE phapluat_kiemthu OWNER phapluat")
    cu = os.environ.get("DULIEU_DSN")
    os.environ["DULIEU_DSN"] = DSN_KIEM_THU
    quan_tri.xoa_het()
    quan_tri.tao_bang()
    ghi_bo_luat(*chuan_bi("100/2015/QH13"))
    yield
    if cu is None:
        os.environ.pop("DULIEU_DSN", None)
    else:
        os.environ["DULIEU_DSN"] = cu


@pytest.fixture
def khai_bao(monkeypatch):
    """Thay danh sách văn bản sửa đổi trong nguon.yaml cho một ca test."""
    goc = copy.deepcopy(config.doc_nguon())

    def dat(ds: list[dict]):
        moi = copy.deepcopy(goc)
        moi["van_ban_sua_doi"] = ds
        monkeypatch.setattr(config, "doc_nguon", lambda: moi)
        X._doc_van_ban.cache_clear()
        X.ngay_hieu_luc_som_nhat.cache_clear()
    yield dat
    X._doc_van_ban.cache_clear()
    X.ngay_hieu_luc_som_nhat.cache_clear()


def _file(tmp_path: Path, ten: str, dong: list[str]) -> str:
    d = docx.Document()
    for s in dong:
        d.add_paragraph(s)
    p = tmp_path / f"{ten}.docx"
    d.save(p)
    return str(p)


def _that(so_hieu: str) -> dict:
    return next(x for x in copy.deepcopy(config.doc_nguon())["van_ban_sua_doi"] if x["so_hieu"] == so_hieu)


def _so_dong(bang: str) -> int:
    with db.ket_noi() as conn:
        return conn.execute(f"SELECT count(*) AS n FROM {bang}").fetchone()["n"]


def test_1_van_ban_rac(kho, khai_bao, tmp_path):
    f = _file(tmp_path, "rac", ["LUẬT", "VỀ MỘT CHUYỆN KHÔNG LIÊN QUAN", "Điều 1. Phạm vi",
                                "Luật này quy định về việc trồng cây.", "Điều 2. Hiệu lực thi hành", HL])
    khai_bao([{"so_hieu": "999/2026/QH16", "loai": "luat_khac", "bo_luat": ["100/2015/QH13"], "file": f}])
    with pytest.raises(X.LoiPipelineB, match="B00"):
        X.phan_tich_van_ban("999/2026/QH16")
    assert _so_dong("van_ban_sua_doi") == 0


def test_2_sai_tham_quyen(kho, khai_bao, tmp_path):
    f = _file(tmp_path, "tt", ["THÔNG TƯ", "Điều 1. Sửa đổi, bổ sung một số điều của Bộ luật Hình sự",
                               "1. Bãi bỏ Điều 5.", "Điều 2. Hiệu lực thi hành", HL])
    khai_bao([{"so_hieu": "01/2026/TT-BCA", "loai": "luat_khac", "bo_luat": ["100/2015/QH13"], "file": f}])
    with pytest.raises(X.LoiPipelineB, match="E09"):
        X.phan_tich_van_ban("01/2026/TT-BCA")


def test_3_lenh_sai_du_lieu_khong_vao_tang_1(kho, khai_bao, tmp_path):
    f = _file(tmp_path, "sai", [
        "LUẬT", "Điều 1. Sửa đổi, bổ sung một số điều của Bộ luật Hình sự",
        "1. Sửa đổi, bổ sung khoản 9 Điều 2 như sau:", "“9. Khoản không hề tồn tại.”.",
        "2. Thay thế cụm từ “một cụm từ không có trong luật” bằng cụm từ “x” tại Điều 1.",
        "Điều 2. Hiệu lực thi hành", HL])
    khai_bao([{"so_hieu": "998/2026/QH16", "loai": "luat_sua_doi", "bo_luat": ["100/2015/QH13"], "file": f}])
    truoc = _so_dong("dieu_luat")
    tk = X.ghi(X.phan_tich_van_ban("998/2026/QH16"), "998/2026/QH16")
    assert tk["de_xuat"]["de_xuat_moi"] == 0
    with db.ket_noi() as conn:
        loi = [e["ma"] for r in conn.execute("SELECT loi FROM chi_dan WHERE so_hieu_nguon='998/2026/QH16'").fetchall()
               for e in r["loi"]]
    assert "E01_DICH_KHONG_TON_TAI" in loi or "E07_NOI_DUNG_KHONG_KHOP" in loi
    assert "E03_CUM_TU_KHONG_CO" in loi
    assert _so_dong("dieu_luat") == truoc        # tầng 1 không đổi


def test_4_b0_chan_van_ban_muon_khi_van_ban_som_chua_xong(kho, khai_bao):
    khai_bao([_that("12/2017/QH14"), _that("86/2025/QH15")])
    kq = X.phan_tich_van_ban("86/2025/QH15")
    with pytest.raises(X.LoiPipelineB, match="B0"):
        X.ghi(kq, "86/2025/QH15")


def test_5_van_ban_som_den_sau_bi_chan_E05(kho, khai_bao):
    vb_12, vb_86 = _that("12/2017/QH14"), _that("86/2025/QH15")
    # Chỉ khai báo 86/2025 -> xử lý và duyệt hết
    khai_bao([vb_86])
    X.ghi(X.phan_tich_van_ban("86/2025/QH15"), "86/2025/QH15")
    with db.ket_noi() as conn:
        for r in conn.execute("SELECT id FROM de_xuat WHERE so_hieu_nguon='86/2025/QH15' AND trang_thai='cho_duyet'"
                              " ORDER BY valid_from, id").fetchall():
            duyet(conn, r["id"], "kiem_thu")
        ban_86 = {r["so_dieu"]: r["hash"] for r in conn.execute(
            "SELECT so_dieu, hash FROM dieu_luat WHERE nguon_thay_doi @> '[{\"so_hieu\": \"86/2025/QH15\"}]'").fetchall()}
    # Văn bản sớm hơn (12/2017) đến sau
    khai_bao([vb_12, vb_86])
    X.ghi(X.phan_tich_van_ban("12/2017/QH14"), "12/2017/QH14")
    with db.ket_noi() as conn:
        e05 = {e["so_dieu"] for r in conn.execute("SELECT loi FROM chi_dan WHERE so_hieu_nguon='12/2017/QH14'").fetchall()
               for e in r["loi"] if e["ma"] == "E05_SAI_THU_TU"}
        con_nguyen = {r["so_dieu"]: r["hash"] for r in conn.execute(
            "SELECT so_dieu, hash FROM dieu_luat WHERE nguon_thay_doi @> '[{\"so_hieu\": \"86/2025/QH15\"}]'").fetchall()}
        de_xuat_dieu_trung = conn.execute(
            "SELECT count(*) AS n FROM de_xuat WHERE so_hieu_nguon='12/2017/QH14' AND so_dieu = ANY(%s)",
            (list(e05),)).fetchone()["n"]
    assert e05, "phải có Điều bị chặn E05 (Điều mà cả 12/2017 và 86/2025 cùng sửa)"
    assert e05 <= set(ban_86)                     # chỉ chặn đúng các Điều 86/2025 đã sửa
    assert de_xuat_dieu_trung == 0                # không sinh đề xuất chèn vào giữa lịch sử
    assert con_nguyen == ban_86                   # các phiên bản của 86/2025 giữ nguyên
