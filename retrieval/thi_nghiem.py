"""Chạy thí nghiệm truy xuất trên một bộ đánh giá và xuất bảng so sánh.

  python -m retrieval.thi_nghiem --bo retrieval/eval/bo_mau.jsonl [--cau-hinh retrieval/cau_hinh.yaml] [--chi bm25,bm25_2gram]
                                 [--db thu] [--ra retrieval/eval/ket_qua]

Kết quả ghi vào <ra>/<tên bộ>_<thời điểm>/: tong_hop.md (bảng), chi_tiet.jsonl (từng câu, từng hệ thống),
loi.txt (câu bị loại và lý do), cau_hinh.yaml (bản sao cấu hình đã chạy).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import yaml

from lawdata.kho import db
from lawdata.kho.thoi_gian import hom_nay
from retrieval import bo_danh_gia, chi_so, embedding
from retrieval.bm25 import BM25
from retrieval.kho import TEN_NGAN, Kho, tai_kho
from retrieval.tim import KetHop, tim

GOC = Path(__file__).resolve().parent.parent
TEN_BO = {"vang": "vàng", "tong_hop": "tổng hợp"}


def _doc_cot(cot: str) -> tuple[str, int]:
    ten, k = cot.split("@")
    if ten not in chi_so.TEN_CHI_SO:
        raise ValueError(f"cột {cot!r}: chỉ số phải là {chi_so.TEN_CHI_SO}")
    return ten, int(k)


def dung_he_thong(cau_hinh: dict, kho: Kho, chi: set[str] | None, ghi) -> list[tuple[object, bool]]:
    """Trả [(bộ tìm, có lọc thời gian)]; hệ thống thiếu khóa API hoặc thiếu thành phần bị bỏ qua có báo."""
    co_san: dict[str, object] = {}
    kq = []
    can = set(chi or [])
    if chi:   # thêm thành phần của hệ thống kết hợp được chọn
        for h in cau_hinh["he_thong"]:
            if h["ten"] in chi and h["loai"] == "ket_hop":
                can |= set(h["thanh_phan"])
    for h in cau_hinh["he_thong"]:
        ten, loai = h["ten"], h["loai"]
        if chi and ten not in can:
            continue
        try:
            if loai == "bm25":
                bt = BM25(ten, ngram=h.get("ngram", 1), k1=h.get("k1", 1.2), b=h.get("b", 0.75))
            elif loai == "embedding":
                lop = embedding.NHA_CUNG_CAP[h["nha_cung_cap"]]
                bt = embedding.BoTimEmbedding(ten, lop(h["model"]), chia=h.get("chia", "dieu"),
                                              bo_dem=embedding.BoDem(f"{h['nha_cung_cap']}_{h['model']}"))
            elif loai == "ket_hop":
                thieu = [t for t in h["thanh_phan"] if t not in co_san]
                if thieu:
                    ghi(f"  bỏ qua {ten}: thiếu thành phần {thieu}")
                    continue
                bt = KetHop(ten, [co_san[t] for t in h["thanh_phan"]], cach=h.get("cach", "rrf"),
                            trong_so=h.get("trong_so"), k=h.get("k", 60), sau=h.get("sau", 100))
            else:
                raise ValueError(f"loai không hỗ trợ: {loai}")
            t0 = time.time()
            bt.chuan_bi(kho)
            ghi(f"  chuẩn bị {ten}: {time.time() - t0:.1f} giây")
        except embedding.Loi as e:
            ghi(f"  bỏ qua {ten}: {e}")
            continue
        co_san[ten] = bt
        if not chi or ten in chi:
            kq.append((bt, h.get("loc_thoi_gian", cau_hinh.get("loc_thoi_gian", True))))
    return kq


def chay(cau: list[bo_danh_gia.CauHoi], kho: Kho, he_thong: list[tuple[object, bool]], ks: list[int],
         ngay_mac_dinh) -> list[dict]:
    """Mỗi phần tử: một (hệ thống, câu hỏi) với danh sách trả về và điểm theo Điều / theo phiên bản."""
    n = max(ks)
    mat_na_dem: dict = {}
    dong = []
    for bt, loc in he_thong:
        if hasattr(bt, "ma_hoa_cau_hoi"):
            bt.ma_hoa_cau_hoi([c.cau_hoi for c in cau])
        for c in cau:
            ngay = c.ngay or ngay_mac_dinh
            khoa = ngay if loc else None
            if khoa not in mat_na_dem:
                mat_na_dem[khoa] = kho.mat_na(khoa)
            ds = tim(bt, kho, c.cau_hoi, mat_na_dem[khoa], n=n)
            theo_dieu = chi_so.bo_trung([kho.ds[i].dieu for i in ds])
            theo_pb = [kho.ds[i].ma for i in ds]
            dong.append({
                "he_thong": bt.ten, "id": c.id, "bo": c.bo, "loai": c.loai, "bo_luat": c.bo_luat,
                "dieu": {k: chi_so.cham(theo_dieu, c.dieu_dung, k) for k in ks},
                "phien_ban": {k: chi_so.cham(theo_pb, c.phien_ban_dung, k) for k in ks},
                "tra_ve": [f"{TEN_NGAN[s]} Điều {d}" for s, d in theo_dieu[:10]],
                "nhan": [str(x) for x in c.nhan],
            })
    return dong


def _gia_tri(d: dict, muc: str, ten: str, k: int) -> float:
    return d[muc][k][ten]


def tong_hop(dong: list[dict], cot: list[str], chinh: str, moc: str) -> str:
    cot_ = [_doc_cot(c) for c in cot]
    ten_c, k_c = _doc_cot(chinh)
    ht = list(dict.fromkeys(d["he_thong"] for d in dong))
    nhom: dict[tuple, list[dict]] = defaultdict(list)
    for d in dong:
        nhom[(d["bo"], d["loai"], "tất cả")].append(d)
        for bl in d["bo_luat"]:
            nhom[(d["bo"], d["loai"], bl)].append(d)
    ra = []
    for (bo, loai, bl) in sorted(nhom, key=lambda x: (x[0], x[1], x[2] != "tất cả", x[2])):
        ds = nhom[(bo, loai, bl)]
        so_cau = len({d["id"] for d in ds})
        muc = [("dieu", "")] + ([("phien_ban", "PB ")] if loai == "thoi_diem" else [])
        ra.append(f"\n### Bộ {TEN_BO[bo]} · {'theo thời điểm' if loai == 'thoi_diem' else 'theo nội dung'} · {bl} ({so_cau} câu)\n")
        if loai == "thoi_diem":
            ra.append("Cột không có tiền tố: đúng Điều. Cột PB: đúng cả phiên bản có hiệu lực tại ngày hỏi.\n")
        tieu_de = ["Hệ thống"] + [f"{tien_to}{t}@{k}" for m, tien_to in muc for t, k in cot_]
        ra.append("| " + " | ".join(tieu_de) + " |")
        ra.append("|" + "---|" * len(tieu_de))
        theo_ht = defaultdict(list)
        for d in ds:
            theo_ht[d["he_thong"]].append(d)
        for h in ht:
            hang = [h] + [f"{np.mean([_gia_tri(d, m, t, k) for d in theo_ht[h]]):.3f}" for m, _ in muc for t, k in cot_]
            ra.append("| " + " | ".join(hang) + " |")
        if bl == "tất cả" and moc in theo_ht and len(ht) > 1:
            ra.append(f"\nSo với `{moc}` theo {chinh} (p < 0,05: chênh lệch đáng tin; KTC 95%: khoảng chênh lệch thật):\n")
            ra.append("| Hệ thống | Chênh | KTC 95% | p |")
            ra.append("|---|---|---|---|")
            ma_moc = {d["id"]: _gia_tri(d, "dieu", ten_c, k_c) for d in theo_ht[moc]}
            for h in ht:
                if h == moc:
                    continue
                ids = [d["id"] for d in theo_ht[h]]
                a = [_gia_tri(d, "dieu", ten_c, k_c) for d in theo_ht[h]]
                g = chi_so.ghep_cap(a, [ma_moc[i] for i in ids])
                ra.append(f"| {h} | {g['chenh']:+.3f} | [{g['duoi']:+.3f}; {g['tren']:+.3f}] | {g['p']:.4f} |")
    return "\n".join(ra)


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bo", required=True, help="tệp bộ đánh giá (.jsonl hoặc .csv)")
    ap.add_argument("--cau-hinh", default=str(GOC / "retrieval" / "cau_hinh.yaml"))
    ap.add_argument("--chi", help="chỉ chạy các hệ thống này (ngăn bằng dấu phẩy)")
    ap.add_argument("--ra", default=str(GOC / "retrieval" / "eval" / "ket_qua"))
    db.them_tham_so_db(ap)
    args = ap.parse_args(argv)
    db.ap_tham_so_db(args)
    cau_hinh = yaml.safe_load(Path(args.cau_hinh).read_text(encoding="utf-8"))
    cot = cau_hinh["cot"]
    ks = sorted({_doc_cot(c)[1] for c in cot + [cau_hinh["chi_so_chinh"]]})

    thu_muc = Path(args.ra) / f"{Path(args.bo).stem}_{datetime.now():%Y%m%d-%H%M%S}"
    thu_muc.mkdir(parents=True, exist_ok=True)
    nhat_ky = []

    def ghi(s: str) -> None:
        print(s, flush=True)
        nhat_ky.append(s)

    with db.ket_noi() as conn:
        kho = tai_kho(conn)
    hom = hom_nay()
    ghi(f"Kho: {len(kho)} phiên bản Điều (DB {db.ten_db()}); câu không ghi ngày dùng luật ngày {hom:%d/%m/%Y}")
    cau, loi = bo_danh_gia.kiem_tra(bo_danh_gia.doc_tep(args.bo), kho, hom)
    ghi(f"Bộ đánh giá: {len(cau)} câu hợp lệ, {len(loi)} câu bị loại" + (" (xem loi.txt)" if loi else ""))
    (thu_muc / "loi.txt").write_text("\n".join(loi), encoding="utf-8")
    if not cau:
        return 1
    chi = set(args.chi.split(",")) if args.chi else None
    he_thong = dung_he_thong(cau_hinh, kho, chi, ghi)
    if not he_thong:
        ghi("Không có hệ thống nào chạy được.")
        return 1
    t0 = time.time()
    dong = chay(cau, kho, he_thong, ks, hom)
    ghi(f"Chạy {len(he_thong)} hệ thống × {len(cau)} câu: {time.time() - t0:.1f} giây")
    bang = tong_hop(dong, cot, cau_hinh["chi_so_chinh"], cau_hinh.get("moc_so_sanh", ""))
    print(bang)
    (thu_muc / "tong_hop.md").write_text("\n".join(nhat_ky) + "\n" + bang + "\n", encoding="utf-8")
    with (thu_muc / "chi_tiet.jsonl").open("w", encoding="utf-8") as f:
        for d in dong:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    shutil.copy(args.cau_hinh, thu_muc / "cau_hinh.yaml")
    print(f"\nĐã ghi: {thu_muc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
