"""Thí nghiệm 8 - LLM lọc: LLM đọc câu hỏi cùng danh sách ứng viên và chọn các Điều cần viện dẫn.

  bộ tìm                    trọng số đã chốt, không lọc
  LLM lọc 35 Điều đầu       LLM chọn trong 35 Điều đầu của bộ tìm (dòng đối chứng: không có bảng tra)
  LLM lọc 35 + 15 đề cử     LLM chọn trong 35 Điều đầu + 15 Điều bảng tra đề cử (cách hệ thống dùng)
Điều LLM chọn xếp lên đầu, phần còn lại của bộ tìm theo sau. Hai dòng LLM chỉ khác nhau ở 15 Điều bảng tra đề cử.
Câu trả lời của LLM đọc từ retrieval/data/loc.json và loc_khong_di_kem.json (mỗi cách gọi LLM một lần).
"""
import json

from retrieval import companion, llm
from retrieval.chunk import DATA
from retrieval.experiments import common
from retrieval.search import W, rrf


def main() -> None:
    ts, tin_hieu = common.bo_tim(), common.tin_hieu()
    tra_loi = {ten: json.loads((DATA / f"{ten}.json").read_text(encoding="utf-8")) for ten in ("loc", "loc_khong_di_kem")}
    so_chon = {"LLM lọc 35 Điều đầu": [], "LLM lọc 35 + 15 đề cử": []}

    def xep_hang(q: dict) -> dict[str, list[str]]:
        xep = tin_hieu[q["id"]]
        diem = rrf(xep, W, len(ts.ten_dieu))
        ung_vien = [(ts.ten_dieu[i], float(diem[i])) for i in ts.gop(xep, W)[:50]]
        bo_tim = [m for m, _ in ung_vien]
        ket = {"bộ tìm": bo_tim}
        cac_cach = [("LLM lọc 35 Điều đầu", "loc_khong_di_kem", bo_tim[:35]),
                    ("LLM lọc 35 + 15 đề cử", "loc", [x["ma"] for x in companion.de_cu(ung_vien)])]
        for ten, file_cat, danh_sach in cac_cach:
            chon = llm.chon_loc(danh_sach, tra_loi[file_cat].get(q["id"]))
            ket[ten] = chon + [m for m in bo_tim if m not in chon]
            so_chon[ten].append(len(chon))
        return ket

    ca_bo = common.do(xep_hang)
    trung_binh = {ten: round(sum(x) / len(x), 2) for ten, x in so_chon.items()}       # tính trên cả bộ câu hỏi
    chung = common.do(xep_hang, common.dieu_chung())
    common.bao_cao("llm_filter", {"Cả bộ câu hỏi": ca_bo, "Tập câu Điều đi kèm (chỉ chấm Điều chung)": chung},
                   ghi_chu=f"Số Điều LLM chọn trung bình mỗi câu: {trung_binh}")


if __name__ == "__main__":
    main()
