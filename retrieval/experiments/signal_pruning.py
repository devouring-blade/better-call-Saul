"""Thí nghiệm 10 - bỏ bớt tín hiệu: từ 9 xuống 5 thì kết quả có kém đi không.

Phần 1, trước LLM lọc: bỏ dần các tín hiệu khỏi bộ 9 (trọng số W9), nhìn hạng của bộ tìm và R@ứng viên (nhãn nằm trong
50 ứng viên đưa cho LLM: 35 Điều đầu + 15 Điều bảng tra đề cử). Điều không vào danh sách này thì LLM không thể chọn.
Phần 2, sau LLM lọc: 5 tín hiệu (1 lần gọi, data/loc_5_tin_hieu.json) so với trung bình 3 lần gọi của 9 tín hiệu.
Chênh lệch kèm khoảng tin cậy 95% (bootstrap ghép cặp trên các câu), * = khoảng không chứa 0.

Tín hiệu để bỏ được chọn trên chính bộ câu hỏi này, nên chỉ kết luận được "bỏ đi không kém hơn", không phải "tốt hơn".
Mặc định chỉ đọc phần đã cất. `--goi` gọi LLM cho các câu 5 tín hiệu còn thiếu (~1,2 USD cho cả bộ).
"""
import sys

import numpy as np

from retrieval import companion, evaluate, filter, pipeline
from retrieval.experiments import common
from retrieval.experiments.extra_signals import W9
from retrieval.experiments.llm_filter import khoang_tin_cay
from retrieval.search.searcher import W

HYDE = ("hyde_bm25", "hyde_emb")


def bo(*ten: str) -> dict[str, float]:
    """Bộ trọng số W9 sau khi bỏ các tín hiệu này."""
    return {t: w for t, w in W9.items() if t not in ten}


GOC = "đủ 9 tín hiệu"
PHUONG_AN = {
    GOC: W9,
    "đủ 9, trọng số bằng nhau": dict.fromkeys(W9, 1.0),
    "bỏ dek21": bo("q_dek21"),
    "bỏ 2 HyDE": bo(*HYDE),
    "còn 6: bỏ dek21, 2 HyDE": bo("q_dek21", *HYDE),
    "còn 5: bỏ thêm kn_bm25_rieng (đang dùng)": W,
    "còn 5: bỏ thêm dq_emb": bo("q_dek21", *HYDE, "dq_emb"),
    "còn 5: bỏ thêm kn_emb_rieng": bo("q_dek21", *HYDE, "kn_emb_rieng"),
    "còn 3: q_bm25, q_vn_law, kn_bm25": dict.fromkeys(("q_bm25", "q_vn_law", "kn_bm25"), 1.0),
}
CHI_SO_TIM = ["MRR", "R@10", "R@25", "R@35", "R@50", "R@ứng viên"]
CHI_SO_LOC = ["MRR", "P@1", "R@5", "R@10", "R@20", "R@chọn", "số chọn"]
LAN_9 = ["loc", "loc_2", "loc_3"]
LAN_5 = "loc_5_tin_hieu"


def ti_le(nhan: list[str], ds: list[str]) -> float:
    return sum(n in ds for n in nhan) / len(nhan)


def so_voi_goc(diem: dict[str, dict[str, np.ndarray]], goc: str, chi_so: list[str]) -> tuple[dict, dict]:
    """{phương án: {chỉ số: điểm từng câu}} -> (bảng trung bình, bảng chênh so với phương án goc)."""
    tb = {ten: {c: round(float(x[c].mean()), 4) for c in chi_so} for ten, x in diem.items()}
    chenh = {ten: {c: khoang_tin_cay(diem[goc][c], x[c]) for c in chi_so} for ten, x in diem.items() if ten != goc}
    return tb, chenh


def main(goi: bool = False) -> None:
    ts, tin_hieu, cau = common.bo_tim(), common.tin_hieu(), common.cau_hoi()
    ung_vien = {}                                                    # {trọng số: {id câu: (50 Điều bộ tìm, 50 ứng viên)}}
    for ten, w in PHUONG_AN.items():
        ung_vien[ten] = {}
        for q in cau:
            tim = ts.xep_hang(tin_hieu[q["id"]], w)
            ung_vien[ten][q["id"]] = [m for m, _ in tim], [x["ma"] for x in companion.de_cu(tim)]

    con_5 = "còn 5: bỏ thêm kn_bm25_rieng (đang dùng)"
    de = {q["id"]: filter.de_bai(q["cau_hoi"], ung_vien[con_5][q["id"]][1], pipeline.dieu_hien_hanh()) for q in cau}
    tra_loi = {GOC: [filter.loc_ca_bo(f, de) for f in LAN_9], con_5: [filter.loc_ca_bo(LAN_5, de, goi)]}

    def diem_tim(ten: str, q: dict, nhan: list[str]) -> dict:
        uv = ung_vien[ten][q["id"]][1]
        ca_200 = common.ma(ts.gop(tin_hieu[q["id"]], PHUONG_AN[ten]))
        return evaluate.cham(ca_200, nhan, (10, 25, 35, 50)) | {"R@ứng viên": ti_le(nhan, uv)}

    def diem_loc(ten: str, q: dict, nhan: list[str]) -> dict:
        bo_tim, uv = ung_vien[ten][q["id"]]
        cac_lan = []
        for tl in tra_loi[ten]:
            chon = filter.duoc_chon(uv, tl.get(q["id"]))
            xep = chon + [m for m in bo_tim if m not in chon]
            cac_lan.append(evaluate.cham(xep, nhan) | {"R@chọn": ti_le(nhan, chon), "số chọn": len(chon)})
        return {c: float(np.mean([x[c] for x in cac_lan])) for c in CHI_SO_LOC}

    cac_bang = {}
    for tap, nhan_cua in (("Cả bộ", None), ("Tập câu Điều đi kèm (chỉ chấm Điều chung)", common.dieu_chung())):
        ds = [(q, q["nhan"] if nhan_cua is None else nhan_cua[q["id"]]) for q in cau if nhan_cua is None or q["id"] in nhan_cua]
        for phan, cham, cac_ten, chi_so in (("trước LLM lọc", diem_tim, PHUONG_AN, CHI_SO_TIM),
                                            ("sau LLM lọc", diem_loc, tra_loi, CHI_SO_LOC)):
            diem = {}
            for ten in cac_ten:
                tung_cau = [cham(ten, q, nhan) for q, nhan in ds]
                diem[ten] = {c: np.array([x[c] for x in tung_cau]) for c in chi_so}
            tb, chenh = so_voi_goc(diem, GOC, chi_so)
            cac_bang[f"{tap}, {phan}: {len(ds)} câu"] = tb
            cac_bang[f"{tap}, {phan}: chênh so với {GOC} [KTC 95%]"] = chenh
    common.bao_cao("signal_pruning", cac_bang, "Sau LLM lọc: 9 tín hiệu là trung bình 3 lần gọi, 5 tín hiệu là 1 lần gọi.")


if __name__ == "__main__":
    main(goi="--goi" in sys.argv)
