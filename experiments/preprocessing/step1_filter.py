"""Tầng 2, bước 1: lọc bản hiện hành của mọi Điều từ kho tầng 1.

Mỗi Điều chỉ giữ bản đang có hiệu lực vào ngày chọn (mặc định hôm nay); Điều bãi bỏ hoặc chưa có hiệu lực thì bỏ.
Đầu ra: experiments/preprocessing/data/current.json = {"ngay": ..., "dieu": [...]}.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

from kho_luat import kho

DATA = Path(__file__).resolve().parent / "data"

TEN_TAT = {"100/2015/QH13": "BLHS", "101/2015/QH13": "BLTTHS", "91/2015/QH13": "BLDS", "92/2015/QH13": "BLTTDS"}


def loc(ngay: str | None = None) -> dict:
    ngay = ngay or date.today().isoformat()
    dieu = [{"bo_luat": TEN_TAT.get(d["so_hieu"], d["so_hieu"])} | {k: v for k, v in d.items() if k != "cau_dan"}
            for d in kho.cac_dieu(ngay)]
    return {"ngay": ngay, "dieu": dieu}


def luu(kq: dict) -> Path:
    DATA.mkdir(parents=True, exist_ok=True)
    f = DATA / "current.json"
    f.write_text(json.dumps(kq, ensure_ascii=False, indent=1), encoding="utf-8")
    return f


if __name__ == "__main__":
    kq = loc(sys.argv[1] if len(sys.argv) > 1 else None)
    luu(kq)
    print(f"{kq['ngay']}: {len(kq['dieu'])} Điều hiện hành")
