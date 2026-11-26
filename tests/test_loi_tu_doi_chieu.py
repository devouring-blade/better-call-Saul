"""Ba lỗi phát hiện khi đối chiếu tầng 1 với VBHN (20/11/2026) — mỗi lỗi một ca kiểm thử."""
from lawdata.parsing.cay_dieu import phan_tich_dieu, tach_diem_dinh_dong, tuan_tu_hoa
from lawdata.amendments.ap_lenh import TrangThaiDieu, ap_nhom
from lawdata.amendments.cau_dan import phan_tich


def _ap(cay, cau, noi_dung, so_dieu):
    lenh, _ = phan_tich(cau, noi_dung, {"dieu": so_dieu})
    for l in lenh:
        l.setdefault("ngay_hieu_luc", "2024-07-01")
    return ap_nhom(TrangThaiDieu(so_dieu, cay), lenh).cay


def test_sua_doan_mo_dau_khoan_giu_cac_diem():
    """BLTTDS Điều 317, Luật 19/2023: "Sửa đổi, bổ sung đoạn mở đầu khoản 1" chỉ thay câu dẫn, giữ điểm a–c."""
    cay = phan_tich_dieu("317", "Điều kiện áp dụng thủ tục rút gọn",
                         "1. Tòa án giải quyết vụ án theo thủ tục rút gọn khi có đủ các điều kiện sau đây:\n"
                         "a) Điều kiện một;\nb) Điều kiện hai;\nc) Điều kiện ba.\n2. Khoản hai.")
    moi = _ap(cay, "Sửa đổi, bổ sung đoạn mở đầu khoản 1 như sau:",
              "1. Trừ trường hợp quy định tại khoản 5 Điều này, Tòa án giải quyết vụ án theo thủ tục rút gọn khi có đủ các điều kiện sau đây:",
              "317")
    k1 = moi.khoan[0]
    assert k1.van_ban == ["Trừ trường hợp quy định tại khoản 5 Điều này, Tòa án giải quyết vụ án theo thủ tục rút gọn khi có đủ các điều kiện sau đây:"]
    assert [p.so for p in k1.diem] == ["a", "b", "c"]


def test_bai_bo_diem_cuoi_giu_doan_cua_khoan():
    """BLTTHS Điều 39, Luật 59/2024: bãi bỏ điểm đ khoản 1 không được xóa đoạn "Khi vắng mặt…" của khoản."""
    cay = phan_tich_dieu("39", "Nhiệm vụ, quyền hạn",
                         "1. Cấp trưởng có những nhiệm vụ, quyền hạn:\na) Một;\nb) Hai;\nđ) Giao người dưới 18 tuổi.\n"
                         "Khi vắng mặt, cấp trưởng ủy quyền cho một cấp phó.\n2. Khoản hai.")
    moi = _ap(cay, "Bãi bỏ điểm đ khoản 1 Điều 39.", None, "39")
    assert [p.so for p in moi.khoan[0].diem] == ["a", "b"]
    assert "Khi vắng mặt, cấp trưởng ủy quyền cho một cấp phó." in tuan_tu_hoa(moi)


def test_nhieu_diem_chung_mot_doan():
    """BLHS Điều 397 (file gốc): "b) …; c) …; d) …" chung một đoạn phải thành ba điểm."""
    assert tach_diem_dinh_dong("b) Đối với chỉ huy hoặc cấp trên; c) Vì lý do công vụ của nạn nhân; d) Trong khu vực có chiến sự;") == \
        ["b) Đối với chỉ huy hoặc cấp trên;", "c) Vì lý do công vụ của nạn nhân;", "d) Trong khu vực có chiến sự;"]
    # Không cắt khi chữ cái sau không phải điểm kế tiếp (đây là dẫn chiếu trong câu)
    s = "a) Vi phạm điểm b khoản 1; c) không phải điểm kế tiếp;"
    assert tach_diem_dinh_dong(s) == [s]
