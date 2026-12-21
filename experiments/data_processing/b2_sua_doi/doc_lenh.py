"""Đọc văn bản sửa đổi thành lệnh máy áp được.

Mỗi chỉ dẫn ("Sửa đổi, bổ sung khoản 3 Điều 146 như sau: “…”", "Bổ sung Điều 426a vào sau Điều 426",
"Bãi bỏ điểm b khoản 1 Điều 5", "Thay cụm từ “A” bằng cụm từ “B” tại …") thành một hoặc vài lệnh:
  {"loai_lenh": sua_doi | bo_sung | bai_bo | doi_ten | thay_cum_tu | bo_cum_tu | bo_sung_cum_tu,
   "dich": [{"so_dieu", "khoan", "diem"}], "noi_dung", "cum_tu_cu", "cum_tu_moi", "neo", ...}

Phần hiểu câu dùng lại bộ đọc đã kiểm trên 19 văn bản thật ở hieu_cau/ (tách chỉ dẫn, câu dẫn -> lệnh);
hieu_cau/lenh_thay_the.yaml là lệnh người chọn thay cho chỗ máy hiểu sai.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from experiments.data_processing.b2_sua_doi.hieu_cau import vi_tri as VT
from experiments.data_processing.b2_sua_doi.hieu_cau.cau_dan import KhongNhanDien, ngu_canh_tu_cau, phan_tich
from experiments.data_processing.b2_sua_doi.hieu_cau.hieu_luc import doc_doi_hieu_luc
from experiments.data_processing.b2_sua_doi.hieu_cau.tach_chi_dan import LoiTachChiDan, tach

RE_BIEU_MAU = re.compile(r"^(?:Bãi bỏ|Thay thế)\s+(?:một số\s+|các\s+)?(?:biểu\s+)?mẫu\b", re.I)


@lru_cache(maxsize=1)
def _lenh_thay_the() -> dict[tuple[str, str], dict]:
    import yaml
    f = Path(__file__).resolve().parent / "hieu_cau" / "lenh_thay_the.yaml"
    ds = yaml.safe_load(f.read_text(encoding="utf-8")) if f.exists() else []
    return {(x["so_hieu_nguon"], x["vi_tri"]): x for x in ds or []}


def doc_lenh(so_hieu: str, dong: list[str], dich_co_the: set[str] | None = None, dung_llm: bool = True) -> dict:
    """{"lenh": [...], "khong_hieu": [...], "sua": [văn bản bị sửa], "doi_hieu_luc": {số hiệu: ngày}}.
    dich_co_the: chỉ giữ chỉ dẫn sửa các văn bản này (None: mọi bộ luật / nghị quyết HĐTP nhận ra được)."""
    try:
        cds, _ = tach(dong)
    except LoiTachChiDan as e:
        return {"lenh": [], "khong_hieu": [{"vi_tri": "", "cau": "", "loi": str(e)}], "sua": [], "doi_hieu_luc": {}}
    lenh, khong_hieu = [], []
    for thu_tu, c in enumerate(cds):
        # Chỉ lấy chỉ dẫn sửa bộ luật; nghị quyết HĐTP sửa nghị quyết HĐTP thì bỏ qua
        if c.la_cha or not c.so_hieu_dich or c.so_hieu_dich.endswith("NQ-HĐTP") or (dich_co_the is not None and c.so_hieu_dich not in dich_co_the) or RE_BIEU_MAU.match(c.cau_dan):
            continue
        tt = _lenh_thay_the().get((so_hieu, c.vi_tri))
        if tt and tt["cau_dan"] == c.cau_dan:
            ds = [{"neo": None, "cum_tu_cu": None, "cum_tu_moi": None, "ngu_canh": None, "noi_dung": None, **x}
                  for x in tt["lenh"]]
        else:
            ngu_canh = next((n for cau in c.cau_ngu_canh if (n := ngu_canh_tu_cau(cau))), None)
            try:
                if c.loi:
                    raise KhongNhanDien(c.loi[0]["chi_tiet"])
                ds, _ = phan_tich(c.cau_dan, c.noi_dung_trich, ngu_canh)
            except (KhongNhanDien, VT.LoiViTri) as e:
                khong_hieu.append({"dich": c.so_hieu_dich, "vi_tri": c.vi_tri, "cau": c.cau_dan, "loi": str(e),
                                   "noi_dung_trich": c.noi_dung_trich, "thu_tu": thu_tu})
                continue
        for x in ds:
            x.update(dich_van_ban=c.so_hieu_dich, vi_tri=c.vi_tri, thu_tu=thu_tu, cau_dan=c.cau_dan)
        lenh += ds
    if khong_hieu and dung_llm:      # chỗ code không hiểu: nhờ LLM
        from experiments.data_processing.b2_sua_doi.llm import doc_giup
        them, khong_hieu = doc_giup(so_hieu, khong_hieu)
        lenh += them
    doi = {k: v.isoformat() for k, v in doc_doi_hieu_luc(dong).items() if dich_co_the is None or k in dich_co_the}
    return {"lenh": lenh, "khong_hieu": khong_hieu, "sua": sorted({x["dich_van_ban"] for x in lenh} | set(doi)),
            "doi_hieu_luc": doi}
