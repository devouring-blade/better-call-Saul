"""Cây Điều: nhận dạng dòng, dựng cây, tuần tự hóa, khóa sắp xếp (đặc tả mục 3.2-3.5)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# --- 3.2 Nhận dạng dòng ---
RE_PHAN = re.compile(r"^(?i:Phần thứ)\s+(.+)$")
RE_CHUONG = re.compile(r"^(?i:Chương)\s+([IVXLC]+[a-z]?)\b\.?\s*(.*)$")
# Mục đánh số thường ("Mục 4", BLHS) hoặc số La Mã ("Mục II", BLTTHS); "Mục đích …" không khớp.
RE_MUC = re.compile(r"^(?i:Mục)\s+(\d+[a-z]?|[IVXLC]+)(?=[.\s]|$)\.?\s*(.*)$")
RE_DIEU = re.compile(r"^Điều\s+(\d+[a-zđ]?)\s*\.\s*(.*)$")
RE_KHOAN = re.compile(r"^(\d+[a-z]?)\.\s+(.+)$")
RE_DIEM = re.compile(r"^([a-zđ]\d*)\)\s+(.+)$")

# Bảng chữ cái ký hiệu điểm: không có f, j, w, z.
CHU_CAI_DIEM = "abcdđeghiklmnopqrstuvxy"


@dataclass
class Diem:
    so: str
    van_ban: list[str]


@dataclass
class Khoan:
    so: str
    van_ban: list[str]
    diem: list[Diem] = field(default_factory=list)
    van_ban_sau: list[str] = field(default_factory=list)


@dataclass
class Dieu:
    so: str
    tieu_de: str
    mo_dau: list[str] = field(default_factory=list)
    khoan: list[Khoan] = field(default_factory=list)


@dataclass
class DieuNguCanh:
    """Một Điều kèm vị trí Phần/Chương/Mục và số dòng trong file nguồn."""
    dieu: Dieu
    phan: str | None
    chuong: str | None
    muc: str | None
    dong: int


# --- 3.5 Khóa sắp xếp ---
def khoa_so(s: str) -> tuple[int, str]:
    """Khoản, Điều: (int(số), hậu tố). 4 < 4a < 4b < 5."""
    m = re.match(r"^(\d+)([a-zđ]*)$", s)
    if not m:
        raise ValueError(f"ký hiệu số không hợp lệ: {s!r}")
    return int(m.group(1)), m.group(2)


def khoa_diem(s: str) -> tuple[int, int]:
    """Điểm: (vị trí chữ cái, hậu tố số). d < d1 < đ."""
    m = re.match(r"^([a-zđ])(\d*)$", s)
    if not m or m.group(1) not in CHU_CAI_DIEM:
        raise ValueError(f"ký hiệu điểm không hợp lệ: {s!r}")
    return CHU_CAI_DIEM.index(m.group(1)), int(m.group(2) or 0)


def _la_chu_hoa(s: str) -> bool:
    chu = [c for c in s if c.isalpha()]
    return bool(chu) and all(c.isupper() for c in chu)


_RE_DIEM_GIUA_DONG = re.compile(r";\s+(?=([a-zđ])\)\s+\S)")


def tach_diem_dinh_dong(s: str) -> list[str]:
    """File nguồn đôi khi để nhiều điểm chung một đoạn: "b) …cấp trên; c) Vì lý do…; d) Trong khu vực…;".
    Tách tại "; y) " khi y đúng là chữ cái kế tiếp của điểm đứng trước (tránh cắt nhầm "điểm c) …" trong câu)."""
    m = RE_DIEM.match(s)
    if not m or m.group(1) not in CHU_CAI_DIEM:
        return [s]
    out, dau, truoc = [], 0, m.group(1)
    for x in _RE_DIEM_GIUA_DONG.finditer(s):
        ky_hieu = x.group(1)
        if ky_hieu in CHU_CAI_DIEM and truoc in CHU_CAI_DIEM and \
                CHU_CAI_DIEM.index(ky_hieu) == CHU_CAI_DIEM.index(truoc) + 1:
            out.append(s[dau:x.start() + 1])  # giữ dấu ";" cuối điểm trước
            dau, truoc = x.end(), ky_hieu
    out.append(s[dau:])
    return out


def _la_doan_cuoi_khoan(dong_truoc: str, s: str) -> bool:
    """Dòng s (không đánh số) sau một điểm là đoạn riêng của khoản, không phải phần tiếp của điểm:
    điểm trước đã kết thúc câu và s mở đầu bằng chữ hoa. Dòng "-", "+" hoặc dòng sau dấu ":" vẫn thuộc điểm."""
    return dong_truoc.rstrip().endswith((";", ".")) and s[:1].isalpha() and s[:1].isupper()


# --- Dựng cây ---
class _BoDung:
    """Máy trạng thái dựng cây cho một Điều (dùng chung cho văn bản đầy đủ và nội dung trích)."""

    def __init__(self, dieu: Dieu):
        self.dieu = dieu
        self.khoan: Khoan | None = None
        self.diem: Diem | None = None

    def them(self, s: str) -> None:
        m = RE_KHOAN.match(s)
        if m:
            self.khoan = Khoan(m.group(1), [m.group(2)])
            self.dieu.khoan.append(self.khoan)
            self.diem = None
            return
        m = RE_DIEM.match(s)
        if m and self.khoan is not None:
            phan = tach_diem_dinh_dong(s)
            if len(phan) > 1:
                for x in phan:
                    self.them(x)
                return
            if self.khoan.van_ban_sau:
                # Lại gặp điểm sau một đoạn tưởng là đoạn cuối khoản: đoạn đó vẫn thuộc điểm trước.
                self.khoan.diem[-1].van_ban += self.khoan.van_ban_sau
                self.khoan.van_ban_sau = []
            self.diem = Diem(m.group(1), [m.group(2)])
            self.khoan.diem.append(self.diem)
            return
        # Dòng tiếp
        if self.diem is not None and _la_doan_cuoi_khoan(self.diem.van_ban[-1], s):
            # Đoạn không đánh số sau điểm cuối thuộc về khoản ("…; e) …. Khi vắng mặt, cấp trưởng …"):
            # bãi bỏ / sửa điểm cuối không được kéo theo đoạn này.
            self.diem = None
        if self.diem is not None:
            self.diem.van_ban.append(s)
        elif self.khoan is not None and self.khoan.diem:
            self.khoan.van_ban_sau.append(s)
        elif self.khoan is not None:
            self.khoan.van_ban.append(s)
        else:
            # Tiêu đề Điều bị xuống dòng: dòng ngay sau tiêu đề bắt đầu bằng chữ thường.
            if not self.dieu.mo_dau and not self.dieu.khoan and s[:1].islower():
                self.dieu.tieu_de = (self.dieu.tieu_de + " " + s).strip()
            else:
                self.dieu.mo_dau.append(s)


def phan_tich_van_ban(dong: list[str], dong_bat_dau: int = 0) -> list[DieuNguCanh]:
    """Duyệt dòng theo 3.2, giữ ngữ cảnh Phần/Chương/Mục, dựng cây cho từng Điều."""
    ket_qua: list[DieuNguCanh] = []
    phan = chuong = muc = None
    cho_tieu_de: str | None = None  # 'phan' | 'chuong' | 'muc' đang chờ dòng tiêu đề
    bo: _BoDung | None = None

    def gan_tieu_de(loai: str, tieu_de: str, noi: bool = False):
        nonlocal phan, chuong, muc
        cur = {"phan": phan, "chuong": chuong, "muc": muc}[loai]
        moi = (cur + (" " if noi else " - ") + tieu_de) if cur else tieu_de
        if loai == "phan":
            phan = moi
        elif loai == "chuong":
            chuong = moi
        else:
            muc = moi

    vua_gan: str | None = None  # loại tiêu đề vừa gán, để nối tiêu đề chữ hoa bị xuống dòng
    for i, s in enumerate(dong):
        m = RE_PHAN.match(s)
        if m:
            phan, chuong, muc = f"Phần thứ {m.group(1)}", None, None
            cho_tieu_de, vua_gan, bo = "phan", None, None
            continue
        m = RE_CHUONG.match(s)
        if m:
            chuong, muc = f"Chương {m.group(1)}", None
            bo, vua_gan = None, None
            if m.group(2):
                gan_tieu_de("chuong", m.group(2))
                cho_tieu_de, vua_gan = None, "chuong"
            else:
                cho_tieu_de = "chuong"
            continue
        m = RE_MUC.match(s)
        if m:
            muc = f"Mục {m.group(1)}"
            bo, vua_gan = None, None
            if m.group(2):
                gan_tieu_de("muc", m.group(2))
                cho_tieu_de, vua_gan = None, "muc"
            else:
                cho_tieu_de = "muc"
            continue
        m = RE_DIEU.match(s)
        if m:
            d = Dieu(m.group(1), m.group(2).strip())
            bo = _BoDung(d)
            ket_qua.append(DieuNguCanh(d, phan, chuong, muc, dong_bat_dau + i))
            cho_tieu_de = vua_gan = None
            continue
        if cho_tieu_de:
            gan_tieu_de(cho_tieu_de, s)
            vua_gan, cho_tieu_de = cho_tieu_de, None
            continue
        if vua_gan and bo is None and _la_chu_hoa(s):
            gan_tieu_de(vua_gan, s, noi=True)
            continue
        vua_gan = None
        if bo is not None:
            bo.them(s)
        # Dòng ngoài mọi Điều (quốc hiệu, căn cứ...) bị bỏ qua.
    return ket_qua


def phan_tich_dieu(so: str, tieu_de: str, noi_dung: str) -> Dieu:
    """Dựng lại cây từ một dòng dieu_luat (tieu_de + noi_dung đã tuần tự hóa)."""
    bo = _BoDung(Dieu(so, tieu_de))
    for s in noi_dung.split("\n"):
        if s:
            # Không nối vào tiêu đề khi dựng lại từ dữ liệu đã lưu.
            if not bo.dieu.mo_dau and not bo.dieu.khoan and not RE_KHOAN.match(s):
                bo.dieu.mo_dau.append(s)
            else:
                bo.them(s)
    return bo.dieu


def phan_tich_khoan(dong: list[str]) -> list[Khoan]:
    """Nội dung trích ở cấp khoản. Trả [] nếu dòng đầu không phải khoản."""
    if not dong or not RE_KHOAN.match(dong[0]):
        return []
    bo = _BoDung(Dieu("_", ""))
    for s in dong:
        bo.them(s)
    return bo.dieu.khoan


def phan_tich_diem(dong: list[str]) -> list[Diem]:
    """Nội dung trích ở cấp điểm. Trả [] nếu dòng đầu không phải điểm."""
    if not dong or not RE_DIEM.match(dong[0]):
        return []
    k = Khoan("_", [""])
    cur: Diem | None = None
    for s in dong:
        m = RE_DIEM.match(s)
        if m:
            cur = Diem(m.group(1), [m.group(2)])
            k.diem.append(cur)
        else:
            cur.van_ban.append(s)
    return k.diem


def phan_tich_cac_dieu(dong: list[str]) -> list[Dieu]:
    """Nội dung trích ở cấp Điều (có thể nhiều Điều liên tiếp)."""
    return [x.dieu for x in phan_tich_van_ban(dong)]


# --- 3.4 Tuần tự hóa ---
def tuan_tu_hoa(d: Dieu) -> str:
    out = list(d.mo_dau)
    for k in d.khoan:
        out.append(f"{k.so}. {k.van_ban[0]}")
        out += k.van_ban[1:]
        for p in k.diem:
            out.append(f"{p.so}) {p.van_ban[0]}")
            out += p.van_ban[1:]
        out += k.van_ban_sau
    return "\n".join(out)


# --- Kiểm tra thứ tự (A03) ---
def kiem_tra_thu_tu(d: Dieu) -> list[str]:
    """Trả danh sách mô tả lỗi khoản/điểm không tăng dần."""
    loi = []
    truoc = None
    for k in d.khoan:
        try:
            kk = khoa_so(k.so)
        except ValueError:
            loi.append(f"khoản {k.so!r} không hợp lệ")
            continue
        if truoc is not None and kk <= truoc:
            loi.append(f"khoản {k.so} sau khoản {truoc[0]}{truoc[1]}")
        truoc = kk
        dt = None
        for p in k.diem:
            try:
                kp = khoa_diem(p.so)
            except ValueError:
                loi.append(f"điểm {p.so!r} khoản {k.so} không hợp lệ")
                continue
            if dt is not None and kp <= dt:
                loi.append(f"điểm {p.so} khoản {k.so} không tăng dần")
            dt = kp
    return loi
