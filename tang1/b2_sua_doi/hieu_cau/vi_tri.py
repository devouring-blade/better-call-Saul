"""Phân tích cụm vị trí (đặc tả 5.4 bước 3), mở rộng cho 'tên điều', chương, mục.

Ví dụ:
  "các khoản 1, 4 và 5 Điều 192"   -> [(192,1), (192,4), (192,5)]
  "điểm d khoản 1 Điều 80, điểm c khoản 1 Điều 192 và Điều 205"
                                    -> [(80,1,d), (192,1,c), (205)]
  "tên điều, các khoản 1, 2 và 3 Điều 195" -> [(195,tên), (195,1), (195,2), (195,3)]
  "chương XII"                      -> [{chuong: XII}]

Mỗi vị trí là dict: so_dieu, khoan, diem (có thể None), ten (bool), chuong, muc.
"""
from __future__ import annotations

import re

# Thứ bậc: thấp -> cao
CAP = ["doan", "diem", "khoan", "dieu", "muc", "chuong", "phan"]
_TU_CAP = {
    "đoạn": "doan", "điểm": "diem", "khoản": "khoan", "điều": "dieu", "mục": "muc", "chương": "chuong", "phần": "phan",
}

RE_TACH = re.compile(r",\s*|\s+và\s+|;\s*")
RE_CAP = re.compile(
    r"(?:(?:các|những)\s+)?(?P<cap>đoạn|điểm|khoản|điều|mục|chương|phần)\s+(?P<gt>[0-9]+[a-zđ]?|[IVXLC]+[a-z]?|[a-zđ]\d*)(?![\wđ])",
    re.IGNORECASE,
)
RE_TEN = re.compile(r"^tên\s+(?P<cap>điều|chương|mục|phần)(?:\s|$)", re.IGNORECASE)
RE_TRAN = re.compile(r"^(?P<gt>[0-9]+[a-zđ]?|[a-zđ]\d*|[IVXLC]+)$")
RE_TOAN_BO_LUAT = re.compile(r"^(?:trong |tại )?(?:toàn bộ )?Bộ luật(?: này| [A-ZĐ]\w*.*)?$", re.IGNORECASE)


class LoiViTri(ValueError):
    """B02_VI_TRI_THIEU_DIEU hoặc cụm vị trí không đọc được."""


def _cap_thap_nhat(vt: dict) -> str | None:
    if vt.get("ten"):
        return "ten_" + vt["ten_cap"]
    for c in CAP:
        if vt.get(c) is not None:
            return c
    return None


def _can_ke_thua(vt: dict) -> list[str]:
    """Các cấp cao hơn cấp thấp nhất của phần tử mà phần tử còn thiếu."""
    thap = _cap_thap_nhat(vt)
    if thap is None:
        return []
    if thap.startswith("ten_"):
        cap = thap[4:]
        tren = CAP[CAP.index(cap):]  # tên điều cần chính 'dieu'
    else:
        tren = CAP[CAP.index(thap) + 1:]
    # Chỉ kế thừa trong cùng nhánh: điểm/khoản/điều; mục/chương/phần.
    nhanh = (["doan", "diem", "khoan", "dieu"] if (thap in ("doan", "diem", "khoan", "dieu") or thap == "ten_dieu")
             else ["muc", "chuong", "phan"])
    return [c for c in tren if c in nhanh and vt.get(c) is None]


def phan_tich_phan_tu(s: str, loai_hien_tai: str | None) -> tuple[dict, str | None]:
    s = s.strip().rstrip(".;:")
    # "đoạn mở đầu khoản 1" = câu dẫn trước các điểm của khoản = đoạn 1 (các điểm giữ nguyên).
    s = re.sub(r"\bđoạn\s+(?:mở\s+)?đầu\b", "đoạn 1", s, flags=re.IGNORECASE)
    vt: dict = {}
    m = RE_TEN.match(s)
    if m:
        vt["ten"] = True
        vt["ten_cap"] = _TU_CAP[m.group("cap").lower()]
        s = s[m.end():].strip()
    m = RE_TRAN.match(s)
    if m and loai_hien_tai:
        vt[loai_hien_tai] = m.group("gt")
        return vt, loai_hien_tai
    # Ký hiệu trần đứng trước cấp cao hơn: "3 Điều 195"
    m0 = re.match(r"^(?P<gt>[0-9]+[a-zđ]?|[a-zđ]\d*)\s+(?=(?:đoạn|điểm|khoản|điều|mục|chương|phần)\s)", s, re.IGNORECASE)
    if m0 and loai_hien_tai:
        vt[loai_hien_tai] = m0.group("gt")
        s = s[m0.end():]
    dau = True
    for m in RE_CAP.finditer(s):
        cap = _TU_CAP[m.group("cap").lower()]
        gt = m.group("gt")
        if cap in ("chuong", "phan"):
            gt = gt.upper()
        vt[cap] = gt
        if dau and not vt.get("ten") and not m0:
            loai_hien_tai = cap
        dau = False
    if not vt:
        raise LoiViTri(f"không đọc được phần tử vị trí {s!r}")
    return vt, loai_hien_tai


def tach_phan_tu(cum: str) -> list[str]:
    return [p for p in RE_TACH.split(cum.strip().rstrip(".;:")) if p.strip()]


def ke_thua(ds: list[dict], ngu_canh: dict | None = None) -> list[dict]:
    """Đi từ phải sang trái: phần tử thiếu cấp cao hơn nhận từ phần tử gần nhất bên phải,
    còn thiếu thì nhận từ ngữ cảnh (chỉ dẫn cha)."""
    ds = [dict(x) for x in ds]
    for i in range(len(ds) - 1, -1, -1):
        for cap in _can_ke_thua(ds[i]):
            for j in range(i + 1, len(ds)):
                if ds[j].get(cap) is not None:
                    ds[i][cap] = ds[j][cap]
                    # kéo theo các cấp cao hơn của cùng phần tử bên phải
                    for c2 in CAP[CAP.index(cap) + 1:]:
                        if ds[i].get(c2) is None and ds[j].get(c2) is not None:
                            ds[i][c2] = ds[j][c2]
                    break
    if ngu_canh:
        for x in ds:
            for cap in _can_ke_thua(x):
                if ngu_canh.get(cap) is not None:
                    x[cap] = ngu_canh[cap]
    return ds


def phan_tich_tho(cum: str) -> list[dict]:
    """Phân tích từng phần tử, chưa kế thừa cấp."""
    loai = None
    tho = []
    for p in tach_phan_tu(cum):
        vt, loai = phan_tich_phan_tu(p, loai)
        # "tên điều Điều 220 và Điều 221": cờ 'tên' áp cho cả các Điều liệt kê tiếp theo.
        if tho and tho[-1].get("ten") and tho[-1].get("dieu") and set(vt) == {"dieu"}:
            vt = {"ten": True, "ten_cap": "dieu", **vt}
        tho.append(vt)
    return tho


def phan_tich(cum: str, ngu_canh: dict | None = None, can_dieu: bool = True) -> list[dict]:
    """Phân tích cụm vị trí thành danh sách vị trí chuẩn {so_dieu, khoan, diem, ten, chuong, muc}."""
    ds = ke_thua(phan_tich_tho(cum), ngu_canh)
    out = []
    for x in ds:
        if can_dieu and x.get("dieu") is None and x.get("chuong") is None and x.get("muc") is None and x.get("phan") is None:
            raise LoiViTri(f"B02_VI_TRI_THIEU_DIEU: {cum!r}")
        out.append(chuan(x))
    return out


def chuan(x: dict) -> dict:
    d = {"so_dieu": x.get("dieu"), "khoan": x.get("khoan"), "diem": x.get("diem")}
    if x.get("doan") is not None:
        d["doan"] = x["doan"]
    if x.get("ten"):
        d["ten"] = True
    for c in ("muc", "chuong", "phan"):
        if x.get(c) is not None:
            d[c] = x[c]
    return d


def thanh_ngu_canh(vt: dict) -> dict:
    """Vị trí chuẩn -> dạng ngữ cảnh để kế thừa."""
    return {"dieu": vt.get("so_dieu"), "khoan": vt.get("khoan"), "diem": vt.get("diem"),
            "chuong": vt.get("chuong"), "muc": vt.get("muc")}


def mo_ta(vt: dict) -> str:
    """Vị trí chuẩn -> chữ, ví dụ 'điểm d khoản 1 Điều 80'."""
    p = []
    if vt.get("ten"):
        p.append("tên")
    if vt.get("doan"):
        p.append(f"đoạn {vt['doan']}")
    if vt.get("diem"):
        p.append(f"điểm {vt['diem']}")
    if vt.get("khoan"):
        p.append(f"khoản {vt['khoan']}")
    if vt.get("so_dieu"):
        p.append(f"Điều {vt['so_dieu']}")
    if vt.get("muc"):
        p.append(f"mục {vt['muc']}")
    if vt.get("chuong"):
        p.append(f"chương {vt['chuong']}")
    return " ".join(p)
