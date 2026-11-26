"""Nghị quyết HĐTP sửa nghị quyết HĐTP (việc 1.2): NQ 01/2022 và NQ 02/2025 sửa NQ 02/2018 (án treo), 04/2016, 03/2024.

Phần 1 không cần DB: phân tích văn bản (khối sửa nghị quyết, mẫu câu, biểu mẫu bị từ chối sẵn, bỏ qua nghị quyết chưa nạp).
Phần 2 chạy trên DB thử sau `python -m lawdata.chay_thu`: phiên bản hướng dẫn mới đúng ngày, đúng nội dung.
"""
from datetime import date

import psycopg
import pytest

from lawdata.amendments.ap_lenh import thay_trong_chuoi
from lawdata.amendments.cau_dan import phan_tich
from lawdata.amendments.xu_ly_sua_doi import LY_DO_BIEU_MAU, phan_tich_van_ban

DSN_THU = "postgresql://phapluat:phapluat@localhost:5433/phapluat_test"


def _hang(so_hieu):
    return {h["tho"].vi_tri: h for h in phan_tich_van_ban(so_hieu)["hang"]}


def test_01_2022_moi_chi_dan_deu_hieu_hoac_tu_choi_bieu_mau():
    kq = phan_tich_van_ban("01/2022/NQ-HĐTP")
    assert kq["bang"] == "huong_dan" and kq["tac_dong_den"] == ["02/2018/NQ-HĐTP"]
    assert kq["hieu_luc"].chung == date(2022, 5, 10)
    h = _hang("01/2022/NQ-HĐTP")
    assert h["khoản 1 Điều 2"]["lenh"][0]["loai_lenh"] == "bai_bo"            # Bãi bỏ Điều 9
    assert h["khoản 2 Điều 2"]["trang_thai"] == "tu_choi"                     # Bãi bỏ Mẫu số 01-HS
    assert h["khoản 2 Điều 2"]["ly_do"] == LY_DO_BIEU_MAU
    assert h["điểm b khoản 1 Điều 1"]["mau"] == "M4b"                         # Bổ sung khoản 6 Điều 2
    khong_hieu = [v for v in h.values() if not v["tho"].la_cha and v["trang_thai"] not in ("da_nhan_dien", "tu_choi")]
    assert not khong_hieu


def test_02_2025_bo_qua_nghi_quyet_chua_nap():
    kq = phan_tich_van_ban("02/2025/NQ-HĐTP")
    # 03/2016 (Luật Phá sản) và 04/2019 (quy trình án lệ) không thuộc 26 nghị quyết đã nạp
    assert kq["tac_dong_den"] == ["04/2016/NQ-HĐTP", "02/2018/NQ-HĐTP", "03/2024/NQ-HĐTP"]
    bieu_mau = [h for h in kq["hang"] if h["trang_thai"] == "tu_choi"]
    assert len(bieu_mau) == 2 and all("mẫu số" in h["tho"].cau_dan for h in bieu_mau)


def test_mau_m4b_bo_sung_khoan_khong_noi_vao():
    lenh, mau = phan_tich("Bổ sung khoản 6 Điều 2 như sau:", "6. Nội dung mới.", None)
    assert mau == "M4b"
    assert lenh[0]["neo"] == {"cuoi_cua": {"so_dieu": "2", "khoan": None, "diem": None}}


def test_thay_cum_tu_khong_phan_biet_cho_dat_dau():
    s, n = thay_trong_chuoi("của Toà án nhân dân tỉnh T;", "Tòa án nhân dân tỉnh T", "Tòa án cấp sơ thẩm", None)
    assert n == 1 and s == "của Tòa án cấp sơ thẩm;"
    s, n = thay_trong_chuoi("Tổ chức hoạt động", "hoạt", "x", None)   # "hoạt" không phải oa cuối từ: không đổi gì
    assert n == 1


@pytest.fixture(scope="module")
def thu():
    try:
        c = psycopg.connect(DSN_THU)
        r = c.execute("SELECT trang_thai_xu_ly FROM van_ban_sua_doi WHERE so_hieu='02/2025/NQ-HĐTP'").fetchone()
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"chưa có DB thử: {e}")
    if not r:
        pytest.skip("DB thử chưa xử lý nghị quyết sửa nghị quyết: chạy python -m lawdata.chay_thu")
    yield c
    c.close()


def _ban(c, so_hieu, dieu):
    return c.execute("SELECT valid_from, valid_to, noi_dung, lenh_ket_thuc FROM huong_dan WHERE so_hieu=%s AND so_dieu=%s"
                     " ORDER BY valid_from", (so_hieu, dieu)).fetchall()


def test_nq_02_2018_co_phien_ban_theo_hai_lan_sua(thu):
    for sh in ("01/2022/NQ-HĐTP", "02/2025/NQ-HĐTP"):
        assert thu.execute("SELECT trang_thai_xu_ly FROM van_ban_sua_doi WHERE so_hieu=%s", (sh,)).fetchone()[0] == "da_xu_ly"
    d2 = _ban(thu, "02/2018/NQ-HĐTP", "2")
    assert [x[0] for x in d2] == [date(2018, 7, 1), date(2022, 5, 10)]
    assert "6. Khi xem xét, quyết định cho bị cáo hưởng án treo" in d2[-1][2]
    d9 = _ban(thu, "02/2018/NQ-HĐTP", "9")
    assert d9[-1][1] == date(2022, 5, 10) and d9[-1][3]["loai_lenh"] == "bai_bo"
    assert _ban(thu, "02/2018/NQ-HĐTP", "4a")[0][0] == date(2022, 5, 10)
    d11 = _ban(thu, "02/2018/NQ-HĐTP", "11")
    assert d11[-1][0] == date(2025, 7, 1) and "03 ngày làm việc" in d11[-1][2]


def test_03_2024_thay_cum_tu_du_viet_toa_kieu_cu(thu):
    d3 = _ban(thu, "03/2024/NQ-HĐTP", "3")
    assert d3[-1][0] == date(2025, 7, 1)
    assert "Tòa án cấp sơ thẩm" in d3[-1][2] and "tỉnh T" not in d3[-1][2]
