"""Bước 4 (thử nghiệm): so khớp theo khung cấu thành pháp lý.

Luật hình sự và dân sự đều mô tả một quy phạm theo cùng một khung: ai (chủ thể), làm gì / sự kiện gì (hành vi), tác
động lên cái gì (đối tượng), trong điều kiện nào (điều kiện, tình tiết, định lượng, lỗi, thời hạn), và hậu quả pháp lý
ra sao (hình phạt, quyền, nghĩa vụ, hiệu lực, quyết định tố tụng). Thay vì so câu hỏi với Điều như hai văn bản phẳng,
cả hai được tách theo cùng năm ô rồi so từng ô với đúng ô đó:
  - mỗi Điều có một thẻ cấu thành, LLM trích một lần từ toàn văn Điều (offline);
  - mỗi câu hỏi được LLM phân tích theo cùng khung;
  - ô s của câu hỏi chỉ được chấm comBM25 với ô s của các thẻ, nên "tài sản" ở ô đối tượng không khớp nhầm với "bồi
    thường bằng tài sản" ở ô hệ quả.
Mỗi ô cho một danh sách Điều; các danh sách gộp với tầng B bằng RRF:
    điểm(Điều) = 1/(60 + hạng trong B) + u · Σ_ô  1/(60 + hạng trong ô)
So sánh với "thẻ phẳng" (nối cả năm ô ở cả hai phía, chấm một lần) để biết việc tách ô có đáng không.
Tham số chỉ chọn và chấm trên dev; test để nguyên.
"""
from __future__ import annotations

import csv
import json
import re
import sys

import numpy as np

from experiments.BM25.combm25 import LAMBDA, ComBM25
from experiments.evaluate import chia_dev_test, doc_cau_hoi, doc_chunks, ma_dieu
from experiments.proposed import llm, step1_issues, step2_graph
from experiments.proposed.__main__ import cham_them, trung_binh, xep

O = ["chu_the", "hanh_vi", "doi_tuong", "dieu_kien", "he_qua"]
KHUNG = """Khung gồm năm ô:
- chu_the: ai (người phạm tội, pháp nhân thương mại, bên bán, người thừa kế, đương sự, Tòa án, Viện kiểm sát, ...)
- hanh_vi: hành vi, sự kiện pháp lý hoặc thủ tục chính (trộm cắp, giao kết hợp đồng, chết, khởi kiện, kháng cáo, ...)
- doi_tuong: cái bị tác động hoặc được bàn tới (tài sản, tính mạng, sức khỏe, quyền sử dụng đất, di sản, chứng cứ, ...)
- dieu_kien: điều kiện, tình tiết, định lượng, lỗi, độ tuổi, thời hạn, thời hiệu (giá trị tài sản, cố ý, tái phạm, ...)
- he_qua: hậu quả pháp lý (hình phạt, mức phạt, bồi thường, vô hiệu, quyền và nghĩa vụ, quyết định tố tụng, ...)
Mỗi ô là danh sách cụm từ ngắn, ghi cả thuật ngữ luật lẫn cách nói đời thường nếu khác nhau. Ô không có thì để [].
KHÔNG ghi số Điều, số khoản, tên văn bản."""

HE_THONG_DIEU = f"""Bạn là luật sư Việt Nam. Người dùng đưa toàn văn một Điều luật. Hãy tóm Điều đó theo khung cấu thành pháp
lý, gom ý của mọi khoản, điểm; mỗi ô tối đa 8 cụm.
{KHUNG}
Trả về đúng một JSON: {{"chu_the": [...], "hanh_vi": [...], "doi_tuong": [...], "dieu_kien": [...], "he_qua": [...]}}"""

HE_THONG_HOI = f"""Bạn là luật sư Việt Nam. Người dùng đưa một câu hỏi pháp luật viết bằng lời đời thường, thuộc phạm vi Bộ luật
Hình sự, Bộ luật Tố tụng hình sự, Bộ luật Dân sự hoặc Bộ luật Tố tụng dân sự. Hãy phân tích tình huống trong câu hỏi
theo khung cấu thành pháp lý: điền những gì câu hỏi nêu hoặc ngụ ý, và ở ô he_qua ghi hậu quả pháp lý mà người hỏi muốn
biết. Mỗi ô tối đa 6 cụm.
{KHUNG}
Trả về đúng một JSON: {{"chu_the": [...], "hanh_vi": [...], "doi_tuong": [...], "dieu_kien": [...], "he_qua": [...]}}"""


def lam_sach(kq: dict) -> dict[str, str]:
    """{ô: chuỗi cụm từ}, đã xóa mọi "Điều N", "khoản N"."""
    ra = {}
    for o in O:
        ds = kq.get(o) if isinstance(kq, dict) else None
        ds = ds if isinstance(ds, list) else []
        ra[o] = " ; ".join(x for x in (re.sub(r"\s+", " ", step1_issues.SO_DIEU.sub(" ", str(v))).strip(" ,.;:-")
                                       for v in ds) if x)
    return ra


def van_ban_dieu(d: dict) -> str:
    return f"Điều {d['so_dieu']}. {d['tieu_de'] or ''}\n{d['chuong'] or ''}\n{(d['noi_dung'] or '')[:6000]}"


def hang(diem: np.ndarray) -> np.ndarray:
    """Hạng (1 = cao nhất) của từng Điều; Điều điểm 0 xếp cuối."""
    h = np.empty(len(diem))
    h[np.argsort(-diem, kind="stable")] = np.arange(1, len(diem) + 1)
    h[diem <= 0] = 1e9
    return h


def main() -> None:
    chunks = doc_chunks()
    ten_dieu = sorted({ma_dieu(c) for c in chunks})
    vi_tri = {m: i for i, m in enumerate(ten_dieu)}
    cua_dieu = np.array([vi_tri[ma_dieu(c)] for c in chunks])
    he_chunk = ComBM25([c["text_bm25"] for c in chunks])

    def combm25(he, t):
        d1, d2 = he.hai_diem(t)
        return LAMBDA * d1 + (1 - LAMBDA) * d2

    def len_dieu(s):  # điểm chunk -> điểm Điều (chunk tốt nhất)
        d = np.zeros(len(ten_dieu))
        np.maximum.at(d, cua_dieu, s)
        return d

    dev, _ = chia_dev_test(doc_cau_hoi("thuc_te", set(ten_dieu)))

    # Thẻ cấu thành của mọi Điều, phân tích khung của các câu dev
    dieu = {step2_graph.ma(d["bo_luat"], d["so_dieu"]): d for d in step2_graph.doc_dieu()}
    the = llm.chay_nhieu("element_cards", {m: (HE_THONG_DIEU, van_ban_dieu(dieu[m])) for m in ten_dieu})
    hoi = llm.chay_nhieu("element_questions", {q["id"]: (HE_THONG_HOI, q["cau_hoi"]) for q in dev})
    the = {m: lam_sach(the.get(m, {})) for m in ten_dieu}
    hoi = {i: lam_sach(v) for i, v in hoi.items()}
    print(f"thẻ: {sum(any(t.values()) for t in the.values())}/{len(ten_dieu)} Điều; "
          f"khung câu hỏi: {len(hoi)}/{len(dev)} câu dev")

    he_o = {o: ComBM25([f"{the[m][o]}" for m in ten_dieu]) for o in O}
    he_phang = ComBM25([" ; ".join(the[m][o] for o in O) for m in ten_dieu])
    kn = {k: step1_issues.lam_sach(v) for k, v in llm.chay_nhieu("issues", step1_issues.viec(dev)).items()}

    # Hạng của từng danh sách cho từng câu
    H = {}
    for q in dev:
        i, k = q["id"], hoi.get(q["id"], dict.fromkeys(O, ""))
        b = combm25(he_chunk, q["cau_hoi"]) + (combm25(he_chunk, " ; ".join(kn[i])) if kn.get(i) else 0)
        H[i] = {"B": hang(len_dieu(b)),
                "phang": hang(combm25(he_phang, " ; ".join(k[o] for o in O)))}
        for o in O:
            H[i][o] = hang(combm25(he_o[o], k[o])) if k[o] else np.full(len(ten_dieu), 1e9)

    def chay(ds_o: list[str], u: float, b: bool = True) -> dict:
        kq = []
        for q in dev:
            h = H[q["id"]]
            s = (1 / (60 + h["B"]) if b else 0) + u * sum(1 / (60 + h[o]) for o in ds_o)
            kq.append(cham_them(xep({ten_dieu[j]: s[j] for j in np.flatnonzero(s > 1e-8)}), q["nhan"]))
        return trung_binh(kq)

    LUOI_U = [0.1, 0.25, 0.5, 1, 2]
    dong = [{"cau_hinh": "B", "u": 0} | chay([], 0)]
    for u in LUOI_U:
        dong.append({"cau_hinh": "B + the phang", "u": u} | chay(["phang"], u))
        dong.append({"cau_hinh": "B + 5 o", "u": u} | chay(O, u))
    u_tot = max(LUOI_U, key=lambda u: (chay(O, u)["recall@20"], chay(O, u)["mrr"]))
    dong.append({"cau_hinh": "chi 5 o (khong B)", "u": 1} | chay(O, 1, b=False))
    for o in O:
        dong.append({"cau_hinh": f"B + 5 o, bo {o}", "u": u_tot} | chay([x for x in O if x != o], u_tot))
        dong.append({"cau_hinh": f"B + chi {o}", "u": u_tot} | chay([o], u_tot))

    cot = ["precision@1", "recall@5", "recall@10", "recall@20", "recall@50", "mrr"]
    print(f"\n[dev] {len(dev)} câu; u tốt nhất cho 5 ô = {u_tot}")
    print(f"{'cau hinh':28}{'u':>6}" + "".join(f"{c:>13}" for c in cot))
    for d in dong:
        print(f"{d['cau_hinh']:28}{d['u']:>6}" + "".join(f"{d[c]:>13.4f}" for c in cot))
    with (llm.DATA / "elements_dev.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dong[0]))
        w.writeheader()
        w.writerows(dong)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
