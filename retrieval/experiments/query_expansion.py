"""Thí nghiệm 5 - phần LLM viết thêm cho câu hỏi: khái niệm pháp lý, đoạn giả làm Điều luật (HyDE), doc2query.

Nền = tìm lai trên câu hỏi gốc (comBM25 + vn_law + dek21). Mỗi dòng thêm MỘT nhóm tín hiệu vào nền, dòng cuối thêm
cả ba, để thấy từng nhóm góp bao nhiêu. Bảng thứ hai: từng tín hiệu đứng một mình. Trọng số bằng nhau.
"""
from retrieval.experiments import common

NEN = ["q_bm25", "q_vn_law", "q_dek21"]
NHOM = {"khái niệm": ["kn_bm25", "kn_bm25_rieng", "kn_emb_rieng"],
        "HyDE": ["hyde_bm25", "hyde_emb"],
        "doc2query": ["dq_emb"]}


def main() -> None:
    ts, tin_hieu = common.bo_tim(), common.tin_hieu()

    def them_vao_nen(q: dict) -> dict[str, list[str]]:
        xep = tin_hieu[q["id"]]
        phuong_an = {"nền (câu hỏi gốc)": NEN}
        for ten, dung in NHOM.items():
            phuong_an[f"nền + {ten}"] = NEN + dung
        phuong_an["nền + cả ba"] = NEN + [t for dung in NHOM.values() for t in dung]
        return {ten: common.ma(ts.gop(xep, dict.fromkeys(dung, 1.0))) for ten, dung in phuong_an.items()}

    def dung_mot_minh(q: dict) -> dict[str, list[str]]:
        xep = tin_hieu[q["id"]]
        cac_tin_hieu = [t for dung in NHOM.values() for t in dung]
        return {t: common.ma(xep.get(t, [])) for t in cac_tin_hieu}

    common.bao_cao("query_expansion", {"Thêm từng nhóm tín hiệu vào nền": common.do(them_vao_nen),
                                       "Từng tín hiệu đứng một mình": common.do(dung_mot_minh)})


if __name__ == "__main__":
    main()
