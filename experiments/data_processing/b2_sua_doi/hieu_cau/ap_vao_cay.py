"""B6: áp lệnh lên cây Điều (đặc tả 5.7) + kiểm tra lỗi E01-E11 (5.8).

Hàm chính: ap_nhom(trang_thai_goc, cac_lenh) -> trang_thai_moi.
Mỗi lệnh ở đây là 'lệnh con': dich chỉ còn các vị trí thuộc đúng một Điều.
"""
from __future__ import annotations

import copy
import re
import unicodedata
from dataclasses import dataclass

from experiments.data_processing.b2_sua_doi.hieu_cau.cay_dieu import (RE_KHOAN, Diem, Dieu, Khoan, khoa_so, phan_tich_cac_dieu,
                        phan_tich_diem, phan_tich_khoan, tuan_tu_hoa)


class LoiLenh(Exception):
    def __init__(self, ma: str, chi_tiet: str):
        super().__init__(f"{ma}: {chi_tiet}")
        self.ma = ma
        self.chi_tiet = chi_tiet


@dataclass
class TrangThaiDieu:
    so_dieu: str
    cay: Dieu | None          # None: Điều chưa từng có
    phan: str | None = None
    chuong: str | None = None
    muc: str | None = None
    bai_bo: bool = False      # phiên bản cuối đã bị bãi bỏ / nhóm này bãi bỏ Điều
    canh_bao: list = None     # cảnh báo phát sinh khi áp lệnh (W05...)

    @property
    def tieu_de(self) -> str:
        return self.cay.tieu_de if self.cay else ""

    def noi_dung(self) -> str:
        return tuan_tu_hoa(self.cay) if self.cay else ""


# ---------- Ghép chuỗi ----------
_DAU_DINH_TRAI = ",.;:)]”!?"
_DAU_DINH_PHAI = "([“"


def noi(trai: str, phai: str) -> str:
    """Ghép hai đoạn với đúng một khoảng trắng nếu cần."""
    t, p = trai.rstrip(), phai.lstrip()
    if not t:
        return p
    if not p:
        return t
    if p[0] in _DAU_DINH_TRAI or t[-1] in _DAU_DINH_PHAI:
        return t + p
    return t + " " + p


def _bien(cum: str) -> tuple[str, str]:
    """Ranh giới từ: không khớp giữa một từ khác."""
    trai = r"(?<![\wđĐ])" if cum[:1].isalnum() else ""
    phai = r"(?![\wđĐ])" if cum[-1:].isalnum() else ""
    return trai, phai


_THANH = "̣̀́̃̉"   # huyền, sắc, ngã, hỏi, nặng (dạng tách dấu)


def _hai_kieu_dau(tu: str) -> list[str]:
    """Một từ kết thúc bằng oa/oe/uy có thanh: cả hai cách đặt dấu (kiểu mới "tòa", kiểu cũ "toà") là cùng một chữ."""
    nfd = unicodedata.normalize("NFD", tu)
    thanh = [c for c in nfd if c in _THANH]
    tron = "".join(c for c in nfd if c not in _THANH)
    if len(thanh) != 1 or tron[-2:].lower() not in ("oa", "oe", "uy") or tron[-3:-2].lower() == "q":
        return [tu]
    t = thanh[0]
    return [unicodedata.normalize("NFC", tron[:-2] + tron[-2] + t + tron[-1]),
            unicodedata.normalize("NFC", tron[:-1] + tron[-1] + t)]


def _esc(s: str) -> str:
    """re.escape từng từ, mỗi từ chấp nhận cả hai cách đặt dấu thanh."""
    out = []
    for tu in re.split(r"(\s+)", s):
        bien = _hai_kieu_dau(tu) if tu and not tu.isspace() else [tu]
        out.append(re.escape(bien[0]) if len(bien) == 1 else "(?:" + "|".join(re.escape(b) for b in bien) + ")")
    return "".join(out)


def _mau(cum: str) -> str:
    """Mẫu regex cho cụm từ: chữ cái đầu không phân biệt hoa/thường (văn bản sửa đổi thường viết
    thường cụm từ dù trong luật nó đứng đầu câu và viết hoa), có ranh giới từ; "òa"/"oà" coi như nhau."""
    t, p = _bien(cum)
    if cum[:1].isalpha() and cum[0].lower() != cum[0].upper():
        dau = f"[{re.escape(cum[0].lower())}{re.escape(cum[0].upper())}]"
        dau_tu = re.split(r"\s", cum, maxsplit=1)
        if len(_hai_kieu_dau(dau_tu[0])) == 1:
            return t + dau + _esc(cum[1:]) + p
    return t + _esc(cum) + p


def _theo_hoa(goc: str, moi: str) -> str:
    """Nếu cụm gốc khớp được viết hoa chữ đầu thì viết hoa chữ đầu cụm mới."""
    if goc[:1].isupper() and moi[:1].islower():
        return moi[0].upper() + moi[1:]
    return moi


def _ha(s: str) -> str:
    return s[0].lower() + s[1:] if len(s) > 1 and s[0].isupper() and s[1].islower() else s


def thay_trong_chuoi(s: str, cu: str, moi: str, ngu_canh: dict | None, bo_hoa: bool = False) -> tuple[str, int]:
    """Thay (hoặc bỏ khi moi='') cụm từ cu; ngu_canh: {'vi_tri': 'trước'|'sau', 'cum_tu': A}."""
    if ngu_canh and ngu_canh.get("cum_tu"):
        a = ngu_canh["cum_tu"]
        if ngu_canh["vi_tri"] == "trước":   # cu đứng trước A
            rx = re.compile(rf"({_mau(cu)})(?=\s*{_mau(a)})", re.I if bo_hoa else 0)
        else:                               # cu đứng sau A
            rx = re.compile(rf"{_mau(a)}\s*({_mau(cu)})", re.I if bo_hoa else 0)
    else:
        rx = re.compile(f"({_mau(cu)})", re.I if bo_hoa else 0)
    out, vt, n = "", 0, 0
    for m in rx.finditer(s):
        bd, kt = m.span(1)
        out = out + s[vt:bd]
        if moi:
            out = noi(out, _theo_hoa(m.group(1), moi))
        vt, n = kt, n + 1
    if n == 0:
        return s, 0
    con = s[vt:]
    if not moi and not out.strip() and con:
        con = con.lstrip()
        con = con[0].upper() + con[1:] if m.group(1)[:1].isupper() else con
    return (noi(out, con) if con else out.rstrip()), n


def chen_trong_chuoi(s: str, moi: str, ngu_canh: dict, bo_hoa: bool = False) -> tuple[str, int]:
    """Bổ sung cụm từ moi vào trước/sau cụm từ A."""
    a = ngu_canh["cum_tu"]
    rx = re.compile(_mau(a), re.I if bo_hoa else 0)
    out, vt, n = "", 0, 0
    for m in rx.finditer(s):
        bd, kt = m.span()
        neo = s[bd:kt]
        if ngu_canh["vi_tri"] == "sau":
            out = noi(out + s[vt:bd] + neo, moi)
        else:
            # Chèn trước một cụm viết hoa đứng đầu câu: cụm mới viết hoa, cụm neo viết thường.
            dau_cau = not (out + s[vt:bd]).strip()
            m2, neo2 = (_theo_hoa(neo, moi), _ha(neo)) if dau_cau else (moi, neo)
            out = noi(noi(out + s[vt:bd], m2), neo2)
        vt, n = kt, n + 1
    if n == 0:
        return s, 0
    return noi(out, s[vt:]) if s[vt:] else out, n


def _ha_chu_dau(s: str) -> str:
    if len(s) > 1 and s[0].isupper() and s[1].islower():
        return s[0].lower() + s[1:]
    return s


def chen_dau_cuoi(s: str, moi: str, vi_tri: str) -> str:
    if vi_tri == "đầu":
        return noi(moi, _ha_chu_dau(s))
    m = re.search(r"[.;:]+$", s)
    lo, duoi = (s[:m.start()], m.group()) if m else (s, "")
    return noi(lo, moi) + duoi


# ---------- Truy cập cây ----------
def _tim_khoan(d: Dieu, so: str) -> Khoan | None:
    return next((k for k in d.khoan if k.so == so), None)


def _tim_diem(k: Khoan, so: str) -> Diem | None:
    return next((p for p in k.diem if p.so == so), None)


def _cac_dong(d: Dieu, vt: dict) -> list[tuple[list, int]]:
    """Các ô chữ (danh sách, chỉ số) trong phạm vi một vị trí; ném E01 nếu không có."""
    if vt.get("ten"):
        hop = [d]  # tiêu đề xử lý riêng
        return [(hop, -1)]
    if vt.get("doan") and vt.get("khoan") is None:
        i = int(vt["doan"]) - 1
        if not (0 <= i < len(d.mo_dau)):
            raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"không có đoạn {vt['doan']} Điều {d.so}")
        return [(d.mo_dau, i)]
    if vt.get("khoan") is None:
        o = [([d], -1)]  # phạm vi cả Điều gồm cả tiêu đề Điều
        o += [(d.mo_dau, i) for i in range(len(d.mo_dau))]
        for k in d.khoan:
            o += _o_khoan(k)
        return o
    k = _tim_khoan(d, vt["khoan"])
    if k is None:
        raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"không có khoản {vt['khoan']} Điều {d.so}")
    if vt.get("doan") and vt.get("diem") is None:
        i = int(vt["doan"]) - 1
        if not (0 <= i < len(k.van_ban)):
            raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"không có đoạn {vt['doan']} khoản {k.so} Điều {d.so}")
        return [(k.van_ban, i)]
    if vt.get("diem") is None:
        return _o_khoan(k)
    p = _tim_diem(k, vt["diem"])
    if p is None:
        raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"không có điểm {vt['diem']} khoản {vt['khoan']} Điều {d.so}")
    return [(p.van_ban, i) for i in range(len(p.van_ban))]


def _o_khoan(k: Khoan) -> list[tuple[list, int]]:
    o = [(k.van_ban, i) for i in range(len(k.van_ban))]
    for p in k.diem:
        o += [(p.van_ban, i) for i in range(len(p.van_ban))]
    o += [(k.van_ban_sau, i) for i in range(len(k.van_ban_sau))]
    return o


def _doc(o) -> str:
    lst, i = o
    return lst[0].tieu_de if i == -1 else lst[i]


def _ghi(o, gia_tri: str) -> None:
    lst, i = o
    if i == -1:
        lst[0].tieu_de = gia_tri
    else:
        lst[i] = gia_tri


def _ten_vt(vt: dict, so_dieu: str) -> str:
    p = []
    if vt.get("ten"):
        p.append("tên")
    if vt.get("diem"):
        p.append(f"điểm {vt['diem']}")
    if vt.get("khoan"):
        p.append(f"khoản {vt['khoan']}")
    return " ".join(p + [f"Điều {so_dieu}"])


# ---------- Thao tác theo loại lệnh ----------
def _dong_noi_dung(lenh: dict) -> list[str]:
    nd = lenh.get("noi_dung") or ""
    return [x for x in nd.split("\n") if x.strip()]


def _khoan_trong_noi_dung(dong: list[str], so_dieu: str) -> list[Khoan]:
    """Khoản trong nội dung trích; nếu nội dung trích là cả Điều thì lấy khoản của Điều đó."""
    if dong and dong[0].startswith("Điều "):
        ds = [d for d in phan_tich_cac_dieu(dong) if d.so == so_dieu]
        return ds[0].khoan if ds else []
    return phan_tich_khoan(dong)


def _sua_doi(tt: TrangThaiDieu, lenh: dict) -> None:
    d = tt.cay
    dich = lenh["dich"]
    co_ten = any(x.get("ten") for x in dich)
    ds_khoan = [x for x in dich if x.get("khoan") and not x.get("diem")]
    ds_diem = [x for x in dich if x.get("diem")]
    ca_dieu = [x for x in dich if not x.get("ten") and not x.get("khoan")]
    dong = _dong_noi_dung(lenh)
    if not dong:
        raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", "lệnh sửa đổi không có nội dung trích")
    if ca_dieu:
        moi = [x for x in phan_tich_cac_dieu(dong) if x.so == tt.so_dieu]
        if not moi:
            raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", f"nội dung trích không có 'Điều {tt.so_dieu}.'")
        tt.cay = moi[0]
        return
    if co_ten:
        if dong[0].startswith("Điều "):
            ds = phan_tich_cac_dieu(dong)
            if not ds or ds[0].so != tt.so_dieu:
                raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", f"nội dung trích không bắt đầu bằng 'Điều {tt.so_dieu}.'")
            d.tieu_de = ds[0].tieu_de
            can = {x["khoan"] for x in ds_khoan}
            khoan_moi = [k for k in ds[0].khoan if k.so in can]
        else:
            d.tieu_de = dong[0]
            khoan_moi = phan_tich_khoan(dong[1:])
        _thay_khoan(d, ds_khoan, khoan_moi)
        if ds_diem:
            raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", "sửa tên điều kèm điểm chưa hỗ trợ")
        return
    ds_doan = [x for x in dich if x.get("doan") and not x.get("diem")]
    if ds_doan:
        _sua_doan(d, ds_doan, dong)
        return
    if ds_khoan and ds_diem:
        raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", "một lệnh vừa sửa khoản vừa sửa điểm")
    if ds_khoan:
        km = _khoan_trong_noi_dung(dong, tt.so_dieu)
        if dong[0].startswith("Điều ") or lenh.get("noi_dung_chung"):
            km = [k for k in km if k.so in {x["khoan"] for x in ds_khoan}]
        _thay_khoan(d, ds_khoan, km)
        return
    diem_moi = phan_tich_diem(dong)
    if lenh.get("noi_dung_chung"):
        diem_moi = [p for p in diem_moi if p.so in {x["diem"] for x in ds_diem}]
    if [p.so for p in diem_moi] != [x["diem"] for x in ds_diem]:
        raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP",
                      f"điểm trong nội dung {[p.so for p in diem_moi]} khác điểm đích {[x['diem'] for x in ds_diem]}")
    for x, p in zip(ds_diem, diem_moi):
        k = _tim_khoan(d, x["khoan"])
        if k is None or _tim_diem(k, x["diem"]) is None:
            raise LoiLenh("E01_DICH_KHONG_TON_TAI", _ten_vt(x, tt.so_dieu))
        k.diem[[q.so for q in k.diem].index(x["diem"])] = p


def _sua_doan(d: Dieu, ds_doan: list[dict], dong: list[str]) -> None:
    """Sửa một đoạn (không đánh số) của khoản hoặc của phần mở đầu Điều; các điểm, khoản khác giữ nguyên.
    "Sửa đổi đoạn mở đầu khoản 1 như sau: “1. Trừ trường hợp …:”" -> chỉ thay câu dẫn của khoản 1."""
    if len(ds_doan) != 1 or len(dong) != 1:
        raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", "sửa đoạn: cần đúng một đích và một dòng nội dung")
    x, s = ds_doan[0], dong[0]
    i = int(x["doan"]) - 1
    if x.get("khoan") is None:
        if not (0 <= i < len(d.mo_dau)):
            raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"không có đoạn {x['doan']} Điều {d.so}")
        d.mo_dau[i] = s
        return
    k = _tim_khoan(d, x["khoan"])
    if k is None or not (0 <= i < len(k.van_ban)):
        raise LoiLenh("E01_DICH_KHONG_TON_TAI", _ten_vt(x, d.so) + f" đoạn {x['doan']}")
    if i == 0:  # đoạn đầu của khoản mang số khoản: nội dung trích có thể ghi lại "1. …"
        m = RE_KHOAN.match(s)
        if m:
            if m.group(1) != k.so:
                raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", f"nội dung trích là khoản {m.group(1)}, đích là khoản {k.so}")
            s = m.group(2)
    k.van_ban[i] = s


def _thay_khoan(d: Dieu, ds_khoan: list[dict], khoan_moi: list[Khoan]) -> None:
    can = [x["khoan"] for x in ds_khoan]
    co = [k.so for k in khoan_moi]
    if sorted(can, key=khoa_so) != sorted(co, key=khoa_so):
        raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", f"khoản trong nội dung {co} khác khoản đích {can}")
    for k in khoan_moi:
        i = next((j for j, x in enumerate(d.khoan) if x.so == k.so), None)
        if i is None:
            raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"không có khoản {k.so} Điều {d.so}")
        d.khoan[i] = k


def _bo_sung(tt: TrangThaiDieu, lenh: dict) -> None:
    dich = lenh["dich"]
    neo = lenh.get("neo") or {}
    dong = _dong_noi_dung(lenh)
    if all(x.get("khoan") is None for x in dich):           # bổ sung Điều mới
        if tt.cay is not None and not tt.bai_bo:
            raise LoiLenh("E02_DICH_DA_TON_TAI", f"Điều {tt.so_dieu} đã có")
        moi = [x for x in phan_tich_cac_dieu(dong) if x.so == tt.so_dieu]
        if not moi:
            raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", f"nội dung trích không có 'Điều {tt.so_dieu}.'")
        tt.cay, tt.bai_bo = moi[0], False
        return
    d = tt.cay
    if d is None or tt.bai_bo:
        raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"Điều {tt.so_dieu} không còn hiệu lực")
    if all(x.get("diem") is None for x in dich):            # bổ sung khoản
        moi = _khoan_trong_noi_dung(dong, tt.so_dieu)
        if dong[0].startswith("Điều ") or lenh.get("noi_dung_chung"):
            moi = [k for k in moi if k.so in {x["khoan"] for x in dich}]
        if [k.so for k in moi] != [x["khoan"] for x in dich]:
            raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", f"khoản trong nội dung {[k.so for k in moi]} khác khoản mới {[x['khoan'] for x in dich]}")
        for k in moi:
            if _tim_khoan(d, k.so):
                raise LoiLenh("E02_DICH_DA_TON_TAI", f"khoản {k.so} Điều {d.so} đã có")
        if "cuoi_cua" in neo:
            d.khoan += moi
        else:
            i = next((j for j, k in enumerate(d.khoan) if k.so == neo.get("khoan")), None)
            if i is None:
                raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"không có khoản neo {neo.get('khoan')} Điều {d.so}")
            d.khoan[i + 1:i + 1] = moi
        return
    # bổ sung điểm
    moi = phan_tich_diem(dong)
    if lenh.get("noi_dung_chung"):
        moi = [p for p in moi if p.so in {x["diem"] for x in dich}]
    if [p.so for p in moi] != [x["diem"] for x in dich]:
        raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", f"điểm trong nội dung {[p.so for p in moi]} khác điểm mới {[x['diem'] for x in dich]}")
    k = _tim_khoan(d, dich[0]["khoan"])
    if k is None:
        raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"không có khoản {dich[0]['khoan']} Điều {d.so}")
    for p in moi:
        if _tim_diem(k, p.so):
            raise LoiLenh("E02_DICH_DA_TON_TAI", f"điểm {p.so} khoản {k.so} Điều {d.so} đã có")
    if "cuoi_cua" in neo:
        k.diem += moi
    else:
        i = next((j for j, p in enumerate(k.diem) if p.so == neo.get("diem")), None)
        if i is None:
            raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"không có điểm neo {neo.get('diem')}")
        k.diem[i + 1:i + 1] = moi


def _bai_bo(tt: TrangThaiDieu, lenh: dict) -> None:
    d = tt.cay
    if d is None or tt.bai_bo:
        raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"Điều {tt.so_dieu} không còn hiệu lực")
    for x in lenh["dich"]:
        if x.get("khoan") is None:
            tt.bai_bo = True
            continue
        k = _tim_khoan(d, x["khoan"])
        if k is None:
            raise LoiLenh("E01_DICH_KHONG_TON_TAI", _ten_vt(x, tt.so_dieu))
        if x.get("diem") is None:
            d.khoan.remove(k)
        else:
            p = _tim_diem(k, x["diem"])
            if p is None:
                raise LoiLenh("E01_DICH_KHONG_TON_TAI", _ten_vt(x, tt.so_dieu))
            k.diem.remove(p)


def _cum_tu(tt: TrangThaiDieu, lenh: dict) -> None:
    d = tt.cay
    if d is None or tt.bai_bo:
        raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"Điều {tt.so_dieu} không còn hiệu lực")
    loai = lenh["loai_lenh"]
    nc = lenh.get("ngu_canh")
    for x in lenh["dich"]:
        o_list = _cac_dong(d, x)
        n = 0
        if loai == "bo_sung_cum_tu" and nc["vi_tri"] in ("đầu", "cuối"):
            if not x.get("ten") and len(o_list) > 1 and o_list[0][1] == -1:
                o_list = o_list[1:]
            o = o_list[0] if nc["vi_tri"] == "đầu" else o_list[-1]
            if x.get("khoan") and nc["vi_tri"] == "cuối":
                o = o_list[0] if len(o_list) == 1 else o_list[-1]
            _ghi(o, chen_dau_cuoi(_doc(o), lenh["cum_tu_moi"], nc["vi_tri"]))
            continue
        cum = nc["cum_tu"] if loai == "bo_sung_cum_tu" else lenh["cum_tu_cu"]
        for bo_hoa in (False, True):
            khac_dau = False
            for o in o_list:
                s = _doc(o)
                if loai == "bo_sung_cum_tu":
                    s2, k = chen_trong_chuoi(s, lenh["cum_tu_moi"], nc, bo_hoa)
                else:
                    s2, k = thay_trong_chuoi(s, lenh["cum_tu_cu"], lenh["cum_tu_moi"] or "", nc, bo_hoa)
                if k:
                    khac_dau = khac_dau or cum[1:].lower() not in s.lower()
                    _ghi(o, s2)
                    n += k
            if n and khac_dau:
                tt.canh_bao = (tt.canh_bao or []) + [{
                    "ma": "W06_KHAC_CHO_DAT_DAU",
                    "chi_tiet": f"“{cum}” chỉ khớp khi coi hai cách đặt dấu thanh (“òa”/“oà”) là một, tại {_ten_vt(x, tt.so_dieu)}"}]
            if n:
                if bo_hoa:
                    cum = nc["cum_tu"] if loai == "bo_sung_cum_tu" else lenh["cum_tu_cu"]
                    tt.canh_bao = (tt.canh_bao or []) + [{
                        "ma": "W05_KHONG_PHAN_BIET_HOA_THUONG",
                        "chi_tiet": f"“{cum}” chỉ khớp khi bỏ qua hoa/thường tại {_ten_vt(x, tt.so_dieu)}"}]
                break
        if n == 0:
            cum = nc["cum_tu"] if loai == "bo_sung_cum_tu" else lenh["cum_tu_cu"]
            raise LoiLenh("E03_CUM_TU_KHONG_CO", f"không thấy “{cum}” tại {_ten_vt(x, tt.so_dieu)}")


def _doi_ten(tt: TrangThaiDieu, lenh: dict) -> None:
    if tt.cay is None:
        raise LoiLenh("E01_DICH_KHONG_TON_TAI", f"Điều {tt.so_dieu}")
    dong = _dong_noi_dung(lenh)
    if not dong:
        raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", "đổi tên nhưng không có nội dung trích")
    tt.cay.tieu_de = re.sub(r"^Điều\s+\S+?\.\s*", "", dong[0]).strip()


THAO_TAC = {
    "sua_doi": _sua_doi, "bo_sung": _bo_sung, "bai_bo": _bai_bo, "doi_ten": _doi_ten,
    "thay_cum_tu": _cum_tu, "bo_cum_tu": _cum_tu, "bo_sung_cum_tu": _cum_tu,
}


def ap_nhom(goc: TrangThaiDieu, cac_lenh: list[dict]) -> TrangThaiDieu:
    """Áp lần lượt các lệnh con của một nhóm (cùng Điều, cùng ngày) lên bản sao của phiên bản gốc."""
    tt = copy.deepcopy(goc)
    co_bai_bo_dieu = any(l["loai_lenh"] == "bai_bo" and any(x.get("khoan") is None for x in l["dich"]) for l in cac_lenh)
    if co_bai_bo_dieu and len(cac_lenh) > 1:
        raise LoiLenh("E11_BAI_BO_KEM_LENH_KHAC", f"Điều {goc.so_dieu} vừa bị bãi bỏ vừa bị sửa trong cùng ngày")
    for i, l in enumerate(cac_lenh):
        ham = THAO_TAC.get(l["loai_lenh"])
        try:
            if ham is None:
                raise LoiLenh("E07_NOI_DUNG_KHONG_KHOP", f"loại lệnh {l['loai_lenh']} chưa hỗ trợ ở bước áp lệnh")
            ham(tt, l)
        except LoiLenh as e:
            e.chi_so_lenh = i
            raise
    if not tt.bai_bo and goc.cay is not None and not goc.bai_bo:
        if (tt.noi_dung(), tt.tieu_de, tt.phan, tt.chuong, tt.muc) == \
                (goc.noi_dung(), goc.tieu_de, goc.phan, goc.chuong, goc.muc):
            raise LoiLenh("E04_KHONG_THAY_DOI", f"kết quả Điều {goc.so_dieu} y hệt phiên bản gốc")
    return tt
