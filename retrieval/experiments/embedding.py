"""Thí nghiệm 3 - tìm theo nghĩa: hai model embedding, từng model riêng và gộp hai model bằng RRF.

  vn_law  truro7/vn-law-embedding           tinh chỉnh trên hỏi đáp luật
  dek21   huyydangg/DEk21_hcmute_embedding  PhoBERT, cần tách từ
"""
from retrieval.experiments import common

PHUONG_AN = {"vn_law": ["q_vn_law"], "dek21": ["q_dek21"], "vn_law + dek21 (RRF)": ["q_vn_law", "q_dek21"]}


def main() -> None:
    ts, tin_hieu = common.bo_tim(), common.tin_hieu()

    def xep_hang(q: dict) -> dict[str, list[str]]:
        xep = tin_hieu[q["id"]]
        return {ten: common.ma(ts.gop(xep, dict.fromkeys(dung, 1.0))) for ten, dung in PHUONG_AN.items()}

    common.bao_cao("embedding", {"Tìm theo nghĩa (cosine giữa câu hỏi và chunk)": common.do(xep_hang)})


if __name__ == "__main__":
    main()
