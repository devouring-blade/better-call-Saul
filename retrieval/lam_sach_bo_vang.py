"""Làm sạch bộ vàng (hỏi–đáp thật) thành bộ đánh giá dùng cho thí nghiệm. Tất định: cùng file vào -> cùng file ra.

  python -m retrieval.lam_sach_bo_vang [--vao data_raw/hoi_dap/HoiDap_PhapLuat_TongHop.csv] [--ra retrieval/eval/bo_vang.csv] [--db thu]

File vào là bảng agent trích (id, cau_hoi, nhan, ngay, loai, tra_loi, nguon); cuối bảng có hai danh sách ghi chú
"CÂU BỊ BỎ" và "CẦN XEM LẠI" của agent. File vào giữ nguyên làm bản gốc; mọi thay đổi nằm trong các quy tắc dưới.

Quy tắc (theo thứ tự):
  Q1  Chỉ lấy dòng có id dạng v0001; dòng ghi chú cuối bảng bỏ qua (nhưng đọc để lấy cặp câu trùng).
  Q2  Sửa nhãn sai đã kiểm tay (SUA_NHAN).
  Q3  Bỏ câu hỏi chỉ là đề mục: ngắn hơn 60 ký tự và không có dấu "?".
  Q4  Bỏ câu trùng: trùng nguyên văn (bỏ dấu câu, chữ hoa) hoặc agent ghi "Trùng nội dung câu hỏi với câu N";
      giữ câu có id nhỏ hơn.
  Q5  Bỏ câu có hơn NHAN_TOI_DA Điều (bài phân tích dài, không phải câu hỏi tra cứu).
  Q6  Bỏ câu mà kiểm tra với kho báo lỗi (nhãn không có trong kho, Điều không hiệu lực tại ngày của câu;
      câu không ghi ngày được hiểu là hỏi theo luật hiện hành).
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

from lawdata.kho import db
from lawdata.kho.thoi_gian import hom_nay
from retrieval import bo_danh_gia as B
from retrieval.kho import tai_kho

GOC = Path(__file__).resolve().parent.parent
VAO = GOC / "data_raw" / "hoi_dap" / "HoiDap_PhapLuat_TongHop.csv"
RA = GOC / "retrieval" / "eval" / "bo_vang.csv"
COT = ["id", "cau_hoi", "nhan", "ngay", "loai", "tra_loi", "nguon"]
NHAN_TOI_DA = 10

# id: (nhãn cũ, nhãn mới, lý do) — mỗi dòng đã đối chiếu với câu trả lời
SUA_NHAN = {
    "v0690": ("BLHS Điều 256", "BLHS Điều 256a", "câu trả lời nói Điều 256a (tội sử dụng trái phép chất ma túy)"),
    "v1074": ("BLHS Điều 256", "BLHS Điều 256a", "câu trả lời nói Điều 256a (tội sử dụng trái phép chất ma túy)"),
    "v1075": ("BLHS Điều 256", "BLHS Điều 256a", "câu trả lời nói Điều 256a (tội sử dụng trái phép chất ma túy)"),
}

RE_ID = re.compile(r"v\d+")


def _chuan(s: str) -> str:
    return re.sub(r"\W+", " ", s.lower()).strip()


def doc_vao(p: Path) -> tuple[list[dict], list[str]]:
    with p.open(encoding="utf-8-sig", newline="") as f:
        tho = list(csv.reader(f))
    dau = tho[0]
    cau, ghi_chu = [], []
    for r in tho[1:]:
        if r and RE_ID.fullmatch(r[0].strip()):
            cau.append({k: (v or "").strip() for k, v in zip(dau, r)})
        elif r:
            ghi_chu.append(",".join(r))
    return cau, ghi_chu


def cap_trung_theo_ghi_chu(ghi_chu: list[str]) -> list[tuple[str, str]]:
    cap = []
    for x in ghi_chu:
        m = re.match(r"\s*(\d+)\s*–", x)
        if not m:
            continue
        for n in re.findall(r"Trùng nội dung câu hỏi với câu (\d+)", x):
            cap.append((f"v{int(m[1]):04d}", f"v{int(n):04d}"))
    return cap


def lam_sach(cau: list[dict], ghi_chu: list[str], kho, ngay_mac_dinh) -> tuple[list[dict], list[tuple[str, str, str]]]:
    """Trả (các dòng giữ lại, nhật ký [(id, quy tắc, lý do)])."""
    nk: list[tuple[str, str, str]] = []
    # Q2
    for r in cau:
        if r["id"] in SUA_NHAN:
            cu, moi, ly_do = SUA_NHAN[r["id"]]
            ds = B._ds(r["nhan"])
            if cu not in ds:
                raise ValueError(f"{r['id']}: không thấy nhãn {cu!r} để sửa — file vào đã đổi, kiểm tra lại SUA_NHAN")
            r["nhan"] = "; ".join(moi if x == cu else x for x in ds)
            nk.append((r["id"], "Q2 sửa nhãn", f"{cu} -> {moi}: {ly_do}"))
    giu = []
    # Q3
    for r in cau:
        if len(r["cau_hoi"]) < 60 and "?" not in r["cau_hoi"]:
            nk.append((r["id"], "Q3 đề mục", repr(r["cau_hoi"])))
        else:
            giu.append(r)
    # Q4
    con = {r["id"] for r in giu}
    bo_trung: dict[str, str] = {}
    dau_tien: dict[str, str] = {}
    for r in sorted(giu, key=lambda r: r["id"]):
        k = _chuan(r["cau_hoi"])
        if k in dau_tien:
            bo_trung[r["id"]] = dau_tien[k]
        else:
            dau_tien[k] = r["id"]
    for a, b in cap_trung_theo_ghi_chu(ghi_chu):
        if a in con and b in con:
            nho, lon = sorted((a, b))
            bo_trung.setdefault(lon, nho)
    for i, g in sorted(bo_trung.items()):
        nk.append((i, "Q4 trùng", f"trùng câu {g}"))
    giu = [r for r in giu if r["id"] not in bo_trung]
    # Q5
    giu2 = []
    for r in giu:
        so = len({B.doc_nhan(x).dieu for x in B._ds(r["nhan"])})
        if so > NHAN_TOI_DA:
            nk.append((r["id"], "Q5 quá nhiều nhãn", f"{so} Điều"))
        else:
            giu2.append(r)
    # Q6
    _, loi = B.kiem_tra(giu2, kho, ngay_mac_dinh)
    loi_theo_id = {}
    for l in loi:
        i, _, ly_do = l.partition(": ")
        loi_theo_id[i] = ly_do
    for i, ly_do in sorted(loi_theo_id.items()):
        nk.append((i, "Q6 không khớp kho", ly_do))
    return [r for r in giu2 if r["id"] not in loi_theo_id], nk


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vao", default=str(VAO))
    ap.add_argument("--ra", default=str(RA))
    db.them_tham_so_db(ap)
    args = ap.parse_args(argv)
    db.ap_tham_so_db(args)
    cau, ghi_chu = doc_vao(Path(args.vao))
    with db.ket_noi() as conn:
        kho = tai_kho(conn)
    ngay = hom_nay()
    giu, nk = lam_sach(cau, ghi_chu, kho, ngay)
    Path(args.ra).parent.mkdir(parents=True, exist_ok=True)
    with open(args.ra, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COT, quoting=csv.QUOTE_ALL, extrasaction="ignore")
        w.writeheader()
        w.writerows(giu)
    print(f"Vào: {len(cau)} câu (+{len(ghi_chu)} dòng ghi chú của agent). Câu không ghi ngày hiểu theo luật ngày {ngay:%d/%m/%Y}.")
    for (q, so) in sorted(Counter(q for _, q, _ in nk).items()):
        print(f"  {q}: {so}")
    for i, q, ly_do in nk:
        print(f"    {i} | {q} | {ly_do}")
    print(f"Ra: {len(giu)} câu -> {args.ra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
