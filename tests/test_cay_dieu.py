"""Kiểm thử cây Điều (đặc tả 9.2): nhận dạng dòng, tuần tự hóa ổn định trên toàn bộ 4 bộ luật gốc."""
import pytest

from lawdata.parsing.cay_dieu import (khoa_diem, khoa_so, phan_tich_dieu, phan_tich_van_ban, tuan_tu_hoa)
from lawdata.ingest.nap_bo_luat import chuan_bi

MAU = """Chương I
ĐIỀU KHOẢN CƠ BẢN
Điều 1. Nhiệm vụ
Bộ luật này có nhiệm vụ bảo vệ.
Điều 2. Cơ sở
1. Khoản một:
a) Điểm a;
b) Điểm b.
Dòng tiếp sau điểm b.
2. Khoản hai.
Mục 2
TIÊU ĐỀ MỤC
Điều 3. Điều có tiêu đề dài bị
xuống dòng
Nội dung.""".split("\n")


def test_nhan_dang_va_ngu_canh():
    ds = phan_tich_van_ban(MAU)
    assert [x.dieu.so for x in ds] == ["1", "2", "3"]
    assert ds[0].chuong == "Chương I - ĐIỀU KHOẢN CƠ BẢN"
    d2 = ds[1].dieu
    assert [k.so for k in d2.khoan] == ["1", "2"]
    assert [p.so for p in d2.khoan[0].diem] == ["a", "b"]
    # Đoạn mở đầu bằng chữ hoa sau điểm cuối (điểm đã kết thúc câu) thuộc khoản, không thuộc điểm b
    # (khác đặc tả 3.3; xem BLTTHS Điều 39: bãi bỏ điểm đ không được xóa đoạn "Khi vắng mặt…").
    assert d2.khoan[0].diem[1].van_ban == ["Điểm b."]
    assert d2.khoan[0].van_ban_sau == ["Dòng tiếp sau điểm b."]
    assert tuan_tu_hoa(d2).split("\n")[2:4] == ["b) Điểm b.", "Dòng tiếp sau điểm b."]  # thứ tự trình bày giữ nguyên
    assert ds[2].muc == "Mục 2 - TIÊU ĐỀ MỤC"
    assert ds[2].dieu.tieu_de == "Điều có tiêu đề dài bị xuống dòng"


def test_khoa_sap_xep():
    assert khoa_so("4") < khoa_so("4a") < khoa_so("4b") < khoa_so("5")
    assert khoa_diem("d") < khoa_diem("d1") < khoa_diem("đ") < khoa_diem("e")


@pytest.mark.parametrize("so_hieu,n", [("100/2015/QH13", 426), ("101/2015/QH13", 510),
                                       ("91/2015/QH13", 689), ("92/2015/QH13", 517)])
def test_bo_luat_goc_va_tuan_tu_hoa_on_dinh(so_hieu, n):
    _, _, _, ds = chuan_bi(so_hieu)   # ném lỗi nếu A01-A03
    assert len(ds) == n
    for x in ds:
        a = tuan_tu_hoa(x.dieu)
        b = tuan_tu_hoa(phan_tich_dieu(x.dieu.so, x.dieu.tieu_de, a))
        c = tuan_tu_hoa(phan_tich_dieu(x.dieu.so, x.dieu.tieu_de, b))
        assert a == b == c, f"Điều {x.dieu.so} không ổn định"
