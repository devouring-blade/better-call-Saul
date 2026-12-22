"""Thí nghiệm 6 - trọng số gộp 9 tín hiệu: trọng số bằng nhau, trọng số đã chốt (extra_signals.W9), và bỏ từng tín hiệu.

Bảng thứ hai bỏ lần lượt từng tín hiệu khỏi bộ trọng số đã chốt: chỉ số tụt càng nhiều thì tín hiệu đó càng cần.
Bộ trọng số W9 được chọn trên tập dev trong thí nghiệm cũ (leo đồi, mức 0 / 0,5 / 1 / 2); ở đây chỉ đo lại.
Chấm trên 200 Điều đầu, nên MRR lệch chút ít so với các bảng chấm trên 50 Điều đầu (0,7389 so với 0,7387).
"""
from retrieval.experiments import common
from retrieval.experiments.extra_signals import W9


def main() -> None:
    ts, tin_hieu = common.bo_tim(), common.tin_hieu()

    def trong_so(q: dict) -> dict[str, list[str]]:
        xep = tin_hieu[q["id"]]
        return {"9 tín hiệu, trọng số bằng nhau": common.ma(ts.gop(xep, dict.fromkeys(W9, 1.0))),
                "9 tín hiệu, trọng số đã chốt": common.ma(ts.gop(xep, W9))}

    def bo_tung_tin_hieu(q: dict) -> dict[str, list[str]]:
        xep = tin_hieu[q["id"]]
        ket = {"đủ 9 tín hiệu": common.ma(ts.gop(xep, W9))}
        for bo in W9:
            con_lai = {t: w for t, w in W9.items() if t != bo}
            ket[f"bỏ {bo}"] = common.ma(ts.gop(xep, con_lai))
        return ket

    common.bao_cao("fusion", {"Trọng số gộp": common.do(trong_so),
                              "Bỏ từng tín hiệu khỏi bộ trọng số đã chốt": common.do(bo_tung_tin_hieu)})


if __name__ == "__main__":
    main()
