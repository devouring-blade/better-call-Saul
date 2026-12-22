"""Thí nghiệm 4 - tìm lai: gộp tìm theo chữ và tìm theo nghĩa bằng RRF, và hằng số k của RRF.

    điểm(Điều) = Σ tín hiệu  1 / (k + hạng của Điều trong tín hiệu đó)
Hệ thống dùng k = 60 (searcher.K_RRF).
"""
from retrieval.experiments import common
from retrieval.search.searcher import rrf

GOP = {"comBM25": ["q_bm25"],
       "vn_law": ["q_vn_law"],
       "comBM25 + vn_law": ["q_bm25", "q_vn_law"],
       "comBM25 + dek21": ["q_bm25", "q_dek21"],
       "comBM25 + vn_law + dek21": ["q_bm25", "q_vn_law", "q_dek21"]}
CAC_K = [1, 10, 30, 60, 100, 200]


def main() -> None:
    ts, tin_hieu = common.bo_tim(), common.tin_hieu()
    so_dieu = len(ts.ten_dieu)

    def gop_tin_hieu(q: dict) -> dict[str, list[str]]:
        xep = tin_hieu[q["id"]]
        return {ten: common.ma(ts.gop(xep, dict.fromkeys(dung, 1.0))) for ten, dung in GOP.items()}

    def hang_so_k(q: dict) -> dict[str, list[str]]:
        xep = tin_hieu[q["id"]]
        w = dict.fromkeys(GOP["comBM25 + vn_law + dek21"], 1.0)
        return {f"k = {k}": common.ma(ts.dau_bang(rrf(xep, w, so_dieu, k), chi_duong=True)) for k in CAC_K}

    common.bao_cao("hybrid", {"Gộp tìm theo chữ và theo nghĩa (RRF, k = 60)": common.do(gop_tin_hieu),
                              "Hằng số k của RRF (comBM25 + vn_law + dek21)": common.do(hang_so_k)})


if __name__ == "__main__":
    main()
