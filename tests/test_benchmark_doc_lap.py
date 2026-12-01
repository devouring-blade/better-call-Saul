"""Chỉ số "khớp không nhờ sửa theo VBHN": hoàn lại chỗ sửa nguồn chỉ căn cứ VBHN rồi so lại (không cần DB)."""
from lawdata.benchmark.doi_chieu_vbhn import nho_sua_theo_vbhn
from lawdata.benchmark.sua_chinh_ta import sua_chi_theo_vbhn
from lawdata.parsing.chuan_hoa import chuan_hoa_so_sanh

SUA = [{"so_hieu": "100/2015/QH13", "dieu": "136", "sai": "sức khỏe cho 02 người trở",
        "dung": "sức khỏe của 02 người trở", "so_lan": 1},
       {"so_hieu": "12/2017/QH14", "dieu": None, "sai": "Làm từ 02 đến 05 con dấu",
        "dung": "Làm từ 02 con dấu, tài liệu hoặc giấy tờ khác đến 05 con dấu", "so_lan": 1}]


def _so(bo_luat, sd, nguon, nd, vbhn):
    return nho_sua_theo_vbhn(bo_luat, sd, nguon, "Tên", nd, chuan_hoa_so_sanh("Tên"), chuan_hoa_so_sanh(vbhn), SUA)


def test_khop_nho_sua_ban_goc():
    nd = "a) Gây tổn hại sức khỏe của 02 người trở lên;"
    assert _so("100/2015/QH13", "136", [], nd, nd)


def test_khop_doc_lap_khi_dieu_khac():
    nd = "a) Gây tổn hại sức khỏe của 02 người trở lên;"
    assert _so("100/2015/QH13", "137", [], nd, nd) == []


def test_sua_luat_sua_doi_ap_theo_nguon():
    nd = "a) Làm từ 02 con dấu, tài liệu hoặc giấy tờ khác đến 05 con dấu;"
    assert _so("100/2015/QH13", "341", ["12/2017/QH14"], nd, nd)
    assert _so("100/2015/QH13", "341", [], nd, nd) == []  # phiên bản không do 12/2017 tạo ra


def test_cho_sua_da_bi_thay_khong_tinh():
    # Luật sửa đổi sau đó đã viết lại đoạn này: kho không còn chữ đã sửa -> khớp không nhờ sửa.
    nd = "a) Gây tổn hại sức khỏe cho người khác;"
    assert _so("100/2015/QH13", "136", [], nd, nd) == []


def test_so_danh_dau_chi_theo_vbhn():
    ds = sua_chi_theo_vbhn()
    assert len(ds) == 17
    assert all(x["so_hieu"] in ("100/2015/QH13", "12/2017/QH14", "92/2015/QH13") for x in ds)
