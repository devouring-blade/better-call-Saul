"""Đọc và kiểm tra bộ đánh giá (câu hỏi + nhãn). Định dạng: JSONL hoặc CSV UTF-8, mô tả trong docs/HUONG_DAN.md.

Mỗi câu hỏi:
  id        bắt buộc, duy nhất
  cau_hoi   bắt buộc
  nhan      bắt buộc: các Điều đúng, mỗi nhãn dạng "BLDS Điều 623 khoản 1" (CSV: ngăn bằng ";")
  ngay      thời điểm áp luật YYYY-MM-DD; bộ thời điểm bắt buộc có, bộ nội dung bỏ trống = luật hiện hành
  loai      noi_dung (mặc định) | thoi_diem
  bo        vang | tong_hop (mặc định vang)
  tra_loi, nguon, ngoai_kho   tùy chọn, chỉ để lưu và thống kê
"""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from retrieval.kho import SO_HIEU, TEN_NGAN, Kho

RE_NHAN = re.compile(
    r"^(?P<bl>BLHS|BLTTHS|BLDS|BLTTDS|\d+/\d{4}/QH\d+)\s+(?:Điều\s+)?(?P<dieu>\d+[a-zđ]?)"
    r"(?:\s+khoản\s+(?P<khoan>[\d\s,]+?))?(?:\s+điểm\s+(?P<diem>[a-zđ\s,]+?))?$", re.I)
LOAI = ("noi_dung", "thoi_diem")
BO = ("vang", "tong_hop")


@dataclass(frozen=True)
class Nhan:
    so_hieu: str
    so_dieu: str
    khoan: tuple[str, ...] = ()
    diem: tuple[str, ...] = ()
    ma: str | None = None           # hash phiên bản có hiệu lực tại thời điểm câu hỏi (điền khi kiểm tra)

    @property
    def dieu(self) -> tuple[str, str]:
        return (self.so_hieu, self.so_dieu)

    def __str__(self) -> str:
        s = f"{TEN_NGAN.get(self.so_hieu, self.so_hieu)} Điều {self.so_dieu}"
        if self.khoan:
            s += " khoản " + ",".join(self.khoan)
        if self.diem:
            s += " điểm " + ",".join(self.diem)
        return s


@dataclass
class CauHoi:
    id: str
    cau_hoi: str
    nhan: list[Nhan]
    ngay: date | None = None
    loai: str = "noi_dung"
    bo: str = "vang"
    tra_loi: str = ""
    nguon: str = ""
    ngoai_kho: list[str] = field(default_factory=list)

    @property
    def dieu_dung(self) -> set[tuple[str, str]]:
        return {n.dieu for n in self.nhan}

    @property
    def phien_ban_dung(self) -> set[str]:
        return {n.ma for n in self.nhan if n.ma}

    @property
    def bo_luat(self) -> list[str]:
        return sorted({TEN_NGAN.get(n.so_hieu, n.so_hieu) for n in self.nhan})


def doc_nhan(s: str) -> Nhan:
    m = RE_NHAN.match(" ".join(s.split()))
    if not m:
        raise ValueError(f"nhãn không đọc được: {s!r} (dạng đúng: 'BLDS Điều 623 khoản 1')")
    bl = m["bl"].upper() if not m["bl"][0].isdigit() else m["bl"]
    so_hieu = SO_HIEU.get(bl, bl)
    tach = lambda g: tuple(x.strip() for x in (g or "").split(",") if x.strip())  # noqa: E731
    return Nhan(so_hieu, m["dieu"].lower(), tach(m["khoan"]), tach(m["diem"].lower() if m["diem"] else None))


def _doc_ngay(s) -> date | None:
    s = (s or "").strip() if isinstance(s, str) else s
    if not s:
        return None
    for dang in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, dang).date()
        except ValueError:
            pass
    raise ValueError(f"ngày không đọc được: {s!r} (dạng YYYY-MM-DD hoặc dd/mm/yyyy)")


def _ds(gia_tri) -> list[str]:
    if gia_tri is None:
        return []
    if isinstance(gia_tri, list):
        return [str(x).strip() for x in gia_tri if str(x).strip()]
    return [x.strip() for x in str(gia_tri).split(";") if x.strip()]


def doc_dong(d: dict) -> CauHoi:
    for truong in ("id", "cau_hoi", "nhan"):
        if not d.get(truong):
            raise ValueError(f"thiếu trường {truong}")
    loai = (d.get("loai") or "noi_dung").strip()
    bo = (d.get("bo") or "vang").strip()
    if loai not in LOAI:
        raise ValueError(f"loai phải là {LOAI}, gặp {loai!r}")
    if bo not in BO:
        raise ValueError(f"bo phải là {BO}, gặp {bo!r}")
    return CauHoi(id=str(d["id"]).strip(), cau_hoi=str(d["cau_hoi"]).strip(),
                  nhan=[doc_nhan(x) for x in _ds(d["nhan"])], ngay=_doc_ngay(d.get("ngay")),
                  loai=loai, bo=bo, tra_loi=d.get("tra_loi") or "", nguon=d.get("nguon") or "",
                  ngoai_kho=_ds(d.get("ngoai_kho")))


def doc_tep(duong_dan: str | Path) -> list[dict]:
    p = Path(duong_dan)
    if p.suffix.lower() == ".csv":
        with p.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    with p.open(encoding="utf-8-sig") as f:
        return [json.loads(dong) for dong in f if dong.strip()]


def kiem_tra(dong: list[dict], kho: Kho, hom_nay: date) -> tuple[list[CauHoi], list[str]]:
    """Trả (câu hỏi hợp lệ đã gắn phiên bản, danh sách lỗi). Câu có lỗi bị loại, không đoán thay."""
    tot, loi, da_co = [], [], set()
    for i, d in enumerate(dong, 1):
        try:
            ch = doc_dong(d)
        except ValueError as e:
            loi.append(f"dòng {i}: {e}")
            continue
        if ch.id in da_co:
            loi.append(f"dòng {i} ({ch.id}): id trùng")
            continue
        if ch.loai == "thoi_diem" and not ch.ngay:
            loi.append(f"{ch.id}: câu hỏi theo thời điểm phải có ngay")
            continue
        ngay = ch.ngay or hom_nay
        nhan_moi, sai = [], []
        for n in ch.nhan:
            if not kho.co_dieu(n.so_hieu, n.so_dieu):
                sai.append(f"{n} không có trong kho")
                continue
            ban = kho.ban_tai(n.so_hieu, n.so_dieu, ngay)
            if ban is None:
                sai.append(f"{n} không có hiệu lực ngày {ngay:%d/%m/%Y}")
                continue
            nhan_moi.append(Nhan(n.so_hieu, n.so_dieu, n.khoan, n.diem, ban.ma))
        if sai:
            loi.append(f"{ch.id}: " + "; ".join(sai))
            continue
        ch.nhan = nhan_moi
        da_co.add(ch.id)
        tot.append(ch)
    return tot, loi
