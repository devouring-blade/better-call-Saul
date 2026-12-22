"""Thí nghiệm 8 - LLM lọc: LLM đọc câu hỏi cùng 50 ứng viên và chọn các Điều cần viện dẫn. Agent chỉ nhận các Điều được
chọn (trung bình 7-8 Điều), nên chỉ số cần nhìn là R@5, R@10 và R@chọn (nhãn nằm trong tập LLM chọn). Đo trên bộ tìm 9 tín hiệu.

  bộ tìm                    trọng số đã chốt, không lọc
  LLM lọc 50 Điều bộ tìm    đối chứng: LLM chọn trong 50 Điều đầu của bộ tìm, không có bảng tra
  đề cử                     LLM chọn trong 35 Điều đầu + 15 Điều bảng tra đề cử (companion.de_cu)
  đề cử + lý do             như trên, dòng của mỗi Điều đề cử ghi thêm cạnh kéo nó ("tòa áp dụng X thì 64% áp dụng kèm")
Ba cách LLM đều đưa đúng 50 ứng viên, cùng lời nhắc; Điều LLM chọn xếp lên đầu, phần còn lại của bộ tìm theo sau.
Câu trả lời của LLM thay đổi giữa các lần gọi, nên mỗi cách gọi LAN lần (cất ở data/<file>.json, data/<file>_2.json ...);
điểm của một câu là trung bình các lần. Khoảng tin cậy 95% của chênh lệch: bootstrap ghép cặp trên các câu hỏi.

Mặc định chỉ đọc phần đã cất. `--goi` gọi LLM cho phần còn thiếu (tốn tiền, in ước tính trước).
"""
import sys

import numpy as np

from retrieval import companion, evaluate, filter, pipeline
from retrieval.experiments import common
from retrieval.experiments.extra_signals import W9
from retrieval.index.chunk import DATA

LAN = 3
CACH = [("LLM lọc 50 Điều bộ tìm", "loc_50"), ("đề cử", "loc"), ("đề cử + lý do", "loc_ly_do")]   # (tên, file cất)
SO_SANH = [("đề cử", "LLM lọc 50 Điều bộ tìm"), ("đề cử + lý do", "LLM lọc 50 Điều bộ tìm"), ("đề cử + lý do", "đề cử")]
CHI_SO = ["MRR", "R@5", "R@10", "R@20", "R@chọn"]


def file_lan(goc: str, lan: int) -> str:
    return goc if lan == 1 else f"{goc}_{lan}"


def ung_vien(q: dict, ts, tin_hieu) -> tuple[list[str], dict[str, tuple[list[str], dict | None]]]:
    """Một câu -> (50 Điều của bộ tìm, {file cất: (50 ứng viên đưa LLM, lý do đề cử hoặc None)})."""
    tim = ts.xep_hang(tin_hieu[q["id"]], W9)
    de_cu = companion.de_cu(tim)
    ly_do = {x["ma"]: x["ly_do"] for x in de_cu if x["nguon"] == "di_kem"}
    cac_ma = [x["ma"] for x in de_cu]
    bo_tim = [m for m, _ in tim]
    return bo_tim, {"loc_50": (bo_tim, None), "loc": (cac_ma, None), "loc_ly_do": (cac_ma, ly_do)}


def goi_llm(cau: list[dict], ds: dict) -> None:
    """Gọi LLM cho mọi (cách, lần) còn thiếu câu trả lời."""
    dieu = pipeline.dieu_hien_hanh()
    for _, goc in CACH:
        de = {q["id"]: filter.de_bai(q["cau_hoi"], ds[q["id"]][1][goc][0], dieu, ds[q["id"]][1][goc][1]) for q in cau}
        for lan in range(1, LAN + 1):
            filter.loc_ca_bo(file_lan(goc, lan), de, goi=True)


def khoang_tin_cay(a: np.ndarray, b: np.ndarray, lan: int = 5000) -> str:
    """Trung bình của b - a và khoảng tin cậy 95% (bootstrap ghép cặp trên các câu)."""
    rng = np.random.default_rng(0)
    hieu = b - a
    mau = hieu[rng.integers(0, len(hieu), (lan, len(hieu)))].mean(1)
    thap, cao = np.percentile(mau, [2.5, 97.5])
    dau = "*" if thap > 0 or cao < 0 else " "
    return f"{hieu.mean():+.4f} [{thap:+.4f}; {cao:+.4f}]{dau}"


def main(goi: bool = False) -> None:
    ts, tin_hieu, cau = common.bo_tim(), common.tin_hieu(), common.cau_hoi()
    ds = {q["id"]: ung_vien(q, ts, tin_hieu) for q in cau}
    if goi:
        goi_llm(cau, ds)
    tra_loi = {}                                                     # {tên cách: [câu trả lời lần 1, lần 2 ...]}
    for ten, goc in CACH:
        cac_lan = [file_lan(goc, lan) for lan in range(1, LAN + 1)]
        id_cau = {q["id"]: "" for q in cau}
        tra_loi[ten] = [filter.loc_ca_bo(f, id_cau) for f in cac_lan if (DATA / f"{f}.json").exists()]
    tra_loi = {ten: x for ten, x in tra_loi.items() if x}
    file_cua = dict(CACH)

    def diem_cau(q: dict, nhan: list[str], bo_tim: list[str], uv: dict) -> dict[str, list[dict]]:
        """{tên cách: [điểm từng lần]} của một câu."""
        ket = {"bộ tìm": [evaluate.cham(bo_tim, nhan) | {"R@chọn": float("nan"), "số chọn": float("nan")}]}
        for ten, cac_lan in tra_loi.items():
            danh_sach = uv[file_cua[ten]][0]
            ket[ten] = []
            for tl in cac_lan:
                chon = filter.duoc_chon(danh_sach, tl.get(q["id"]))
                xep = chon + [m for m in bo_tim if m not in chon]
                ket[ten].append(evaluate.cham(xep, nhan) | {"R@chọn": sum(n in chon for n in nhan) / len(nhan),
                                                            "số chọn": len(chon)})
        return ket

    cac_bang, ghi_chu = {}, [f"Số lần gọi LLM đã có: { {t: len(x) for t, x in tra_loi.items()} }"]
    for tap, nhan_cua in (("Cả bộ câu hỏi", None), ("Tập câu Điều đi kèm (chỉ chấm Điều chung)", common.dieu_chung())):
        tung_cau = {}                                                # {tên cách: {chỉ số: [điểm từng câu, trung bình các lần]}}
        tung_lan = {}                                                # {tên cách: [R@10 của từng lần]}
        for q in cau:
            if nhan_cua is not None and q["id"] not in nhan_cua:
                continue
            nhan = q["nhan"] if nhan_cua is None else nhan_cua[q["id"]]
            bo_tim, uv = ds[q["id"]]
            for ten, cac_lan in diem_cau(q, nhan, bo_tim, uv).items():
                for c in CHI_SO + ["số chọn"]:
                    tung_cau.setdefault(ten, {}).setdefault(c, []).append(np.mean([x[c] for x in cac_lan]))
                tung_lan.setdefault(ten, []).append([x["R@10"] for x in cac_lan])
        mang = {ten: {c: np.array(v) for c, v in cs.items()} for ten, cs in tung_cau.items()}
        cac_bang[tap] = {ten: {c: round(float(v.mean()), 4) for c, v in cs.items()} for ten, cs in mang.items()}
        chenh = {f"{b} - {a}": {c: khoang_tin_cay(mang[a][c], mang[b][c]) for c in CHI_SO}
                 for b, a in SO_SANH if a in mang and b in mang}
        if chenh:
            cac_bang[f"{tap}: chênh lệch [KTC 95%], * = khoảng không chứa 0"] = chenh
        r10 = {ten: np.array(x).mean(0).round(4).tolist() for ten, x in tung_lan.items() if ten != "bộ tìm"}
        ghi_chu.append(f"{tap}, R@10 từng lần gọi: {r10}")
    common.bao_cao("llm_filter", cac_bang, ghi_chu="\n".join(ghi_chu))


if __name__ == "__main__":
    main(goi="--goi" in sys.argv)
