"""Kho tìm kiếm: mỗi phiên bản Điều luật (một dòng dieu_luat) là một văn bản để tìm.

Phiên bản có khoảng hiệu lực rỗng (valid_from = valid_to, ví dụ bản gốc bị thay ngay ngày có hiệu lực)
không bao giờ có hiệu lực nên bị bỏ khỏi kho.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import numpy as np

TEN_NGAN = {"100/2015/QH13": "BLHS", "101/2015/QH13": "BLTTHS", "91/2015/QH13": "BLDS", "92/2015/QH13": "BLTTDS"}
SO_HIEU = {v: k for k, v in TEN_NGAN.items()}

RE_DAU_KHOAN = re.compile(r"^\d+[a-z]?\.\s", re.M)


@dataclass(frozen=True)
class PhienBan:
    ma: str                 # hash của dòng dieu_luat
    so_hieu: str
    so_dieu: str
    tieu_de: str
    noi_dung: str
    valid_from: date
    valid_to: date | None

    @property
    def dieu(self) -> tuple[str, str]:
        return (self.so_hieu, self.so_dieu)

    @property
    def dau_dieu(self) -> str:
        return f"{TEN_NGAN.get(self.so_hieu, self.so_hieu)} Điều {self.so_dieu}. {self.tieu_de}"

    @property
    def van_ban(self) -> str:
        return f"{self.dau_dieu}\n{self.noi_dung}"

    def hieu_luc_tai(self, ngay: date) -> bool:
        return self.valid_from <= ngay and (self.valid_to is None or ngay < self.valid_to)

    def cac_doan(self) -> list[str]:
        """Chia theo khoản, mỗi đoạn mang đầu Điều để không mất ngữ cảnh. Điều không chia khoản -> 1 đoạn."""
        vi_tri = [m.start() for m in RE_DAU_KHOAN.finditer(self.noi_dung)]
        if len(vi_tri) < 2:
            return [self.van_ban]
        if vi_tri[0] != 0:
            vi_tri.insert(0, 0)
        vi_tri.append(len(self.noi_dung))
        return [f"{self.dau_dieu}\n{self.noi_dung[a:b].strip()}" for a, b in zip(vi_tri, vi_tri[1:]) if self.noi_dung[a:b].strip()]


class Kho:
    def __init__(self, ds: list[PhienBan]):
        self.ds = sorted(ds, key=lambda p: (p.so_hieu, _khoa_so(p.so_dieu), p.valid_from, p.ma))
        self.vi_tri = {p.ma: i for i, p in enumerate(self.ds)}

    def __len__(self) -> int:
        return len(self.ds)

    def mat_na(self, ngay: date | None) -> np.ndarray:
        """True ở các phiên bản có hiệu lực tại `ngay`; ngay=None -> mọi phiên bản (không lọc thời gian)."""
        if ngay is None:
            return np.ones(len(self.ds), dtype=bool)
        return np.array([p.hieu_luc_tai(ngay) for p in self.ds], dtype=bool)

    def ban_tai(self, so_hieu: str, so_dieu: str, ngay: date) -> PhienBan | None:
        for p in self.ds:
            if p.so_hieu == so_hieu and p.so_dieu == so_dieu and p.hieu_luc_tai(ngay):
                return p
        return None

    def co_dieu(self, so_hieu: str, so_dieu: str) -> bool:
        return any(p.so_hieu == so_hieu and p.so_dieu == so_dieu for p in self.ds)


def _khoa_so(so_dieu: str) -> tuple[int, str]:
    m = re.match(r"(\d+)(.*)", so_dieu)
    return (int(m.group(1)), m.group(2)) if m else (0, so_dieu)


def tai_kho(conn) -> Kho:
    rows = conn.execute(
        "SELECT trim(hash) AS ma, so_hieu, so_dieu, tieu_de, noi_dung, valid_from, valid_to FROM dieu_luat"
        " WHERE valid_to IS NULL OR valid_to > valid_from").fetchall()
    return Kho([PhienBan(**r) for r in rows])
