"""B3: ngày hiệu lực (đặc tả 5.5) và B4: điều khoản chuyển tiếp (đặc tả 5.6)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from experiments.data_processing.b2_sua_doi.hieu_cau import vi_tri as VT
from experiments.data_processing.b2_sua_doi.hieu_cau.tach_chi_dan import Nut

NGAY = r"(?P<d>\d{1,2}) tháng (?P<m>\d{1,2}) năm (?P<y>\d{4})"
# Nghị quyết HĐTP viết: "Nghị quyết này đã được Hội đồng Thẩm phán ... thông qua ngày ... và có hiệu lực thi hành kể từ ngày ..."
HL_CHUNG = re.compile(rf"^(?:Luật|Bộ luật|Nghị quyết|Pháp lệnh) này (?:đã được .+? và )?có hiệu lực (?:thi hành )?(?:kể )?từ ngày {NGAY}",
                      re.IGNORECASE)
HL_NGAY_KY = re.compile(r"^(?:Luật|Bộ luật|Nghị quyết|Pháp lệnh) này có hiệu lực (?:thi hành )?(?:kể )?từ ngày "
                        r"(?:được Quốc hội |được )?(?:thông qua|ký|ban hành)", re.IGNORECASE)
HL_RIENG = re.compile(rf"^(?:(?:Các )?[Qq]uy định tại )?(?P<vt>.+?) (?:của (?:Luật|Bộ luật|Nghị quyết|Pháp lệnh) này )?"
                      rf"có hiệu lực (?:thi hành )?(?:kể )?từ ngày {NGAY}")
HL_DEN = re.compile(rf"^(?:(?:Các )?[Qq]uy định tại )?(?P<vt>.+?) (?:của (?:Luật|Bộ luật|Nghị quyết|Pháp lệnh) này )?"
                    rf"có hiệu lực (?:thi hành )?đến hết ngày {NGAY}")
DOI_HIEU_LUC = re.compile(rf"^(?:\d+\. )?Kể từ ngày {NGAY}, (?:các )?(?:bộ luật, )?luật sau đây có hiệu lực thi hành:")
THONG_QUA = re.compile(rf"thông qua ngày {NGAY}")
CO_NGAY = re.compile(rf"có hiệu lực (?:thi hành )?(?:kể )?(?:từ|đến hết) ngày {NGAY}")
RE_TIEU_DE_HL = re.compile(r"hiệu lực thi hành|điều khoản thi hành", re.IGNORECASE)
RE_TIEU_DE_CT = re.compile(r"chuyển tiếp", re.IGNORECASE)


def _ngay(m) -> date:
    return date(int(m.group("y")), int(m.group("m")), int(m.group("d")))


class LoiNgayHieuLuc(Exception):
    """E08_NGAY_HIEU_LUC"""


@dataclass
class HieuLuc:
    chung: date
    rieng: list[tuple[list[dict], date]] = field(default_factory=list)   # (vị trí trong VB sửa đổi, ngày)
    den: list[tuple[list[dict], date]] = field(default_factory=list)
    cau: list[str] = field(default_factory=list)

    def ngay_cho(self, vi_tri_chi_dan: str) -> tuple[date, date | None]:
        """Ngày hiệu lực (và hết hiệu lực nếu có) của một chỉ dẫn theo vi_tri trong văn bản sửa đổi."""
        vt = VT.phan_tich(vi_tri_chi_dan)[0]
        bd = self.chung
        for ds, d in self.rieng:
            if any(_chua(x, vt) for x in ds):
                bd = d
        kt = None
        for ds, d in self.den:
            if any(_chua(x, vt) for x in ds):
                kt = d
        return bd, kt


def _chua(ngoai: dict, trong: dict) -> bool:
    """Vị trí 'ngoai' (ví dụ khoản 4 Điều 1) bao vị trí 'trong' (điểm a khoản 4 Điều 1)."""
    for k in ("so_dieu", "khoan", "diem"):
        if ngoai.get(k) is not None and ngoai.get(k) != trong.get(k):
            return False
    return True


def _cac_cau(n: Nut) -> list[str]:
    out = []
    for dong in n.toan_van().split("\n"):
        dong = re.sub(r"^(?:\d+\.|[a-zđ]\))\s+", "", dong.strip())
        out += [c.strip() for c in re.split(r"(?<=\.)\s+(?=[A-ZĐ])", dong) if c.strip()]
    return out


def doc_hieu_luc(dan_y: list[Nut], ngay_ban_hanh: date | None = None) -> HieuLuc:
    dieu_hl = [n for n in dan_y if RE_TIEU_DE_HL.search(n.text)]
    if not dieu_hl:
        raise LoiNgayHieuLuc("E08_NGAY_HIEU_LUC: không tìm thấy Điều 'Hiệu lực thi hành'")
    chung, rieng, den, cau_dung, loi = None, [], [], [], []
    for n in dieu_hl:
        for c in _cac_cau(n):
            if HL_NGAY_KY.match(c) and ngay_ban_hanh:
                chung = chung or ngay_ban_hanh
                cau_dung.append(c)
                continue
            if not CO_NGAY.search(c):
                continue  # câu như "... hết hiệu lực kể từ ngày Luật này có hiệu lực" không mang ngày
            cau_dung.append(c)
            m = HL_CHUNG.match(c)
            if m:
                chung = chung or _ngay(m)
                continue
            m = HL_DEN.match(c)
            if m:
                try:
                    den.append((VT.phan_tich(m.group("vt")), _ngay(m)))
                    continue
                except VT.LoiViTri:
                    pass
            m = HL_RIENG.match(c)
            if m:
                try:
                    rieng.append((VT.phan_tich(m.group("vt")), _ngay(m)))
                    continue
                except VT.LoiViTri:
                    pass
            loi.append(c)
    if chung is None:
        raise LoiNgayHieuLuc("E08_NGAY_HIEU_LUC: không tìm thấy câu hiệu lực chung (… này có hiệu lực … từ ngày …)")
    if loi:
        raise LoiNgayHieuLuc("E08_NGAY_HIEU_LUC: câu hiệu lực không khớp mẫu: " + " | ".join(loi))
    return HieuLuc(chung, rieng, den, cau_dung)


def doc_doi_hieu_luc(dong: list[str]) -> dict[str, date]:
    """Văn bản định lại ngày hiệu lực của luật khác: câu "Kể từ ngày ..., các bộ luật, luật sau đây có hiệu lực
    thi hành:" rồi liệt kê a), b), c)... Trả {số hiệu luật: ngày}."""
    out = {}
    for i, s in enumerate(dong):
        m = DOI_HIEU_LUC.match(s)
        if not m:
            continue
        for t in dong[i + 1:]:
            if not re.match(r"[a-zđ]\) ", t):
                break
            so = re.search(r"số (\d+/\d{4}/QH\d+)", t)
            if so:
                out[so.group(1)] = _ngay(m)
    return out


def doc_ngay_ban_hanh(dong: list[str]) -> date | None:
    for s in reversed(dong):
        m = THONG_QUA.search(s)
        if m:
            return _ngay(m)
    for s in dong[:12]:
        m = re.search(rf"ngày {NGAY}", s)
        if m:
            return _ngay(m)
    return None


def doc_chuyen_tiep(dan_y: list[Nut], so_hieu: str) -> list[dict]:
    out = []
    for n in dan_y:
        if not RE_TIEU_DE_CT.search(n.text):
            continue
        khoan = [c for c in n.con if c.cap == "khoan"]
        if not khoan:
            out.append({"so_hieu": so_hieu, "vi_tri": f"Điều {n.so}", "trich_doan": n.toan_van()})
        for k in khoan:
            out.append({"so_hieu": so_hieu, "vi_tri": f"khoản {k.so} Điều {n.so}", "trich_doan": k.toan_van()})
    return out
