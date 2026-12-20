"""Tín hiệu cấp Điều cho việc gộp điểm: mỗi hàm nhận danh sách câu hỏi (như doc_cau_hoi trả về), trả ma trận
(số câu × số Điều), Điều xếp theo dieu() = sorted(mã Điều trong kho). Mỗi hàng đã min-max về [0, 1]; câu không có
câu trả lời LLM đã cất thì cả hàng bằng 0.

  nen       hybrid cấp 5 của câu hỏi: comBM25 cộng thẳng điểm gốc (λ = 0,3) + vn_law, α = 0,2, trên chunk;
            điểm Điều = điểm chunk tốt nhất
  kn_hyb    hybrid (như nền) của văn bản khái niệm pháp lý do LLM viết (query_rewrite/data/viet_lai.json)
  kn_bm     chỉ comBM25 của văn bản khái niệm
  hyde_bm   comBM25 của đoạn HyDE (đoạn giả làm Điều luật, cùng tệp)
  hyde_hyb  hybrid của đoạn HyDE
  chuong    1 nếu Chương của Điều nằm trong danh sách Haiku đoán (chapter_llm/data/chuong_nhanh.json), không thì 0
  ten_bm    comBM25 (λ = 0,3) giữa câu hỏi và riêng tên Điều
  ten_cos   cosine vn_law giữa câu hỏi và riêng tên Điều
  ten_hyb   ALPHA · ten_bm + (1 − ALPHA) · ten_cos
Chỉ đọc câu trả lời LLM đã cất, không gọi LLM. Ma trận nặng cất ở data/<tên>_<băm id câu hỏi>.npy.
danh_gia chấm một ma trận điểm Điều (cùng cách chấm với evaluate.cham, thêm recall@20, @30, @50).
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from experiments.BM25.combm25 import ComBM25
from experiments.evaluate import TOP, doc_chunks, ma_dieu
from experiments.level4_embedding.embedding import ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop, ve_0_1

DATA = Path(__file__).parent / "data"
GOC = Path(__file__).resolve().parent.parent
VIET_LAI = GOC / "query_rewrite" / "data" / "viet_lai.json"
CHUONG_LLM = GOC / "chapter_llm" / "data" / "chuong_nhanh.json"
LAM, MODEL, ALPHA = 0.3, "vn_law", 0.2
TOI_DA_CHUONG = 5
SO_DIEU = re.compile(r"(?i)\b(điều|khoản|điểm)\s+\d+\w*")  # như proposed/step1_issues.py
TEN = ["nen", "kn_hyb", "kn_bm", "hyde_bm", "hyde_hyb", "chuong", "ten_bm", "ten_cos", "ten_hyb"]
COT = ["precision@1", "precision@3", "precision@5", "recall@3", "recall@5", "recall@10", "recall@20", "recall@30",
       "recall@50", "mrr"]


@lru_cache(maxsize=None)
def _kho() -> dict:
    """Chunk, danh sách Điều, chỉ số Điều của từng chunk, comBM25 và vector của chunk và của tên Điều."""
    chunks = doc_chunks()
    dieu = sorted({ma_dieu(c) for c in chunks})
    vi_tri = {m: i for i, m in enumerate(dieu)}
    ten, chuong = {}, {}
    for c in chunks:
        ten.setdefault(ma_dieu(c), c["ten_dieu"])
        chuong.setdefault(ma_dieu(c), c["bo_luat"] + " | " + " > ".join(c["ngu_canh"].split(" > ")[:3]))
    ten_ds = [ten[m] for m in dieu]
    return {
        "chunks": chunks, "dieu": dieu, "vi_tri": vi_tri,
        "cua": np.array([vi_tri[ma_dieu(c)] for c in chunks]),
        "he": ComBM25([c["text_bm25"] for c in chunks]),
        "vec": ma_hoa(MODEL, [c["text"] for c in chunks], "chunks"),
        "he_ten": ComBM25(ten_ds),
        "vec_ten": ma_hoa(MODEL, ten_ds, "ten_dieu"),
        "chuong_dieu": [chuong[m] for m in dieu],
        "ds_chuong": sorted(set(chuong.values())),
    }


def dieu() -> list[str]:
    """Thứ tự cột của mọi ma trận."""
    return _kho()["dieu"]


def _bam(cau: list[dict]) -> str:
    return hashlib.sha1("\n".join(q["id"] for q in cau).encode()).hexdigest()[:12]


def _cat(ten: str, cau: list[dict], tinh) -> np.ndarray:
    """Đọc data/<ten>_<băm>.npy nếu có, không thì tính rồi cất."""
    f = DATA / f"{ten}_{_bam(cau)}.npy"
    if f.exists():
        return np.load(f)
    x = tinh().astype(np.float32)
    DATA.mkdir(exist_ok=True)
    np.save(f, x)
    return x


def _bm25(he: ComBM25, van_ban: list[str]) -> np.ndarray:
    d1, d2 = zip(*(he.hai_diem(v) for v in van_ban))
    return LAM * np.array(d1) + (1 - LAM) * np.array(d2)


def _ve_dieu(diem_chunk: np.ndarray) -> np.ndarray:
    """Điểm chunk -> điểm Điều (chunk tốt nhất), rồi min-max theo câu."""
    k = _kho()
    d = np.full((len(diem_chunk), len(k["dieu"])), -np.inf)
    np.maximum.at(d, (slice(None), k["cua"]), diem_chunk)
    return ve_0_1(d)


def _ba_diem(van_ban: list[str], nhom: str) -> dict[str, np.ndarray]:
    """bm, hyb của một danh sách văn bản trên chunk, đã đưa về Điều."""
    k = _kho()
    bm = _bm25(k["he"], van_ban)
    cos = ma_hoa(MODEL, van_ban, nhom) @ k["vec"].T
    return {"bm": _ve_dieu(ve_0_1(bm)), "hyb": _ve_dieu(ket_hop(bm, cos, ALPHA))}


def nen(cau: list[dict]) -> np.ndarray:
    return _cat("nen", cau, lambda: _ba_diem([q["cau_hoi"] for q in cau], "thuc_te")["hyb"])


@lru_cache(maxsize=None)
def _viet_lai() -> dict[str, dict]:
    """id câu -> câu trả lời LLM (chỉ một đề bài nên lấy id ở trước dấu |)."""
    return {k.split("|")[0]: v for k, v in json.loads(VIET_LAI.read_text(encoding="utf-8")).items()}


def van_ban_viet_lai(cau: list[dict], loai: str) -> list[str]:
    """loai = "kn" (các khái niệm nối bằng " ; ") hoặc "hyde"; câu thiếu -> ""; mọi "Điều N" đã xóa."""
    ra = []
    for q in cau:
        kq = _viet_lai().get(q["id"])
        if not isinstance(kq, dict):
            ra.append("")
        elif loai == "kn":
            ds = kq.get("khai_niem") if isinstance(kq.get("khai_niem"), list) else []
            sach = [re.sub(r"\s+", " ", SO_DIEU.sub(" ", str(x))).strip(" ,.;:-") for x in ds]
            ra.append(" ; ".join(x for x in sach if x))
        else:
            ra.append(re.sub(r"\s+", " ", SO_DIEU.sub(" ", str(kq.get("doan") or ""))).strip())
    return ra


def _viet_lai_dieu(cau: list[dict], loai: str, tin_hieu: str) -> np.ndarray:
    def tinh():
        vb = van_ban_viet_lai(cau, loai)
        co = np.array([bool(v) for v in vb])
        x = _ba_diem([v or q["cau_hoi"] for v, q in zip(vb, cau)], f"qr_{loai}")  # câu thiếu: về 0 dưới đây
        return x[tin_hieu] * co[:, None]
    return _cat(f"{loai}_{tin_hieu}", cau, tinh)


def kn_hyb(cau: list[dict]) -> np.ndarray:
    return _viet_lai_dieu(cau, "kn", "hyb")


def kn_bm(cau: list[dict]) -> np.ndarray:
    return _viet_lai_dieu(cau, "kn", "bm")


def hyde_bm(cau: list[dict]) -> np.ndarray:
    return _viet_lai_dieu(cau, "hyde", "bm")


def hyde_hyb(cau: list[dict]) -> np.ndarray:
    return _viet_lai_dieu(cau, "hyde", "hyb")


def chuong_llm(cau: list[dict]) -> list[list[str]]:
    """Chương Haiku đoán cho từng câu (khóa Chương), bỏ số sai và trùng, tối đa 5, như chapter_llm.lam_sach."""
    ds_chuong = _kho()["ds_chuong"]
    tra = {k.split("|")[0]: v for k, v in json.loads(CHUONG_LLM.read_text(encoding="utf-8")).items()}
    ra = []
    for q in cau:
        kq, mot = tra.get(q["id"]), []
        for x in (kq or {}).get("chuong", []) if isinstance(kq, dict) else []:
            if isinstance(x, bool) or not isinstance(x, (int, float)) or x != int(x) or not 0 <= int(x) < len(ds_chuong):
                continue
            if ds_chuong[int(x)] not in mot:
                mot.append(ds_chuong[int(x)])
        ra.append(mot[:TOI_DA_CHUONG])
    return ra


def chuong(cau: list[dict]) -> np.ndarray:
    cd = np.array(_kho()["chuong_dieu"])
    return np.vstack([np.isin(cd, ds).astype(np.float32) for ds in chuong_llm(cau)])


def _ten_tho(cau: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    """comBM25 và cosine thô giữa câu hỏi và tên Điều."""
    k = _kho()
    bm = _cat("ten_bm_tho", cau, lambda: _bm25(k["he_ten"], [q["cau_hoi"] for q in cau]))
    cos = ma_hoa(MODEL, [q["cau_hoi"] for q in cau], "thuc_te") @ k["vec_ten"].T
    return bm, cos


def ten_bm(cau: list[dict]) -> np.ndarray:
    return ve_0_1(_ten_tho(cau)[0])


def ten_cos(cau: list[dict]) -> np.ndarray:
    return ve_0_1(_ten_tho(cau)[1])


def ten_hyb(cau: list[dict], alpha: float = ALPHA) -> np.ndarray:
    return ket_hop(*_ten_tho(cau), alpha)


def tat_ca(cau: list[dict]) -> dict[str, np.ndarray]:
    """Mọi tín hiệu trong TEN."""
    return {t: globals()[t](cau) for t in TEN}


def danh_gia(diem: np.ndarray, cau: list[dict]) -> dict[str, float]:
    """Trung bình các chỉ số trên TOP Điều đầu của mỗi hàng (hòa điểm: Điều đứng trước trong dieu() trước)."""
    vt = _kho()["vi_tri"]
    top = np.argpartition(-diem, TOP, axis=1)[:, :TOP]
    top = np.take_along_axis(top, np.lexsort((top, -np.take_along_axis(diem, top, 1)), axis=1), 1)
    tong = dict.fromkeys(COT, 0.0)
    for q, t in zip(cau, top):
        hang_cua = {int(j): h + 1 for h, j in enumerate(t)}
        hang = [hang_cua[vt[n]] for n in q["nhan"] if vt[n] in hang_cua]
        for k in (1, 3, 5):
            tong[f"precision@{k}"] += sum(h <= k for h in hang) / k
        for k in (3, 5, 10, 20, 30, 50):
            tong[f"recall@{k}"] += sum(h <= k for h in hang) / len(q["nhan"])
        tong["mrr"] += 1 / min(hang) if hang else 0.0
    return {c: round(v / len(cau), 4) for c, v in tong.items()}
