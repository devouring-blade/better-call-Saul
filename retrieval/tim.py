"""Xếp hạng cho một câu hỏi: chấm điểm -> lọc theo thời điểm -> (kết hợp) -> (xếp lại) -> danh sách phiên bản.

Mọi bộ tìm có `ten`, `chuan_bi(kho)` và `cham_diem(cau_hoi) -> np.ndarray` (một điểm cho mỗi phiên bản trong kho).
Bộ kết hợp nhận thêm mặt nạ thời gian vì thứ hạng của từng thành phần phải tính sau khi lọc.
"""
from __future__ import annotations

from typing import Protocol

import numpy as np

from retrieval.kho import Kho


class BoTim(Protocol):
    ten: str

    def chuan_bi(self, kho: Kho) -> None: ...
    def cham_diem(self, cau_hoi: str) -> np.ndarray: ...


class XepLai(Protocol):
    """Reranker: chấm lại từng cặp (câu hỏi, văn bản). Model cụ thể làm sau."""
    ten: str

    def cham(self, cau_hoi: str, ds_van_ban: list[str]) -> list[float]: ...


def diem_da_loc(bo_tim, cau_hoi: str, mat_na: np.ndarray) -> np.ndarray:
    if isinstance(bo_tim, KetHop):
        return bo_tim.cham_diem(cau_hoi, mat_na)
    d = np.asarray(bo_tim.cham_diem(cau_hoi), dtype=float).copy()
    d[~mat_na] = -np.inf
    return d


def thu_hang(diem: np.ndarray, n: int) -> list[int]:
    """n chỉ số điểm cao nhất (bỏ -inf); hòa điểm thì theo thứ tự kho để kết quả tất định."""
    thu_tu = np.argsort(-diem, kind="stable")
    return [int(i) for i in thu_tu[:n] if np.isfinite(diem[i])]


class KetHop:
    """cach='rrf': cộng 1/(k + hạng) của từng thành phần (không cần chỉnh).
    cach='trong_so': chuẩn hóa điểm mỗi thành phần về [0,1] trên `sau` ứng viên đầu, rồi cộng theo trọng số."""

    def __init__(self, ten: str, thanh_phan: list, cach: str = "rrf", trong_so: list[float] | None = None,
                 k: int = 60, sau: int = 100):
        if cach not in ("rrf", "trong_so"):
            raise ValueError("cach phải là 'rrf' hoặc 'trong_so'")
        self.ten, self.thanh_phan, self.cach, self.k, self.sau = ten, thanh_phan, cach, k, sau
        self.trong_so = trong_so or [1.0] * len(thanh_phan)
        if len(self.trong_so) != len(thanh_phan):
            raise ValueError("số trọng số phải bằng số thành phần")

    def chuan_bi(self, kho: Kho) -> None:   # các thành phần đã được chuẩn bị riêng
        self.so_vb = len(kho)

    def cham_diem(self, cau_hoi: str, mat_na: np.ndarray) -> np.ndarray:
        tong = np.zeros(self.so_vb)
        duoc_chon = np.zeros(self.so_vb, dtype=bool)
        for bt, w in zip(self.thanh_phan, self.trong_so):
            d = diem_da_loc(bt, cau_hoi, mat_na)
            top = thu_hang(d, self.sau)
            if not top:
                continue
            duoc_chon[top] = True
            if self.cach == "rrf":
                tong[top] += w / (self.k + np.arange(1, len(top) + 1))
            else:
                v = d[top]
                rong = v.max() - v.min()
                tong[top] += w * ((v - v.min()) / rong if rong > 0 else np.ones(len(top)))
        tong[~duoc_chon] = -np.inf
        return tong


def tim(bo_tim, kho: Kho, cau_hoi: str, mat_na: np.ndarray, n: int = 100,
        xep_lai: XepLai | None = None, so_xep_lai: int = 50) -> list[int]:
    """Trả về chỉ số phiên bản trong kho, tốt nhất trước."""
    ds = thu_hang(diem_da_loc(bo_tim, cau_hoi, mat_na), n)
    if xep_lai and ds:
        dau = ds[:so_xep_lai]
        diem = xep_lai.cham(cau_hoi, [kho.ds[i].van_ban for i in dau])
        dau = [i for _, _, i in sorted(zip([-x for x in diem], range(len(dau)), dau))]
        ds = dau + ds[so_xep_lai:]
    return ds
