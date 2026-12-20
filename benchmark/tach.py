"""Bước 1: file hỏi đáp .docx → danh sách câu {id, linh_vuc, nguon, cau_hoi, tra_loi, ngay, url}.

Mỗi câu trong file có khuôn:
    Câu N. <tiêu đề>
    Câu hỏi: ...            (có thể thêm "Hỏi:" / "Câu hỏi:" lần nữa)
    Trả lời: ...
    Nguồn: <nguồn> – <lĩnh vực> · Ngày: dd/mm/yyyy · ...
    <url>

Riêng hỏi đáp Thư viện Pháp luật là file .csv (id, cau_hoi, tra_loi, ngay, url), đã lọc sẵn: câu trả lời đăng từ 2018,
không nhắc bộ luật bản cũ. Câu trả lời ở đó chép nguyên văn điều luật sau câu dẫn "... như sau:" mà không có ngoặc kép,
nên đặt từng dòng lời luật vào “...” để nhan.py bỏ qua các Điều được dẫn chéo trong lời luật. Lời luật bắt đầu sau
dòng kết thúc bằng "như sau:" hoặc từ dòng tiêu đề "Điều N. ...".
"""
from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

import docx

DAU_CAU = re.compile(r"^Câu (\d+)\. ")

# Dòng rác trong câu hỏi / câu trả lời: bỏ đi.
RAC = re.compile(
    r"^(Xem thêm:|Trên đây là|Nguồn\s*:|BBT$|Ban biên tập$|Vụ \d+|Câu trả lời (mang|có) tính chất tham khảo|"
    r"Tác giả\s*:|https?://|LuatVietnamhttps)", re.I)
XIN_HOI = re.compile(r"^Xin hỏi\s+Luat\s?Vietnam\s*:+\s*", re.I)


def _loai_file(ten: str) -> tuple[str, str]:
    """Tên file → (tiền tố id, lĩnh vực mặc định)."""
    if "DanSu" in ten:
        return "DS", "dan_su"
    if "HinhSu" in ten:
        return "HS", "hinh_su"
    return "VM", ""          # giải đáp vướng mắc: lĩnh vực đọc theo tiêu đề


def _nguon(dong: str) -> str:
    if "LuatVietnam" in dong:
        return "luatvietnam"
    if "luatsuhcm" in dong:
        return "luatsuhcm"
    if "VKSTC" in dong:
        return "vkstc"
    if "TANDTC" in dong or "Tòa án nhân dân tối cao" in dong:
        return "tandtc"
    if "Viện kiểm sát" in dong or "VKSND" in dong:
        return "vksndtc"
    return ""


def _ngay(dong: str) -> str:
    if m := re.search(r"Ngày: (\d{1,2})/(\d{1,2})/(\d{4})", dong):
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    if m := re.search(r"năm (\d{4})|/(\d{4})/", dong):     # công văn giải đáp: chỉ có năm
        return m[1] or m[2]
    return ""


def _gon(dong: list[str]) -> str:
    dong = [XIN_HOI.sub("", d).strip() for d in dong]
    return "\n".join(d for d in dong if d and not RAC.match(d))


def _mot_cau(tien_to: str, linh_vuc: str, so: str, tieu_de: str, dong: list[str]) -> dict | None:
    i_hoi = next((i for i, d in enumerate(dong) if d.startswith("Câu hỏi:")), None)
    i_dap = next((i for i, d in enumerate(dong) if d.startswith("Trả lời:")), None)
    i_nguon = max((i for i, d in enumerate(dong) if d.startswith("Nguồn:")), default=None)
    if i_hoi is None or i_dap is None or i_nguon is None:
        return None
    hoi = [re.sub(r"^(Câu hỏi|Hỏi):\s*", "", d) for d in dong[i_hoi:i_dap]]
    dap = [re.sub(r"^Trả lời:\s*", "", d) for d in dong[i_dap:i_nguon]]
    nguon = dong[i_nguon]
    url = next((d for d in dong[i_nguon + 1:] + dong if d.startswith("http")), "")
    if not linh_vuc:
        linh_vuc = "hinh_su" if "hình sự" in tieu_de.lower() else "dan_su"
    return {"id": f"{tien_to}-{int(so):04d}", "linh_vuc": linh_vuc, "nguon": _nguon(nguon),
            "cau_hoi": _gon(hoi), "tra_loi": _gon(dap), "ngay": _ngay(nguon), "url": url}


def tach_file(f: Path) -> list[dict]:
    tien_to, linh_vuc = _loai_file(f.stem)
    # Một đoạn văn có thể chứa xuống dòng (dòng url nằm chung đoạn với dòng "Nguồn:") → tách thành từng dòng.
    # NFC: vài đoạn gõ dấu kiểu tổ hợp ("và" = "va" + dấu huyền), phải đưa về một dạng thì regex mới khớp.
    cac_dong = [d.strip() for p in docx.Document(f).paragraphs
                for d in unicodedata.normalize("NFC", p.text).split("\n")]
    out, dau, dong = [], None, []
    for d in cac_dong + ["Câu 0. hết"]:
        if m := DAU_CAU.match(d):
            if dau and (cau := _mot_cau(tien_to, linh_vuc, *dau, dong)):
                out.append(cau)
            dau, dong = (m[1], d[m.end():]), []
        elif dau:
            dong.append(d)
    return out


# Dòng mở lại lời người trả lời sau một đoạn lời luật.
TIEU_DE_DIEU = re.compile(r"^Điều \d+\w?\.\s")
LOI_DAN = re.compile(r"^(Căn cứ|Theo|Tại|Như vậy|Ngoài ra|Đồng thời|Bên cạnh đó|Do đó|Vì vậy|Trường hợp|Lưu ý|Mặt khác|Trên đây)", re.I)


def _ngoac_loi_luat(tra_loi: str) -> str:
    out, trong_luat = [], False
    for d in tra_loi.split("\n"):
        if LOI_DAN.match(d) or d.rstrip().endswith("?"):
            trong_luat = False
        if TIEU_DE_DIEU.match(d):
            trong_luat = True
        out.append(f"“{d}”" if trong_luat and d.strip() else d)
        if d.rstrip().endswith("như sau:"):
            trong_luat = True
    return "\n".join(out)


def tach_csv(f: Path) -> list[dict]:
    """Hỏi đáp Thư viện Pháp luật: lĩnh vực để trống, __main__ điền theo nhãn."""
    with open(f, encoding="utf-8-sig", newline="") as g:
        return [{"id": f"TV-{i:04d}", "linh_vuc": "", "nguon": "thuvienphapluat",
                 "cau_hoi": unicodedata.normalize("NFC", r["cau_hoi"]), "tra_loi": _ngoac_loi_luat(unicodedata.normalize("NFC", r["tra_loi"])),
                 "ngay": r["ngay"], "url": r["url"]} for i, r in enumerate(csv.DictReader(g), 1)]


def tach_thu_muc(thu_muc: Path) -> list[dict]:
    return ([c for f in sorted(thu_muc.glob("*.docx")) for c in tach_file(f)]
            + [c for f in sorted(thu_muc.glob("*.csv")) for c in tach_csv(f)])
