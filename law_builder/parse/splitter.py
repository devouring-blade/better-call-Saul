"""Cắt các dòng của một văn bản luật thành 7 cấp: Phần / Chương / Mục / Tiểu mục / Điều / khoản / điểm.

  cat()       các dòng -> danh sách Điều, mỗi Điều có tieu_de, noi_dung, khoan[{so, noi_dung, diem[...]}] và vị trí
  kiem_tra()  các chỗ đáng ngờ sau khi cắt (số Điều nhảy cóc, trùng số ...)
"""
from __future__ import annotations

import re

RE_PHAN = re.compile(r"^(?i:Phần thứ)\s+(.+)$")
RE_CHUONG = re.compile(r"^(?i:Chương)\s+([IVXLC]+[a-z]?)\b\.?\s*(.*)$")
RE_MUC = re.compile(r"^(?i:Mục)\s+(\d+[a-z]?|[IVXLC]+)(?=[.\s]|$)\.?\s*(.*)$")
RE_TIEU_MUC = re.compile(r"^(?i:Tiểu mục)\s+(\d+)\.?\s*(.*)$")   # chỉ Bộ luật Dân sự có
RE_DIEU = re.compile(r"^Điều\s+(\d+[a-zđ]?)\s*\.\s*(.*)$")
RE_KHOAN = re.compile(r"^(\d+[a-z]?)\.\s+(.+)$")
RE_DIEM = re.compile(r"^([a-zđ]\d*)\)\s+(.+)$")
# Hết phần nội dung: câu thông qua của Quốc hội, nơi nhận, chữ ký.
RE_HET_VAN_BAN = re.compile(r"^(?:(?:Bộ luật|Luật|Nghị quyết|Pháp lệnh) này (?:đã )?được Quốc hội|Nơi nhận|CHỦ TỊCH|TM\. )")


def _chu_hoa(s: str) -> bool:
    chu = [c for c in s if c.isalpha()]
    return bool(chu) and all(c.isupper() for c in chu)


def _mo_ngoac(s: str) -> bool:
    """Dòng mở một đoạn trích mà chưa đóng trên cùng dòng."""
    return s.startswith(("“", '"')) and not re.search(r"[”\"][.;,]*$", s[1:])


def _dong_ngoac(s: str) -> bool:
    return bool(re.search(r"[”\"][.;,]*$", s))


def cat(dong: list[str]) -> list[dict]:
    """Danh sách Điều; mỗi Điều: so, tieu_de, phan, chuong, muc, tieu_muc, noi_dung, khoan[{so, noi_dung, diem[{so, noi_dung}]}]."""
    ds: list[dict] = []
    phan = chuong = muc = tieu_muc = None
    cho = None          # 'phan' | 'chuong' | 'muc': dòng sau là tiêu đề của nó
    vua = None          # tiêu đề vừa gán (tiêu đề chữ hoa dài bị xuống dòng thì nối tiếp)
    dieu = khoan = diem = None
    trong_ngoac = False

    def noi(loai: str, s: str, cach: str = " - "):
        nonlocal phan, chuong, muc
        if loai == "phan":
            phan = f"{phan}{cach}{s}"
        elif loai == "chuong":
            chuong = f"{chuong}{cach}{s}"
        else:
            muc = f"{muc}{cach}{s}"

    def them_chu(s: str):
        """Dòng không đánh số: vào điểm / khoản / phần mở đầu của Điều đang đọc."""
        if diem is not None:
            diem["dong"].append(s)
        elif khoan is not None:
            khoan["dong"].append(s)
        elif dieu is not None:
            if not dieu["mo_dau"] and s[:1].islower():   # tiêu đề Điều bị xuống dòng
                dieu["tieu_de"] += " " + s
            else:
                dieu["mo_dau"].append(s)

    for s in dong:
        if trong_ngoac:
            them_chu(s)
            trong_ngoac = not _dong_ngoac(s)
            continue
        if dieu is not None and _mo_ngoac(s):
            them_chu(s)
            trong_ngoac = True
            continue
        if RE_HET_VAN_BAN.match(s):
            break
        if m := RE_PHAN.match(s):                   # mở Phần mới: xóa chương, mục đang đọc; tên Phần ở dòng sau
            phan = f"Phần thứ {m.group(1)}"
            chuong = muc = tieu_muc = dieu = None
            cho, vua = "phan", None
            continue
        if m := RE_CHUONG.match(s):
            chuong = f"Chương {m.group(1)}"
            muc = tieu_muc = dieu = None
            if m.group(2):                          # tên chương nằm cùng dòng
                noi("chuong", m.group(2))
                cho, vua = None, "chuong"
            else:                                   # tên chương ở dòng sau
                cho, vua = "chuong", None
            continue
        if m := RE_MUC.match(s):
            muc = f"Mục {m.group(1)}"
            tieu_muc = dieu = None
            if m.group(2):
                noi("muc", m.group(2))
                cho, vua = None, "muc"
            else:
                cho, vua = "muc", None
            continue
        if m := RE_TIEU_MUC.match(s):
            tieu_muc = f"Tiểu mục {m.group(1)} - {m.group(2)}"
            dieu = cho = vua = None
            continue
        if m := RE_DIEU.match(s):
            dieu = {"so": m.group(1), "tieu_de": m.group(2).strip(), "phan": phan, "chuong": chuong, "muc": muc,
                    "tieu_muc": tieu_muc, "mo_dau": [], "khoan": []}
            ds.append(dieu)
            khoan = diem = cho = vua = None
            continue
        if cho:
            noi(cho, s)
            vua, cho = cho, None
            continue
        if vua and dieu is None and _chu_hoa(s):
            noi(vua, s, " ")
            continue
        vua = None
        if dieu is None:
            continue    # quốc hiệu, căn cứ... trước Điều 1
        if m := RE_KHOAN.match(s):
            khoan, diem = {"so": m.group(1), "dong": [m.group(2)], "diem": []}, None
            dieu["khoan"].append(khoan)
        elif (m := RE_DIEM.match(s)) and khoan is not None:
            diem = {"so": m.group(1), "dong": [m.group(2)]}
            khoan["diem"].append(diem)
        else:
            them_chu(s)

    return [_gon(d) for d in ds]


def _gon(d: dict) -> dict:
    """Đổi danh sách dòng thành chữ, thêm noi_dung đầy đủ của Điều."""
    toan_bo = list(d.pop("mo_dau"))
    for k in d["khoan"]:
        toan_bo += [f"{k['so']}. {k['dong'][0]}", *k["dong"][1:]]
        k["noi_dung"] = "\n".join(k.pop("dong"))
        for p in k["diem"]:
            toan_bo += [f"{p['so']}) {p['dong'][0]}", *p["dong"][1:]]
            p["noi_dung"] = "\n".join(p.pop("dong"))
    d["noi_dung"] = "\n".join(toan_bo)
    return d


def kiem_tra(ds: list[dict]) -> list[str]:
    """Cảnh báo: số Điều trùng hoặc nhảy cóc (4 -> 4a -> 5 là bình thường)."""
    loi, truoc = [], 0
    da_co = set()
    for d in ds:
        if d["so"] in da_co:
            loi.append(f"Điều {d['so']} xuất hiện hai lần")
        da_co.add(d["so"])
        so = int(re.match(r"\d+", d["so"]).group())
        if so not in (truoc, truoc + 1):
            loi.append(f"sau Điều {truoc} là Điều {d['so']}")
        truoc = so
        if not d["noi_dung"]:
            loi.append(f"Điều {d['so']} không có nội dung")
    return loi
