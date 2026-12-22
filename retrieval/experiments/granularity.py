"""Thí nghiệm 9 - nội dung chỉ mục: khoản và điểm có làm loãng thông tin của Điều khi tìm không.

Giả thiết cần kiểm: chỉ lập chỉ mục phần "Điều" (tên, phần mở đầu), bỏ khoản và điểm, thì tìm chính xác hơn.
Mỗi phương án lập lại chỉ mục với mỗi Điều một văn bản, rồi tìm bằng bộ tìm 9 tín hiệu:

  hiện tại            chunk gom khoản tới 300 âm tiết, có cả điểm (chunk.TAU)
  cả Điều             một văn bản, đủ khoản và điểm
  bỏ điểm             tên Điều + phần mở đầu + câu của từng khoản, không có điểm
  bỏ khoản và điểm    tên Điều + phần mở đầu
  chỉ tên Điều
Đo ở bốn mức: comBM25, embedding vn_law, gộp chữ và nghĩa, đủ 9 tín hiệu với trọng số đã chốt.
Cột cuối: chênh lệch R@10 so với "hiện tại" và khoảng tin cậy 95% (bootstrap ghép cặp trên các câu hỏi).

Vector của các chỉ mục thử cất ở data/emb_granularity.npz (mã hóa lần đầu bằng CPU mất khoảng một giờ). Không gọi LLM.
"""
import copy
import unicodedata

import numpy as np

from retrieval import evaluate
from retrieval.experiments import common
from retrieval.experiments.extra_signals import DEK21, W9
from retrieval.index.chunk import DATA, TEN_BO, _ten_cap, doc_cay, doc_dieu, ma
from retrieval.search.bm25 import ComBM25
from retrieval.search.embedding import VN_LAW

HIEN_TAI = "hiện tại: chunk gom khoản, có điểm"
PHUONG_AN = {"day_du": "cả Điều một văn bản, đủ khoản và điểm", "bo_diem": "tên Điều + khoản, bỏ điểm",
             "ten_mo_dau": "tên Điều + phần mở đầu, bỏ khoản và điểm", "chi_ten": "chỉ tên Điều"}
MUC = {"comBM25": {"q_bm25": 1}, "embedding vn_law": {"q_vn_law": 1},
       "comBM25 + hai embedding": {"q_bm25": 1, "q_vn_law": 1, "q_dek21": 1}, "đủ 9 tín hiệu, trọng số đã chốt": W9}
CAT = DATA / "emb_granularity.npz"


def van_ban(d: dict, kieu: str) -> str:
    """Phần chữ của Điều d được đưa vào chỉ mục theo từng phương án."""
    mo_dau, khoan, _ = doc_cay(d)
    if kieu == "day_du":
        than = mo_dau + [dong for _, cac_dong in khoan for dong in cac_dong]
    elif kieu == "bo_diem":
        than = mo_dau + [k["noi_dung"] for k in d["khoan"]]
    elif kieu == "ten_mo_dau":
        than = mo_dau
    else:
        than = []
    return "\n".join(x for x in [d["tieu_de"] or "", *than] if x)


def bo_tim(kieu: str, da_cat: dict[str, np.ndarray]):
    """Bản sao của bộ tìm với chỉ mục mỗi Điều một văn bản theo phương án `kieu`."""
    ts = common.bo_tim()
    dieu = {ma(d): d for d in doc_dieu()}
    cho_bm25, cho_emb = [], []
    for m in ts.ten_dieu:
        d = dieu[m]
        chu, ten_bo = van_ban(d, kieu), TEN_BO[d["bo_luat"]]
        ngu_canh = " > ".join(x for x in [ten_bo] + [_ten_cap(d.get(cap)) for cap in ("phan", "chuong", "muc")] if x)
        cho_bm25.append(unicodedata.normalize("NFC", f"{ten_bo} điều {d['so_dieu']} {chu}").lower().replace("\n", " "))
        cho_emb.append(f"{ngu_canh}\n{chu}")
    moi = copy.copy(ts)
    moi.bm = ComBM25(cho_bm25)
    moi.cua_dieu = np.arange(len(ts.ten_dieu))          # mỗi Điều đúng một văn bản
    for ten, model in (("vn_law", VN_LAW), ("dek21", DEK21)):
        khoa = f"{kieu}_{ten}"
        if khoa not in da_cat:
            print(f"  mã hóa '{PHUONG_AN[kieu]}' bằng {ten} ...", flush=True)
            da_cat[khoa] = model.chay(cho_emb)
            np.savez(CAT, **da_cat)
    moi.vec, moi.vec_dek21 = da_cat[f"{kieu}_vn_law"], da_cat[f"{kieu}_dek21"]
    return moi


def main() -> None:
    ts, cau = common.bo_tim(), common.cau_hoi()
    kn, doan = common.khai_niem_va_doan()
    da_cat = dict(np.load(CAT)) if CAT.exists() else {}
    tin_hieu = {HIEN_TAI: common.tin_hieu()}
    for kieu, ten in PHUONG_AN.items():
        moi = bo_tim(kieu, da_cat)
        tin_hieu[ten] = {q["id"]: moi.tin_hieu(q["cau_hoi"], kn.get(q["id"]), doan.get(q["id"], "")) for q in cau}

    rng = np.random.default_rng(0)
    cac_bang = {}
    for muc, w in MUC.items():
        diem = {ten: [evaluate.cham(common.ma(ts.gop(th[q["id"]], w)), q["nhan"], (5, 10, 20, 50)) for q in cau]
                for ten, th in tin_hieu.items()}
        bang = evaluate.trung_binh(diem)
        goc = np.array([x["R@10"] for x in diem[HIEN_TAI]])
        for ten, ds in diem.items():
            chenh = np.array([x["R@10"] for x in ds]) - goc
            mau = rng.integers(0, len(chenh), (2000, len(chenh)))
            thap, cao = np.percentile(chenh[mau].mean(axis=1), [2.5, 97.5])
            bang[ten]["R@10 so với hiện tại"] = "" if ten == HIEN_TAI else f"{chenh.mean():+.3f} [{thap:+.3f}, {cao:+.3f}]"
        cac_bang[muc] = bang
    common.bao_cao("granularity", cac_bang,
                   "Bỏ điểm, bỏ khoản hay chỉ giữ tên Điều đều kém chỉ mục hiện tại; cắt chunk hay để cả Điều thì như nhau.")


if __name__ == "__main__":
    main()
