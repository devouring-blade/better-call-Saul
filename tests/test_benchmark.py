"""Kiểm thử benchmark/: rút nhãn Điều từ câu trả lời, tách câu từ file docx."""
from pathlib import Path

import pytest

from benchmark.nhan import rut_nhan
from benchmark.tach import tach_thu_muc


def test_dieu_kem_ten_bo_luat():
    assert rut_nhan("Theo điểm h Điều 138 BLTTDS năm 2015 và khoản 2 Điều 139 Bộ luật tố tụng dân sự.") == \
        ["BLTTDS - 138", "BLTTDS - 139"]


def test_bo_luat_cu_va_van_ban_khac_bi_bo():
    t = ("Bộ luật Dân sự năm 2005 quy định tại Điều 663; Điều 669 Bộ luật Dân sự năm 2005, "
         "Điều 644 Bộ luật Dân sự năm 2015. Theo Điều 4 Nghị quyết số 04/2025/NQ-HĐTP, "
         "điểm b khoản 3 Điều 4 của Luật sửa đổi, bổ sung một số điều của Bộ luật Hình sự.")
    assert rut_nhan(t) == ["BLDS - 644"]


def test_danh_sach_dieu():
    assert rut_nhan("quy định tại Điều 51 và Điều 52 của Bộ luật Hình sự") == ["BLHS - 51", "BLHS - 52"]
    assert rut_nhan("khoản 1 các điều 134, 135 và 226 của Bộ luật hình sự 2015") == \
        ["BLHS - 134", "BLHS - 135", "BLHS - 226"]


def test_dieu_tron_lay_bo_luat_phia_truoc():
    assert rut_nhan("Theo Điều 478 Bộ luật Dân sự 2015 ... Theo quy định tại điều 351, ông A phải bồi thường.") == \
        ["BLDS - 478", "BLDS - 351"]
    assert rut_nhan("Tội mua bán trái phép chất ma túy (Điều 251) mà chưa thi hành án") == ["BLHS - 251"]


def test_trong_ngoac_kep_khong_tinh():
    assert rut_nhan("Điều 321 Bộ luật Hình sự quy định: “… tội quy định tại Điều 322 của Bộ luật này …”") == \
        ["BLHS - 321"]


RAW = Path(__file__).resolve().parents[1] / "benchmark" / "raw_data"


@pytest.mark.skipif(not RAW.exists(), reason="không có benchmark/raw_data")
def test_tach_du_cau():
    cau = {c["id"]: c for c in tach_thu_muc(RAW)}
    assert len(cau) == 1257
    c = cau["DS-0001"]
    assert (c["linh_vuc"], c["nguon"], c["ngay"]) == ("dan_su", "vksndtc", "2026-04-09")
    assert c["url"].endswith("ItemID=4718")
    assert rut_nhan(c["tra_loi"], c["cau_hoi"]) == ["BLTTDS - 138", "BLTTDS - 139"]
    assert cau["VM-0001"]["nguon"] == "tandtc" and cau["VM-0001"]["ngay"] == "2026"


CSV = RAW.parent / "benchmark.csv"


@pytest.mark.skipif(not CSV.exists(), reason="chưa chạy python -m benchmark")
def test_file_khong_co_cau_trong_nhan():
    import csv
    dong = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
    assert dong and all(d["nhan"].strip() for d in dong)
    ids = {d["id"] for d in dong}
    assert "DS-0001" in ids and "DS-0160" not in ids     # DS-0160 chỉ trích nghị định → bị vứt
