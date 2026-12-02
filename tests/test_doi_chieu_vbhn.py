"""Đọc danh sách văn bản được hợp nhất ở phần đầu VBHN (pipeline E)."""
import pytest

from lawdata.kiem_chung.doi_chieu_vbhn import DS_HN


@pytest.mark.parametrize("dong, so, ngay", [
    ("3. Luật Phòng, chống bạo lực gia đình số 13/2022/QH15 ngày 14 tháng 11 năm 2022 của Quốc hội, "
     "có hiệu lực kể từ ngày 01 tháng 7 năm 2023;", "13/2022/QH15", ("01", "7", "2023")),
    ("8. Luật Thi hành tạm giữ, tạm giam và cấm đi khỏi nơi cư trú số 128/2025/QH15 ngày 10 tháng 12 năm 2025 "
     "của Quốc hội, có hiệu lực kể từ ngày 01 tháng 7 năm 2026.", "128/2025/QH15", ("01", "7", "2026")),
    ("4. Luật Bảo vệ quyền lợi người tiêu dùng số 19/2023/QH15 ngày 20 tháng 6 năm 2023 của Quốc hội, "
     "có hiệu lực kể từ ngày 01 tháng 7 năm 2024.", "19/2023/QH15", ("01", "7", "2024")),
])
def test_ten_luat_co_dau_phay(dong, so, ngay):
    m = DS_HN.match(dong)
    assert m, dong
    assert m.group("so") == so
    assert (m.group("d"), m.group("m"), m.group("y")) == ngay
