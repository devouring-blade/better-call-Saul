"""Lệnh thay thế do người quản trị chọn (lawdata/amendments/lenh_thay_the.yaml): BLTTHS Điều 496 theo cách hiểu của VBHN."""
from lawdata.amendments import xu_ly_sua_doi as X
from lawdata.amendments.ap_lenh import ap_nhom, TrangThaiDieu
from lawdata.parsing.cay_dieu import phan_tich_dieu

TEN_GOC = ("Sự có mặt của người làm chứng, người giám định, người đang chấp hành án phạt tù tại Việt Nam ở nước ngoài;"
           " người làm chứng, người giám định, người đang chấp hành án phạt tù tại nước ngoài ở Việt Nam")
THAN = ("1. Cơ quan có thẩm quyền của Việt Nam có thể đề nghị cho người làm chứng, người giám định, người đang chấp hành án phạt tù có mặt ở Việt Nam.\n"
        "2. Cơ quan có thẩm quyền của Việt Nam có thể cho phép người làm chứng, người giám định, người đang chấp hành án phạt tù có mặt ở nước đã đề nghị.")


def _cd_496():
    return next(h for h in X.phan_tich_van_ban("103/2025/QH15")["hang"] if h["tho"].vi_tri == "điểm g khoản 1 Điều 40")


def test_chi_dan_496_dung_lenh_thay_the():
    h = _cd_496()
    assert h["trang_thai"] == "nhap_tay" and h["mau"] == "nhap_tay"
    assert [l["loai_lenh"] for l in h["lenh"]] == ["bo_sung_cum_tu", "thay_cum_tu"]
    assert "17/VBHN-VPQH" in h["lenh"][0]["can_cu"]


def test_ap_lenh_cho_ket_qua_nhu_vbhn():
    goc = TrangThaiDieu("496", phan_tich_dieu("496", TEN_GOC, THAN))
    lenh = [dict(l, _thu_tu=(1, i), _chi_dan_id=1) for i, l in enumerate(_cd_496()["lenh"])]
    moi = ap_nhom(goc, lenh)
    assert moi.tieu_de == ("Sự có mặt của người làm chứng, người giám định, người đang chấp hành án phạt tù tại Việt Nam ở nước ngoài;"
                           " người làm chứng, người giám định, người đang bị tạm giam, người đang chấp hành án phạt tù tại nước ngoài ở Việt Nam")
    assert moi.noi_dung().count("người giám định, người đang bị tạm giam,") == 2


def test_khong_ap_khi_cau_dan_doi(monkeypatch):
    goc = X.lenh_thay_the()
    k = ("103/2025/QH15", "điểm g khoản 1 Điều 40")
    monkeypatch.setattr(X, "lenh_thay_the", lambda: {k: {**goc[k], "cau_dan": "câu dẫn khác"}})
    assert _cd_496()["trang_thai"] == "da_nhan_dien"   # quay về lệnh máy hiểu
