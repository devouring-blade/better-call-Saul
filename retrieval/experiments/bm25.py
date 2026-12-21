"""Thí nghiệm 1 - tìm theo chữ: BM25 trên âm tiết, BM25 trên cặp âm tiết, và comBM25 với các giá trị λ.

    comBM25 = λ · BM25(âm tiết) + (1 − λ) · BM25(cặp âm tiết)
λ = 1 là BM25 âm tiết thuần, λ = 0 là BM25 cặp âm tiết thuần. Hệ thống dùng λ = 0,4 (bm25.LAMBDA).
"""
from retrieval.experiments import common

CAC_LAMBDA = [1.0, 0.8, 0.6, 0.5, 0.4, 0.3, 0.2, 0.0]


def ten_dong(lam: float) -> str:
    if lam == 1:
        return "BM25 âm tiết (λ = 1)"
    if lam == 0:
        return "BM25 cặp âm tiết (λ = 0)"
    return f"comBM25 λ = {lam}"


def main() -> None:
    ts = common.bo_tim()

    def xep_hang(q: dict) -> dict[str, list[str]]:
        diem_don = ts.bm.don.diem(q["cau_hoi"])             # điểm từng chunk
        diem_cap = ts.bm.cap.diem(q["cau_hoi"])
        ket = {}
        for lam in CAC_LAMBDA:
            diem = lam * diem_don + (1 - lam) * diem_cap
            ket[ten_dong(lam)] = common.ma(ts.dau_bang(ts.diem_dieu(diem), chi_duong=True))
        return ket

    common.bao_cao("bm25", {"Tìm theo chữ (chỉ câu hỏi, chưa có tín hiệu nào khác)": common.do(xep_hang)})


if __name__ == "__main__":
    main()
