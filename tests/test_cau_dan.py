"""Kiểm thử ngữ pháp câu dẫn và cụm vị trí (đặc tả 9.2, ca T1-T12) + các mẫu mở rộng."""
import pytest

from lawdata.parsing import vi_tri as VT
from lawdata.amendments.cau_dan import KhongNhanDien, ngu_canh_tu_cau, phan_tich


def _dich(lenh):
    out = []
    for l in lenh:
        for x in l["dich"]:
            out.append(tuple(v for v in (x["so_dieu"], x["khoan"], x["diem"]) if v is not None))
    return out


@pytest.mark.parametrize("cau,ngu_canh,mau,loai,dich", [
    ("Sửa đổi, bổ sung khoản 1 Điều 114 như sau:", None, "M2", "sua_doi", [("114", "1")]),                      # T1
    ("Sửa đổi, bổ sung Điều 49 như sau:", None, "M2", "sua_doi", [("49",)]),                                     # T2
    ("Sửa đổi, bổ sung các khoản 1, 4 và 5 Điều 192 như sau:", None, "M2", "sua_doi",
     [("192", "1"), ("192", "4"), ("192", "5")]),                                                                # T3
    ("Sửa đổi, bổ sung các điều 235, 236, 237, 238 và 239 như sau:", None, "M2", "sua_doi",
     [("235",), ("236",), ("237",), ("238",), ("239",)]),                                                        # T4
    ("Sửa đổi, bổ sung khoản 1 và khoản 6 Điều 63 như sau:", None, "M2", "sua_doi", [("63", "1"), ("63", "6")]),  # T6
    ("Thay thế cụm từ “Tòa án nhân dân cấp huyện” bằng cụm từ “Tòa án nhân dân khu vực” tại khoản 4 Điều 90, "
     "các khoản 1, 3 và 5 Điều 93, khoản 1 Điều 102, khoản 4 Điều 103;", None, "M6", "thay_cum_tu",
     [("90", "4"), ("93", "1"), ("93", "3"), ("93", "5"), ("102", "1"), ("103", "4")]),                         # T7
    ("Bãi bỏ điểm d khoản 1 Điều 80, điểm c khoản 1 Điều 192 và Điều 205.", None, "M5", "bai_bo",
     [("80", "1", "d"), ("192", "1", "c"), ("205",)]),                                                           # T8
    ("Sửa đổi, bổ sung khoản 4 và khoản 5 như sau:", {"dieu": "192"}, "M2", "sua_doi",
     [("192", "4"), ("192", "5")]),                                                                              # T9
    ("Sửa đổi, bổ sung điểm b khoản 2 Điều 68 như sau:", None, "M2", "sua_doi", [("68", "2", "b")]),             # T10
])
def test_mau_co_ban(cau, ngu_canh, mau, loai, dich):
    lenh, m = phan_tich(cau, "nội dung", ngu_canh)
    assert m == mau
    assert lenh[0]["loai_lenh"] == loai
    assert _dich(lenh) == dich


def test_T5_bo_sung_dieu_moi_vao_sau():
    lenh, m = phan_tich("Bổ sung Điều 256a vào sau Điều 256 như sau:", "Điều 256a. ...", None)
    assert m == "M3" and lenh[0]["loai_lenh"] == "bo_sung"
    assert _dich(lenh) == [("256a",)]
    assert lenh[0]["neo"]["so_dieu"] == "256"


def test_T6_khong_bi_tach_menh_de():
    lenh, _ = phan_tich("Sửa đổi, bổ sung khoản 1 và khoản 6 Điều 63 như sau:", "x", None)
    assert len(lenh) == 1


def test_T11_cha_con_khop():
    cha, _ = phan_tich("Sửa đổi, bổ sung các khoản 1, 4 và 5 Điều 192 như sau:", None, None)
    nc = VT.thanh_ngu_canh(cha[0]["dich"][0])
    a, _ = phan_tich("Sửa đổi, bổ sung khoản 1 như sau:", "x", nc)
    b, _ = phan_tich("Sửa đổi, bổ sung khoản 4 và khoản 5 như sau:", "x", nc)
    assert set(_dich(a) + _dich(b)) == set(_dich(cha))


def test_T12_khong_nhan_dien():
    with pytest.raises(KhongNhanDien):
        phan_tich("Một câu không theo mẫu nào cả.", None, None)


# ---------- Mẫu mở rộng (gặp trong văn bản thật) ----------
def test_M1_doi_ten():
    lenh, m = phan_tich("Sửa đổi, bổ sung tên Điều 12 như sau:", "Tên mới", None)
    assert m == "M1" and lenh[0]["loai_lenh"] == "doi_ten"


def test_M3b_bo_sung_dieu_khong_neo():
    lenh, m = phan_tich("Bổ sung Điều 217a như sau:", "Điều 217a. ...", None)
    assert m == "M3b" and _dich(lenh) == [("217a",)]


def test_M4_bo_sung_vao_cuoi():
    lenh, m = phan_tich("Bổ sung điểm d vào khoản 2 Điều 299 như sau:", "d) ...", None)
    assert m == "M4" and _dich(lenh) == [("299", "2", "d")]
    assert lenh[0]["neo"] == {"cuoi_cua": {"so_dieu": "299", "khoan": "2", "diem": None}}


def test_ten_dieu_kem_khoan():
    lenh, _ = phan_tich("Sửa đổi, bổ sung tên điều, các khoản 1, 2 và 3 Điều 195 như sau:", "x", None)
    dich = lenh[0]["dich"]
    assert dich[0].get("ten") and dich[0]["so_dieu"] == "195"
    assert [x["khoan"] for x in dich[1:]] == ["1", "2", "3"]


def test_M8_M9_cau_ghep_nhieu_thao_tac():
    cau = ("Bổ sung cụm từ “Trước khi hành vi phạm tội bị phát giác,” vào đầu điểm c khoản 2; cụm từ “, đã tự nguyện "
           "sửa chữa” vào sau cụm từ “tài sản của người khác” và từ “hợp pháp” vào sau từ “đại diện” tại khoản 3 Điều 29;")
    lenh, m = phan_tich(cau, None, None)
    assert m == "M8+M9"
    assert [l["ngu_canh"]["vi_tri"] for l in lenh] == ["đầu", "sau", "sau"]
    # "điểm c khoản 2" thiếu Điều -> kế thừa Điều 29 từ bên phải
    assert _dich(lenh) == [("29", "2", "c"), ("29", "3"), ("29", "3")]


def test_M6b_thay_dau_truoc_cum_tu():
    cau = ("Thay thế dấu “,” bằng từ “hoặc” trước cụm từ “người đủ 70 tuổi trở lên” tại điểm i khoản 1, trước cụm từ "
           "“tàn ác để phạm tội” tại điểm m khoản 1 Điều 52;")
    lenh, m = phan_tich(cau, None, None)
    assert m == "M6b"
    assert _dich(lenh) == [("52", "1", "i"), ("52", "1", "m")]
    assert lenh[0]["cum_tu_cu"] == "," and lenh[0]["cum_tu_moi"] == "hoặc"


def test_M7_ten_dieu_lan_sang_cac_dieu():
    lenh, _ = phan_tich("Bỏ cụm từ “của Nhà nước” tại tên điều Điều 220 và Điều 221;", None, None)
    assert all(x.get("ten") for x in lenh[0]["dich"])


def test_bai_bo_chuong():
    lenh, m = phan_tich("Bãi bỏ chương XII;", None, None)
    assert m == "M5" and lenh[0]["dich"][0]["chuong"] == "XII"


def test_menh_de_noi_bang_cham_phay_dung_chung_noi_dung():
    lenh, m = phan_tich("Sửa đổi, bổ sung tên điều, khoản 1; bổ sung các khoản 1a, 1b và 1c vào sau khoản 1 như sau:",
                        "x", {"dieu": "32"})
    assert m == "M2+M3"
    assert all(l.get("noi_dung_chung") for l in lenh)


def test_doan():
    assert VT.mo_ta(VT.phan_tich("đoạn 2 khoản 2 Điều 147")[0]) == "đoạn 2 khoản 2 Điều 147"


def test_ngu_canh_tu_tieu_de_khoi():
    nc = ngu_canh_tu_cau("Sửa đổi, bổ sung, bãi bỏ một số khoản của Điều 70 như sau:")
    assert nc["dieu"] == "70"
