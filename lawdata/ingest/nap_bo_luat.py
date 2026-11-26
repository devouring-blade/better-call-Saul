"""Pipeline A: nạp bộ luật gốc (đặc tả mục 4).

  python -m lawdata.ingest.nap_bo_luat --so-hieu 100/2015/QH13 --xem-truoc   # chỉ in ra, không ghi
  python -m lawdata.ingest.nap_bo_luat --so-hieu 100/2015/QH13
  python -m lawdata.ingest.nap_bo_luat --tat-ca
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date

from lawdata import config, db
from lawdata.parsing.cay_dieu import (RE_CHUONG, RE_PHAN, DieuNguCanh, kiem_tra_thu_tu,
                       phan_tich_van_ban, tuan_tu_hoa)
from lawdata.parsing.chuan_hoa import tinh_hash
from lawdata.parsing.doc_file import doc_dong
from lawdata.thoi_gian import hom_nay, trang_thai_tai

RE_KET_THUC = re.compile(r"^(?:Bộ luật|Luật) này đã được Quốc hội|^CHỦ TỊCH QUỐC HỘI")


class LoiPipelineA(Exception):
    pass


def cat_than(dong: list[str]) -> tuple[int, int]:
    """Bỏ phần trước dòng Phần/Chương đầu tiên và phần từ dòng kết thúc trở đi."""
    bd = next((i for i, s in enumerate(dong) if RE_PHAN.match(s) or RE_CHUONG.match(s)), None)
    if bd is None:
        raise LoiPipelineA("Không tìm thấy dòng Phần/Chương đầu tiên")
    kt = next((i for i in range(bd, len(dong)) if RE_KET_THUC.match(dong[i])), len(dong))
    return bd, kt


def kiem_tra(ds: list[DieuNguCanh]) -> list[str]:
    loi = []
    so = [x.dieu.so for x in ds]
    mong_doi = [str(i) for i in range(1, len(so) + 1)]
    if so != mong_doi:
        thieu = sorted(set(mong_doi) - set(so), key=int)
        trung = sorted({s for s in so if so.count(s) > 1})
        la = [s for s in so if not s.isdigit()]
        loi.append(f"A01_SO_DIEU_KHONG_LIEN_TUC: thiếu {thieu[:20]}, trùng {trung[:20]}, có hậu tố {la[:20]}")
    for x in ds:
        if not tuan_tu_hoa(x.dieu).strip():
            loi.append(f"A02_DIEU_RONG: Điều {x.dieu.so} (dòng {x.dong + 1})")
        for m in kiem_tra_thu_tu(x.dieu):
            loi.append(f"A03_THU_TU_KHOAN_DIEM: Điều {x.dieu.so} (dòng {x.dong + 1}): {m}")
    return loi


def chuan_bi(so_hieu: str):
    """Đọc + tách + kiểm tra. Trả (cấu hình, đường dẫn, danh sách dòng, danh sách Điều)."""
    cfg = config.tim("bo_luat", so_hieu)
    path = config.duong_dan(cfg["file"])
    dong = doc_dong(path)
    bd, kt = cat_than(dong)
    ds = phan_tich_van_ban(dong[bd:kt], bd)
    loi = kiem_tra(ds)
    if loi:
        raise LoiPipelineA("\n".join(loi))
    return cfg, path, dong, ds


def ghi(cfg: dict, path, dong: list[str], ds: list[DieuNguCanh]) -> int:
    so_hieu = cfg["so_hieu"]
    hl: date = cfg["ngay_hieu_luc"]
    lenh_goc = {"so_hieu": so_hieu, "vi_tri": "", "loai_lenh": "ban_goc", "trich_doan": "",
                "ngay_hieu_luc": hl.isoformat()}
    tt = trang_thai_tai(hl, None, None, hom_nay())
    with db.giao_dich() as conn:
        if conn.execute("SELECT 1 FROM bo_luat WHERE so_hieu=%s", (so_hieu,)).fetchone():
            raise LoiPipelineA(f"A04_DA_NAP: {so_hieu} đã có trong bo_luat")
        conn.execute(
            "INSERT INTO bo_luat (so_hieu, ten, ten_ngan, ngay_ban_hanh, ngay_hieu_luc, toan_van, file_goc)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (so_hieu, cfg["ten"], cfg["ten_ngan"], cfg["ngay_ban_hanh"], hl, "\n".join(dong), path.read_bytes()))
        with conn.cursor() as cur:
            hang_dieu, hang_sk = [], []
            for x in ds:
                nd = tuan_tu_hoa(x.dieu)
                h = tinh_hash(so_hieu, x.dieu.so, "goc", hl, nd)
                hang_dieu.append((h, so_hieu, x.dieu.so, x.dieu.tieu_de, x.phan, x.chuong, x.muc, nd,
                                  "goc", hl, None, tt, db.Jsonb([lenh_goc]), "he_thong"))
                hang_sk.append(("them_phien_ban", "dieu_luat", h))
            cur.executemany(
                "INSERT INTO dieu_luat (hash, so_hieu, so_dieu, tieu_de, phan, chuong, muc, noi_dung,"
                " loai, valid_from, valid_to, trang_thai, nguon_thay_doi, nguoi_duyet, ngay_duyet)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, now())", hang_dieu)
            cur.executemany("INSERT INTO su_kien (loai, bang, hash) VALUES (%s,%s,%s)", hang_sk)
    return len(ds)


def in_xem_truoc(cfg, ds: list[DieuNguCanh], so_mau: int = 3) -> None:
    print(f"{cfg['so_hieu']} - {cfg['ten']}: tách được {len(ds)} Điều, hiệu lực từ {cfg['ngay_hieu_luc']}")
    print(f"  Số Phần: {len({x.phan for x in ds})}, số Chương: {len({x.chuong for x in ds})}, "
          f"số Mục: {len({x.muc for x in ds if x.muc})}")
    for x in ds[:so_mau]:
        print("\n" + "-" * 70)
        print(f"Điều {x.dieu.so}. {x.dieu.tieu_de}")
        print(f"  [{x.phan} / {x.chuong}{' / ' + x.muc if x.muc else ''}]  (dòng {x.dong + 1} trong file)")
        print(f"  {len(x.dieu.khoan)} khoản, {sum(len(k.diem) for k in x.dieu.khoan)} điểm")
        print("  noi_dung (sẽ lưu):")
        for s in tuan_tu_hoa(x.dieu).split("\n"):
            print("    | " + s)
    print("-" * 70)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.ingest.nap_bo_luat", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--so-hieu")
    g.add_argument("--tat-ca", action="store_true")
    p.add_argument("--xem-truoc", action="store_true", help="chỉ tách và in ra, không ghi DB")
    p.add_argument("--so-mau", type=int, default=3, help="số Điều in mẫu khi xem trước")
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    ds_so_hieu = [b["so_hieu"] for b in config.doc_nguon()["bo_luat"]] if a.tat_ca else [a.so_hieu]
    ma_loi = 0
    for sh in ds_so_hieu:
        try:
            cfg, path, dong, ds = chuan_bi(sh)
            if a.xem_truoc:
                in_xem_truoc(cfg, ds, a.so_mau)
                print("(Xem trước: chưa ghi gì vào DB.)")
            else:
                n = ghi(cfg, path, dong, ds)
                print(f"[{db.ten_db()}] {sh}: đã nạp {n} Điều vào dieu_luat "
                      f"(loai=goc, valid_from={cfg['ngay_hieu_luc']}).")
        except (LoiPipelineA, KeyError, FileNotFoundError) as e:
            print(f"LỖI {sh}:\n{e}")
            ma_loi = 1
    return ma_loi


if __name__ == "__main__":
    raise SystemExit(main())
