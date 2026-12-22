"""Phần dùng chung của các công cụ: tên bộ luật, đồ thị dẫn chiếu, hàm cắt chữ."""
from __future__ import annotations

from functools import cache

from retrieval import citation_graph, pipeline

SO_HIEU = {"BLHS": "100/2015/QH13", "BLTTHS": "101/2015/QH13", "BLDS": "91/2015/QH13", "BLTTDS": "92/2015/QH13"}
TEN_BO = {"BLHS": "Bộ luật Hình sự 2015", "BLTTHS": "Bộ luật Tố tụng hình sự 2015", "BLDS": "Bộ luật Dân sự 2015",
          "BLTTDS": "Bộ luật Tố tụng dân sự 2015"}


@cache
def do_thi_dan_chieu() -> dict[str, set[str]]:
    """{mã Điều: các Điều có dẫn chiếu với nó}, dựng một lần khi cần."""
    return citation_graph.dung(list(pipeline.dieu_hien_hanh().values()))


def cat(van_ban: str, so_tu: int) -> str:
    """so_tu từ đầu của van_ban, thêm " ..." nếu bị cắt."""
    tu = van_ban.split()
    return " ".join(tu[:so_tu]) + (" ..." if len(tu) > so_tu else "")
