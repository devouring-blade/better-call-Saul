"""Sổ văn bản: không khai báo tay. Mỗi cổng nạp là một thư mục trong data_raw/, sổ chính là danh sách file trong đó.

  data_raw/bo_luat/                   cổng bo_luat      Bộ-luật-100-2015-QH13.docx
  data_raw/sua_doi/                   cổng sua_doi      12-2017-QH14__<tên>.docx
  data_raw/huong_dan/                 cổng huong_dan    02-2018-NQ-HĐTP__<tên>.docx
  data_raw/huong_dan/sua_nghi_quyet/  cổng huong_dan    nghị quyết sửa nghị quyết
  data_raw/vbhn/<bộ luật>/            cổng vbhn         135-VBHN-VPQH.docx (24-VBHN-VPQH__2022.docx = "24/VBHN-VPQH (2022)")

Số hiệu đọc từ tên file; tên file do cổng nạp đặt khi nhận văn bản (lawdata/nap/chung.py: nhan_file).
Mọi thông tin khác (ngày, đích bị sửa...) đọc từ nội dung văn bản.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

GOC_DU_AN = Path(__file__).resolve().parents[2]
DATA = GOC_DU_AN / "data_raw"
# Nhóm văn bản -> thư mục của cổng
THU_MUC = {
    "bo_luat": DATA / "bo_luat",
    "van_ban_sua_doi": DATA / "sua_doi",
    "nghi_quyet_hdtp": DATA / "huong_dan",
    "nghi_quyet_hdtp_sua_doi": DATA / "huong_dan" / "sua_nghi_quyet",
    "van_ban_hop_nhat": DATA / "vbhn",
}
# Phạm vi của hệ thống: 4 bộ luật. Bộ luật mới thay một trong 4 bộ luật này thì cổng bo_luat tự nhận: bo_luat().
BO_LUAT = {
    "100/2015/QH13": ("Bộ luật Hình sự", "BLHS"),
    "101/2015/QH13": ("Bộ luật Tố tụng hình sự", "BLTTHS"),
    "91/2015/QH13": ("Bộ luật Dân sự", "BLDS"),
    "92/2015/QH13": ("Bộ luật Tố tụng dân sự", "BLTTDS"),
}
TEN_NGAN = dict(BO_LUAT.values())
DUOI = (".docx", ".txt", ".html", ".htm")
RE_TEN_FILE = re.compile(r"(\d+)-(\d{4})-(QH\d+|NQ-HĐTP)")
RE_TEN_VBHN = re.compile(r"(\d+)(?:-(\d{4}))?-VBHN(?:-LQ)?-VPQH(?:__(.+))?")


def so_hieu_tu_ten(ten_file: str) -> str | None:
    """'12-2017-QH14__Luật….docx' -> '12/2017/QH14'; tên không có số hiệu -> None."""
    ten = unicodedata.normalize("NFC", Path(ten_file).stem)
    m = RE_TEN_VBHN.search(ten)
    if m:
        so = m.group(1) + (f"/{m.group(2)}" if m.group(2) else "")
        return f"{so}/VBHN-VPQH" + (f" ({m.group(3)})" if m.group(3) else "")
    m = RE_TEN_FILE.search(ten)
    return "/".join(m.groups()) if m else None


def bo_luat() -> dict[str, tuple[str, str]]:
    """4 bộ luật ban đầu + bộ luật mới đã nhận vào cổng (55-2026-QH16__Bộ luật Hình sự.docx): số hiệu -> (tên, tên ngắn)."""
    out = dict(BO_LUAT)
    for p in sorted(THU_MUC["bo_luat"].glob("*__*")):
        so_hieu, ten = so_hieu_tu_ten(p.name), unicodedata.normalize("NFC", p.stem).split("__")[1]
        if so_hieu and so_hieu not in out and ten in TEN_NGAN:
            out[so_hieu] = (ten, f"{TEN_NGAN[ten]} {so_hieu.split('/')[1]}")
    return out


def doc_nguon() -> dict[str, list[dict]]:
    """Mọi văn bản đang có trong các cổng: nhóm -> [{so_hieu, file, ...}]."""
    out = {}
    for nhom, thu_muc in THU_MUC.items():
        out[nhom] = []
        for p in sorted(thu_muc.glob("*/*" if nhom == "van_ban_hop_nhat" else "*")):
            so_hieu = so_hieu_tu_ten(p.name)
            if p.suffix.lower() not in DUOI or p.name.startswith("~$") or not so_hieu:
                continue
            vb = {"so_hieu": so_hieu, "file": p.relative_to(GOC_DU_AN).as_posix()}
            if nhom == "bo_luat":
                vb["ten"], vb["ten_ngan"] = bo_luat().get(so_hieu, (so_hieu, so_hieu))
            elif nhom == "van_ban_hop_nhat":
                vb["bo_luat"] = p.parent.name.replace("-", "/")
            out[nhom].append(vb)
    return out


def duong_dan(file: str) -> Path:
    return GOC_DU_AN / file


def tim(nhom: str, so_hieu: str) -> dict:
    for vb in doc_nguon().get(nhom) or []:
        if vb["so_hieu"] == so_hieu:
            return vb
    raise KeyError(f"Cổng {nhom} chưa có văn bản {so_hieu!r}")


# --- 1.3 Cơ quan ban hành từ đuôi số hiệu ---
THAM_QUYEN = [
    (re.compile(r"/QH\d+$"), "Quốc hội", "dieu_luat"),
    (re.compile(r"/NQ-HĐTP$"), "Hội đồng Thẩm phán TANDTC", "huong_dan"),
    (re.compile(r"/VBHN-VPQH"), "Văn phòng Quốc hội (hợp nhất)", None),
    (re.compile(r"/AL$"), "Án lệ", None),
]


def co_quan(so_hieu: str) -> tuple[str, str | None]:
    """Trả (tên cơ quan, bảng được sửa). Không khớp -> E09."""
    for mau, ten, bang in THAM_QUYEN:
        if mau.search(so_hieu):
            return ten, bang
    raise ValueError(f"E09_KHONG_DU_THAM_QUYEN: không xác định được cơ quan ban hành của {so_hieu}")
