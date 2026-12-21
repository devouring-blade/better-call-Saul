"""Lệnh sửa và cách áp một lệnh vào một Điều. Agent chỉ sinh ra 5 loại lệnh:

  thay         thay cả Điều / một khoản / một điểm bằng các dòng chép từ văn bản sửa đổi (Điều chưa có = thêm Điều mới)
  chen         chèn các dòng vào cuối Điều / cuối khoản / ngay sau một điểm
  bai_bo       bỏ cả Điều / một khoản / một điểm
  thay_cum_tu  thay (hoặc bỏ) một cụm từ trong Điều / khoản / điểm, hoặc trong tên Điều
  doi_ngay     đổi ngày bắt đầu có hiệu lực của cả bộ luật (không sửa Điều nào; builder.py xử lý)

ap_lenh() làm việc trên Điều ở dạng {tieu_de, dong: [các dòng], bai_bo}.
"""
from __future__ import annotations

import re

from law_builder.parse.splitter import RE_DIEM, RE_DIEU, RE_KHOAN


class LoiLenh(Exception):
    """Lệnh không áp được (không thấy khoản, không thấy cụm từ...). Báo lại cho agent để nó sửa."""


def thu_tu(so: str) -> tuple[int, str]:
    """Khóa xếp số Điều: 217 < 217a < 218."""
    return int(re.match(r"\d+", so).group()), so


def _khoang(dong: list[str], khoan: str | None, diem: str | None) -> tuple[int, int]:
    """Vị trí [đầu, cuối) của khoản / điểm trong các dòng của Điều. Không nêu khoản, điểm thì là cả Điều."""
    a, b = 0, len(dong)
    for mau, so, ten in ((RE_KHOAN, khoan, "khoản"), (RE_DIEM, diem, "điểm")):
        if so is None:
            continue
        moc = [i for i in range(a, b) if mau.match(dong[i])]      # mọi dòng mở khoản (điểm) trong khoảng đang xét
        dau = next((i for i in moc if mau.match(dong[i]).group(1) == so), None)
        if dau is None:
            raise LoiLenh(f"không thấy {ten} {so}")
        cuoi = next((i for i in moc if i > dau), None)
        if cuoi is None and mau is RE_DIEM and not dong[dau].endswith(":"):
            cuoi = dau + 1      # điểm cuối của khoản: chỉ một dòng, đoạn văn sau nó thuộc về khoản
        a, b = dau, b if cuoi is None else cuoi
    return a, b


def _viet_hoa_dau(s: str) -> str:
    return s[:1].upper() + s[1:]


def _thay_cum_tu(d: dict, lenh: dict, a: int, b: int) -> None:
    """Thay cụm từ lenh["cu"] bằng lenh["moi"] trong các dòng [a, b) của Điều d và / hoặc trong tên Điều."""
    cu, moi = lenh["cu"], lenh.get("moi")
    mau = re.compile("|".join(map(re.escape, [cu, _viet_hoa_dau(cu)])))     # cả khi cụm từ đứng đầu câu (viết hoa)

    def doi(dong: str) -> str:
        def cum_moi(m: re.Match) -> str:
            return moi if m.group() == cu else _viet_hoa_dau(moi)
        return mau.sub(cum_moi, dong).strip()

    chi_sua_ten = bool(lenh.get("ten_dieu"))
    ca_dieu = not lenh.get("khoan") and not lenh.get("diem")
    sua_ten = chi_sua_ten or ca_dieu                                        # nêu cả Điều thì sửa cả tên Điều
    than = [] if chi_sua_ten else d["dong"][a:b]
    noi_tim = than + ([d["tieu_de"]] if sua_ten else [])
    if not mau.search("\n".join(noi_tim)):
        raise LoiLenh(f"không thấy cụm từ «{cu}»")
    if than:
        d["dong"][a:b] = [doi(dong) for dong in than]
    if sua_ten:
        d["tieu_de"] = doi(d["tieu_de"])


def ap_lenh(d: dict | None, lenh: dict) -> dict:
    """Điều đang có (None nếu chưa có) + một lệnh -> Điều mới. Điều ở dạng {tieu_de, dong, bai_bo}."""
    loai, khoan, diem = lenh["lenh"], lenh.get("khoan"), lenh.get("diem")
    moi = lenh.get("moi")
    if d is None or d["bai_bo"]:
        if loai != "thay" or khoan or not RE_DIEU.match(moi[0]):
            raise LoiLenh("Điều này chưa có (hoặc đã bãi bỏ): chỉ thêm được bằng lệnh thay cả Điều, "
                          "dòng đầu là 'Điều ...'")
        d = {"tieu_de": "", "dong": [], "bai_bo": False}
    d = {**d, "dong": list(d["dong"])}                                      # bản sao, không sửa Điều đưa vào
    a, b = _khoang(d["dong"], khoan, diem)
    if loai == "thay":
        dong_dau = RE_DIEU.match(moi[0])
        if not khoan and not diem and dong_dau:                             # dòng đầu là "Điều 173. Tên điều"
            d["tieu_de"] = dong_dau.group(2)
            moi = moi[1:]
        d["dong"][a:b] = moi
    elif loai == "chen":
        d["dong"][b:b] = moi
    elif loai == "bai_bo":
        if khoan or diem:
            del d["dong"][a:b]
        else:
            d.update(bai_bo=True, dong=[])
    elif loai == "thay_cum_tu":
        _thay_cum_tu(d, lenh, a, b)
    else:
        raise LoiLenh(f"không có lệnh {loai}")
    return d
