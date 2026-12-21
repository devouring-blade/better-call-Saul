"""Thí nghiệm 7 - bảng Điều đi kèm, chưa có LLM: bảng tra đưa được thêm bao nhiêu Điều đúng vào danh sách.

  bộ tìm                    50 Điều đầu của bộ tìm (trọng số đã chốt)
  chèn hạng 11-20           companion.ap_dung: giữ 10 Điều đầu, phần sau xếp lại theo điểm có cộng điểm kéo
  đề cử 35 + 15             companion.de_cu: 35 Điều đầu của bộ tìm + 15 Điều ngoài được kéo mạnh nhất (chưa lọc)
Với dòng đề cử chỉ nên đọc R@50: đó là danh sách ứng viên đưa cho bước lọc, thứ tự bên trong chưa có nghĩa.
Đo trên cả bộ câu hỏi và trên tập câu "Điều đi kèm" (chỉ chấm các Điều chung của câu).
"""
from retrieval import companion
from retrieval.experiments import common
from retrieval.search import W, rrf


def main() -> None:
    ts, tin_hieu = common.bo_tim(), common.tin_hieu()
    cac_k = (10, 20, 35, 50)                                                  # bảng này cần nhìn sâu tới 50

    def xep_hang(q: dict) -> dict[str, list[str]]:
        xep = tin_hieu[q["id"]]
        diem = rrf(xep, W, len(ts.ten_dieu))
        ung_vien = [(ts.ten_dieu[i], float(diem[i])) for i in ts.gop(xep, W)[:50]]
        return {"bộ tìm": [m for m, _ in ung_vien],
                "chèn hạng 11-20": [x["ma"] for x in companion.ap_dung(ung_vien, giu=10, k=50)],
                "đề cử 35 + 15": [x["ma"] for x in companion.de_cu(ung_vien)]}

    ca_bo = common.do(xep_hang, cac_k=cac_k)
    chung = common.do(xep_hang, common.dieu_chung(), cac_k)
    common.bao_cao("companion", {"Cả bộ câu hỏi": ca_bo, "Tập câu Điều đi kèm (chỉ chấm Điều chung)": chung})


if __name__ == "__main__":
    main()
