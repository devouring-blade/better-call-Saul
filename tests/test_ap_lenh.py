"""Kiểm thử áp lệnh (đặc tả 9.2): mỗi loại lệnh một ca đúng và ca sai theo mã lỗi, trên Điều giả lập nhỏ."""
import pytest

from lawdata.parsing.cay_dieu import phan_tich_dieu
from lawdata.amendments.ap_lenh import (LoiLenh, TrangThaiDieu, ap_nhom, chen_trong_chuoi, thay_trong_chuoi)

NOI_DUNG = """1. Khoản một gây thiệt hại về tài sản:
a) Điểm a có thai, người đủ 70 tuổi;
b) Gây thiệt hại về tài sản từ 100 đồng.
2. Khoản hai thuộc trung ương."""


def tt():
    return TrangThaiDieu("10", phan_tich_dieu("10", "Tội thử nghiệm", NOI_DUNG), "Phần thứ nhất", "Chương I", None)


def L(loai, dich, **kw):
    d = {"loai_lenh": loai, "dich": dich, "neo": None, "cum_tu_cu": None, "cum_tu_moi": None, "ngu_canh": None,
         "noi_dung": None}
    d.update(kw)
    return d


def V(khoan=None, diem=None, ten=False):
    x = {"so_dieu": "10", "khoan": khoan, "diem": diem}
    if ten:
        x["ten"] = True
    return x


def test_sua_doi_khoan():
    moi = ap_nhom(tt(), [L("sua_doi", [V("2")], noi_dung="2. Khoản hai mới.")])
    assert moi.noi_dung().endswith("2. Khoản hai mới.")


def test_sua_doi_khoan_khong_ton_tai_E01():
    with pytest.raises(LoiLenh) as e:
        ap_nhom(tt(), [L("sua_doi", [V("5")], noi_dung="5. X.")])
    assert e.value.ma in ("E01_DICH_KHONG_TON_TAI", "E07_NOI_DUNG_KHONG_KHOP")


def test_sua_doi_noi_dung_sai_cap_E07():
    with pytest.raises(LoiLenh) as e:
        ap_nhom(tt(), [L("sua_doi", [V("2")], noi_dung="a) không phải khoản")])
    assert e.value.ma == "E07_NOI_DUNG_KHONG_KHOP"


def test_sua_doi_ca_dieu():
    moi = ap_nhom(tt(), [L("sua_doi", [V()], noi_dung="Điều 10. Tên mới\nNội dung mới.")])
    assert moi.tieu_de == "Tên mới" and moi.noi_dung() == "Nội dung mới."


def test_bo_sung_khoan_vao_sau_va_E02():
    moi = ap_nhom(tt(), [L("bo_sung", [V("1a")], neo={"so_dieu": "10", "khoan": "1", "diem": None},
                           noi_dung="1a. Khoản chèn.")])
    assert [k.so for k in moi.cay.khoan] == ["1", "1a", "2"]
    with pytest.raises(LoiLenh) as e:
        ap_nhom(tt(), [L("bo_sung", [V("2")], neo={"cuoi_cua": {"so_dieu": "10"}}, noi_dung="2. Trùng.")])
    assert e.value.ma == "E02_DICH_DA_TON_TAI"


def test_bo_sung_diem_vao_cuoi():
    moi = ap_nhom(tt(), [L("bo_sung", [V("1", "c")], neo={"cuoi_cua": {"so_dieu": "10", "khoan": "1"}},
                           noi_dung="c) Điểm c mới.")])
    assert [p.so for p in moi.cay.khoan[0].diem] == ["a", "b", "c"]


def test_bai_bo_diem_khong_danh_so_lai():
    moi = ap_nhom(tt(), [L("bai_bo", [V("1", "a")])])
    assert [p.so for p in moi.cay.khoan[0].diem] == ["b"]


def test_bai_bo_ca_dieu_va_E11():
    moi = ap_nhom(tt(), [L("bai_bo", [V()])])
    assert moi.bai_bo
    with pytest.raises(LoiLenh) as e:
        ap_nhom(tt(), [L("bai_bo", [V()]), L("sua_doi", [V("2")], noi_dung="2. x")])
    assert e.value.ma == "E11_BAI_BO_KEM_LENH_KHAC"


def test_thay_cum_tu_giu_viet_hoa_dau_cau():
    # "gây thiệt hại về tài sản" viết thường trong VB sửa đổi nhưng đầu điểm b viết hoa
    moi = ap_nhom(tt(), [L("thay_cum_tu", [V("1", "b")], cum_tu_cu="gây thiệt hại về tài sản",
                           cum_tu_moi="gây thất thoát, lãng phí")])
    assert "b) Gây thất thoát, lãng phí từ 100 đồng." in moi.noi_dung()


def test_thay_cum_tu_E03():
    with pytest.raises(LoiLenh) as e:
        ap_nhom(tt(), [L("thay_cum_tu", [V("2")], cum_tu_cu="không có", cum_tu_moi="x")])
    assert e.value.ma == "E03_CUM_TU_KHONG_CO"


def test_thay_cum_tu_khong_phan_biet_hoa_thuong_co_canh_bao():
    # chữ hoa ở giữa cụm ("Trung ương") không khớp chặt với "trung ương" của bản gốc -> khớp nới + W05
    moi = ap_nhom(tt(), [L("thay_cum_tu", [V("2")], cum_tu_cu="thuộc Trung ương", cum_tu_moi="thuộc tỉnh")])
    assert "thuộc tỉnh" in moi.noi_dung()
    assert moi.canh_bao and moi.canh_bao[0]["ma"] == "W05_KHONG_PHAN_BIET_HOA_THUONG"


def test_thay_dau_phay_truoc_cum_tu():
    moi = ap_nhom(tt(), [L("thay_cum_tu", [V("1", "a")], cum_tu_cu=",", cum_tu_moi="hoặc",
                           ngu_canh={"vi_tri": "trước", "cum_tu": "người đủ 70 tuổi"})])
    assert "a) Điểm a có thai hoặc người đủ 70 tuổi;" in moi.noi_dung()


def test_bo_sung_cum_tu_dau_va_sau():
    moi = ap_nhom(tt(), [
        L("bo_sung_cum_tu", [V("1", "b")], cum_tu_moi="Trước khi phát giác,", ngu_canh={"vi_tri": "đầu", "cum_tu": None}),
        L("bo_sung_cum_tu", [V("2")], cum_tu_moi=", đặc khu", ngu_canh={"vi_tri": "sau", "cum_tu": "trung ương"}),
    ])
    nd = moi.noi_dung()
    assert "b) Trước khi phát giác, gây thiệt hại về tài sản từ 100 đồng." in nd
    assert "2. Khoản hai thuộc trung ương, đặc khu." in nd


def test_bo_cum_tu_tieu_de():
    moi = ap_nhom(tt(), [L("bo_cum_tu", [V(ten=True)], cum_tu_cu="thử nghiệm", cum_tu_moi="")])
    assert moi.tieu_de == "Tội"


def test_khong_thay_doi_E04():
    with pytest.raises(LoiLenh) as e:
        ap_nhom(tt(), [L("sua_doi", [V("2")], noi_dung="2. Khoản hai thuộc trung ương.")])
    assert e.value.ma == "E04_KHONG_THAY_DOI"


def test_ghep_chuoi_dau_cau():
    assert thay_trong_chuoi("a, b", ",", "hoặc", {"vi_tri": "trước", "cum_tu": "b"})[0] == "a hoặc b"
    assert chen_trong_chuoi("phạt tù", "phạt tiền hoặc", {"vi_tri": "trước", "cum_tu": "phạt tù"})[0] == "phạt tiền hoặc phạt tù"
    assert thay_trong_chuoi("x, kinh tế, lao động và y", ", kinh tế, lao động", "", None)[0] == "x và y"
