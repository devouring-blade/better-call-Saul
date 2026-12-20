"""B2: dựng dàn ý văn bản sửa đổi, tìm khối sửa đổi cho từng bộ luật, tách chỉ dẫn và nội dung trích.

Dàn ý: Điều (của văn bản sửa đổi) > khoản > điểm. Dòng nằm trong nội dung trích (ngoặc kép
nhiều dòng) không bao giờ được xét là chỉ dẫn (đặc tả 5.2).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from experiments.data_processing.b2_sua_doi.hieu_cau.cay_dieu import RE_DIEU
from experiments.data_processing.b2_sua_doi.hieu_cau.ten_bo_luat import MAC_DINH, bang_cua_van_ban, theo_so_hoac_nam

DONG_TU = r"(?:Sửa đổi|Bổ sung|Bãi bỏ|Thay thế|Bỏ|Đính chính|Thay|Sửa)"
RE_KHOAN_VB = re.compile(r"^(\d+)\.\s+(.+)$")
RE_DIEM_VB = re.compile(r"^([a-zđ])\)\s+(.+)$")
RE_BAT_DAU_DONG_TU = re.compile(rf"^{DONG_TU}\b")
MO, DONG = "“", "”"

RE_BO_LUAT = re.compile(
    r"Bộ luật (?P<ten>Tố tụng hình sự|Tố tụng dân sự|Hình sự|Dân sự)(?![\w ]*?\bnày)"
    r"(?: số (?P<so>\d+/\d{4}/QH\d+)| năm (?P<nam>\d{4}))?",
    re.IGNORECASE)
# Nghị quyết HĐTP sửa nghị quyết HĐTP: khối "Sửa đổi, bổ sung một số điều của Nghị quyết số 02/2018/NQ-HĐTP ..."
# Ưu tiên hơn tên bộ luật vì trích yếu của nghị quyết bị sửa thường nhắc tới bộ luật nó hướng dẫn.
RE_NQ = re.compile(r"\b(?:của|tại|kèm theo)\s+Nghị quyết số (?P<so>\d+/\d{4}/NQ-HĐTP)")
RE_LUAT_KHAC = re.compile(
    r"\b(?:của|tại)\s+(?:(?:Bộ luật|Luật|Pháp lệnh|Nghị quyết)\s+(?!này\b|có liên quan)[A-ZĐÂƠƯÁÀẢÃẠ0-9]"
    r"|các luật|một số luật)", re.UNICODE)
RE_NHOM = re.compile(r"\b(?:một số|sau đây)\b", re.IGNORECASE)


class LoiTachChiDan(Exception):
    pass


@dataclass
class Nut:
    cap: str            # 'dieu' | 'khoan' | 'diem'
    so: str
    text: str           # tiêu đề Điều hoặc câu mở đầu khoản/điểm
    dong: int
    con: list["Nut"] = field(default_factory=list)
    cha: "Nut | None" = None
    noi_dung: list[str] = field(default_factory=list)   # dòng nội dung trích (còn ngoặc)
    dong_them: list[str] = field(default_factory=list)  # dòng thường khác (không phải trích)

    def vi_tri(self) -> str:
        p, n = [], self
        while n is not None:
            p.append({"dieu": "Điều", "khoan": "khoản", "diem": "điểm"}[n.cap] + " " + n.so)
            n = n.cha
        return " ".join(p)

    def toan_van(self) -> str:
        """Toàn bộ chữ của nút (dùng cho điều khoản hiệu lực, chuyển tiếp)."""
        out = [] if self.cap == "dieu" else [f"{self.so}{'.' if self.cap == 'khoan' else ')'} {self.text}"]
        out += self.dong_them
        for c in self.con:
            out.append(c.toan_van())
        return "\n".join(out)


@dataclass
class ChiDanTho:
    thu_tu: int
    so_hieu_dich: str
    vi_tri: str
    cau_dan: str
    noi_dung_trich: str | None
    la_cha: bool
    vi_tri_cha: str | None
    dong: int
    loi: list[dict] = field(default_factory=list)
    cau_ngu_canh: list[str] = field(default_factory=list)  # câu của chỉ dẫn cha / tiêu đề khối, gần nhất trước


def bo_trich_dan_noi_dong(s: str) -> str:
    """Thay các cụm “...” trong một dòng bằng ⟨⟩ để xét câu dẫn mà không bị chữ trong ngoặc làm nhiễu."""
    return re.sub(r"“[^”]*”|\"[^\"]*\"", "⟨⟩", s)


def _do_sau(s: str, d: int) -> int:
    for ch in s:
        if ch == MO:
            d += 1
        elif ch == DONG:
            d -= 1
        elif ch == '"':
            d = d + 1 if d % 2 == 0 else d - 1
    return d


def dung_dan_y(dong: list[str]) -> list[Nut]:
    """Dựng dàn ý Điều > khoản > điểm của văn bản sửa đổi; gắn nội dung trích vào nút gần nhất."""
    cac_dieu: list[Nut] = []
    dieu = khoan = diem = None
    d = 0
    mo_tai = None
    for i, s in enumerate(dong):
        trong_trich = d > 0 or s.startswith((MO, '"'))
        if trong_trich:
            if d == 0:
                mo_tai = i
            d = _do_sau(s, d)
            nut = diem or khoan or dieu
            if nut is not None:
                nut.noi_dung.append(s)
            if d < 0:
                d = 0
            continue
        d = _do_sau(s, d)
        if d != 0:  # ngoặc mở trong một câu dẫn mà không đóng trên cùng dòng
            mo_tai = i
        m = RE_DIEU.match(s)
        if m:
            dieu = Nut("dieu", m.group(1), m.group(2).strip(), i)
            cac_dieu.append(dieu)
            khoan = diem = None
            continue
        if dieu is None:
            continue
        m = RE_KHOAN_VB.match(s)
        if m:
            khoan = Nut("khoan", m.group(1), m.group(2), i, cha=dieu)
            dieu.con.append(khoan)
            diem = None
            continue
        m = RE_DIEM_VB.match(s)
        if m:
            cha = khoan or dieu
            diem = Nut("diem", m.group(1), m.group(2), i, cha=cha)
            cha.con.append(diem)
            continue
        (diem or khoan or dieu).dong_them.append(s)
    if d != 0:
        raise LoiTachChiDan(f"B01_NGOAC_KHONG_DONG: ngoặc mở ở dòng {mo_tai + 1} không được đóng")
    return cac_dieu


def bo_luat_duoc_nhac(text: str, ten: dict[str, str] = MAC_DINH) -> str | None:
    """Văn bản đích được nhắc: nghị quyết HĐTP (nếu có) hoặc bộ luật."""
    t = bo_trich_dan_noi_dong(text)
    m = RE_NQ.search(t)
    if m:
        return m.group("so")
    m = RE_BO_LUAT.search(t)
    if not m:
        return None
    return theo_so_hoac_nam(m.group("ten"), m.group("so"), m.group("nam"), ten)


def phan_loai_nut(n: Nut, ten: dict[str, str] = MAC_DINH) -> tuple[bool, str | None]:
    """Trả (là tiêu đề khối?, đích tường minh). Đích: so_hieu bộ luật | 'khac' | None."""
    t = bo_trich_dan_noi_dong(n.text)
    bl = bo_luat_duoc_nhac(t, ten)
    m_khac = RE_LUAT_KHAC.search(t)
    khac = bool(m_khac) and bl is None
    bat_dau_dong_tu = bool(RE_BAT_DAU_DONG_TU.match(t))
    if n.cap == "dieu":
        la_khoi = bat_dau_dong_tu and (bl is not None or khac or "luật" in t.lower())
        return la_khoi, (bl if bl else ("khac" if khac else None))
    # "một số / sau đây" chỉ tính ở phần TRƯỚC tên luật (đuôi "đã được sửa đổi, bổ sung một số điều theo..."
    # không làm câu thành tiêu đề khối).
    m_bl = RE_NQ.search(t) or RE_BO_LUAT.search(t)
    cat = min([x.start() for x in (m_bl, m_khac) if x] or [len(t)])
    la_khoi = bat_dau_dong_tu and bool(RE_NHOM.search(t[:cat])) and (bl is not None or khac)
    if la_khoi:
        return True, bl if bl else "khac"
    # Chỉ dẫn đơn lẻ nêu thẳng bộ luật đích ("... Điều 32 của Bộ luật Tố tụng dân sự số 92/2015/QH13 như sau:")
    if bat_dau_dong_tu and bl:
        return False, bl
    if bat_dau_dong_tu and khac:
        return False, "khac"
    return False, None


def noi_dung_trich(dong_trich: list[str]) -> str | None:
    """Bỏ cặp ngoặc ngoài cùng và các ký tự . ; theo sau dấu đóng."""
    if not dong_trich:
        return None
    ds = list(dong_trich)
    ds[0] = ds[0][1:] if ds[0][:1] in (MO, '"') else ds[0]
    cuoi = ds[-1].rstrip()
    m = re.search(r"[”\"]\s*[.;,]*\s*$", cuoi)
    if m:
        cuoi = cuoi[:m.start()]
    ds[-1] = cuoi
    return "\n".join(x for x in ds if x.strip())


def tach(dong: list[str]) -> tuple[list[ChiDanTho], list[Nut]]:
    """Trả (danh sách chỉ dẫn theo thứ tự, dàn ý văn bản)."""
    dan_y = dung_dan_y(dong)
    ten = bang_cua_van_ban(dong)
    ket_qua: list[ChiDanTho] = []
    thu_tu = 0

    def them(n: Nut, cau: str, noi_dung: list[str], dich: str, vi_tri_cha, ngu_canh: list[str], la_cha: bool):
        nonlocal thu_tu
        thu_tu += 1
        cd = ChiDanTho(thu_tu=thu_tu, so_hieu_dich=dich, vi_tri=n.vi_tri(), cau_dan=cau,
                       noi_dung_trich=noi_dung_trich(noi_dung), la_cha=la_cha, vi_tri_cha=vi_tri_cha,
                       dong=n.dong, cau_ngu_canh=list(ngu_canh))
        if cd.cau_dan.rstrip().endswith("như sau:") and not cd.noi_dung_trich and not cd.la_cha:
            cd.loi.append({"ma": "B03_THIEU_NOI_DUNG_TRICH",
                           "chi_tiet": "câu dẫn kết thúc bằng 'như sau:' nhưng không có nội dung trích"})
        ket_qua.append(cd)

    def duyet(n: Nut, dich: str | None, la_trong_khoi: bool, vi_tri_cha: str | None, ngu_canh: list[str]):
        la_khoi, dich_rieng = phan_loai_nut(n, ten)
        if la_khoi:
            dich_moi = dich_rieng if dich_rieng is not None else dich
            nc = [n.text] + ngu_canh
            con_dt = [c for c in n.con if RE_BAT_DAU_DONG_TU.match(bo_trich_dan_noi_dong(c.text))]
            if n.cap == "dieu" and not con_dt and dich_moi not in (None, "khac"):
                # Điều của luật khác chỉ sửa một chỗ: câu dẫn là đoạn không đánh số ngay dưới tiêu đề Điều.
                cau = next((x for x in n.dong_them if RE_BAT_DAU_DONG_TU.match(bo_trich_dan_noi_dong(x))), None)
                if cau:
                    bl = bo_luat_duoc_nhac(cau, ten)
                    them(n, cau, n.noi_dung, bl or dich_moi, None, nc, False)
                    return
            for c in n.con:
                duyet(c, dich_moi, True, None, nc)
            return
        dich_hieu_luc = dich_rieng if dich_rieng is not None else dich
        if n.cap == "dieu":
            # Điều không phải khối (hiệu lực, chuyển tiếp...): chỉ nhận chỉ dẫn con nêu thẳng bộ luật đích.
            for c in n.con:
                duyet(c, None, True, None, [])
            return
        if not la_trong_khoi or dich_hieu_luc in (None, "khac"):
            return
        con_chi_dan = [c for c in n.con if RE_BAT_DAU_DONG_TU.match(bo_trich_dan_noi_dong(c.text))]
        cau = n.text
        if n.dong_them and not n.noi_dung:
            cau = " ".join([n.text, *n.dong_them])   # câu dẫn bị xuống dòng
        them(n, cau, n.noi_dung, dich_hieu_luc, vi_tri_cha, ngu_canh, bool(con_chi_dan))
        for c in n.con:
            duyet(c, dich_hieu_luc, True, n.vi_tri(), [n.text] + ngu_canh)

    for d in dan_y:
        duyet(d, None, False, None, [])
    return ket_qua, dan_y


def tac_dong_den(chi_dan: list[ChiDanTho]) -> list[str]:
    out = []
    for c in chi_dan:
        if c.so_hieu_dich not in out:
            out.append(c.so_hieu_dich)
    return out
