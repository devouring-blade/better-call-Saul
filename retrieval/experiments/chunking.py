"""Thí nghiệm 2 - cắt chunk: ngưỡng TAU (số âm tiết tối đa của một chunk) ảnh hưởng tới tìm theo chữ thế nào.

Cắt lại kho với từng ngưỡng rồi tìm bằng comBM25. Chỉ đo tìm theo chữ: đo với embedding phải mã hóa lại cả kho cho
mỗi ngưỡng (chạy CPU rất lâu). Hệ thống dùng TAU = 300 (chunk.TAU).
"""
import numpy as np

from retrieval.experiments import common
from retrieval.index import chunk
from retrieval.search.bm25 import ComBM25

CAC_TAU = [150, 300, 600, float("inf")]         # inf = không cắt, mỗi Điều một chunk


def main() -> None:
    ts = common.bo_tim()
    vi_tri = {m: i for i, m in enumerate(ts.ten_dieu)}
    chi_muc = {}                                # tên dòng -> (bộ tìm comBM25, chunk thứ j thuộc Điều nào)
    for tau in CAC_TAU:
        chunks = [c for d in chunk.doc_dieu() for c in chunk.cat(d, tau)]
        ten = "không cắt (cả Điều)" if tau == float("inf") else f"TAU = {tau}"
        cua_dieu = np.array([vi_tri[chunk.ma(c)] for c in chunks])
        chi_muc[f"{ten}: {len(chunks)} chunk"] = (ComBM25([c["text_bm25"] for c in chunks]), cua_dieu)

    def xep_hang(q: dict) -> dict[str, list[str]]:
        ket = {}
        for ten, (bm, cua_dieu) in chi_muc.items():
            diem = ts.diem_dieu(bm.diem(q["cau_hoi"]), cua_dieu)
            ket[ten] = common.ma(ts.dau_bang(diem, chi_duong=True))
        return ket

    common.bao_cao("chunking", {"Ngưỡng cắt chunk, tìm bằng comBM25": common.do(xep_hang)})


if __name__ == "__main__":
    main()
