"""Pipeline A: nạp bộ luật gốc (đặc tả mục 4).

  python -m lawdata.nap.bo_luat --so-hieu 100/2015/QH13 --xem-truoc   # chỉ in ra, không ghi
  python -m lawdata.nap.bo_luat --so-hieu 100/2015/QH13
  python -m lawdata.nap.bo_luat --tat-ca
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date

from lawdata.kho import config, db
from lawdata.nap.llm_doc import hieu_luc_bo_luat
from lawdata.doc.cay_dieu import (RE_CHUONG, RE_PHAN, DieuNguCanh, kiem_tra_thu_tu,
                       phan_tich_van_ban, tuan_tu_hoa)
from lawdata.doc.chuan_hoa import tinh_hash
from lawdata.doc.doc_file import doc_dong
from lawdata.doc import vi_tri as VT
from lawdata.doc.hieu_luc import CO_NGAY, HL_RIENG, doc_ngay_ban_hanh
from lawdata.doc.ten_bo_luat import ngay_hieu_luc
from lawdata.kho.thoi_gian import hom_nay, trang_thai_tai

RE_HET_HIEU_LUC = re.compile(r"hết hiệu lực|đến hết ngày")
RE_KET_THUC = re.compile(r"^(?:Bộ luật|Luật) này (?:đã )?được Quốc hội|^CHỦ TỊCH QUỐC HỘI")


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


def doc_ngay_hieu_luc(dong: list[str]) -> date:
    ngay = ngay_hieu_luc(dong)
    if ngay:
        return ngay
    raise LoiPipelineA("A06_NGAY_HIEU_LUC: không đọc được ngày hiệu lực trong văn bản")


def doc_ngay_rieng(dong: list[str]) -> tuple[dict[str, date], list[str]]:
    """Câu "Quy định tại Điều 99 của Bộ luật này có hiệu lực thi hành từ ngày ..." -> {"99": ngày}.
    Ngày riêng cho một phần của Điều thì không áp, trả câu đó để người nạp xem."""
    ngay, chua_ap = {}, []
    for s in dong[-60:]:
        if not CO_NGAY.search(s) or RE_HET_HIEU_LUC.search(s):
            continue
        if ngay_hieu_luc([s]):
            if "sau đây" in s:
                chua_ap.append(s)
            continue
        m = HL_RIENG.match(re.sub(r"^(?:\d+\.|[a-zđ]\)) ", "", s))
        try:
            ds = VT.phan_tich(m.group("vt")) if m else []
        except VT.LoiViTri:
            ds = []
        if ds and all(x.get("so_dieu") and not x.get("khoan") and not x.get("diem") for x in ds):
            ngay |= {x["so_dieu"]: date(int(m.group("y")), int(m.group("m")), int(m.group("d"))) for x in ds}
        else:
            chua_ap.append(s)
    return ngay, chua_ap


def bo_luat_bi_thay(so_hieu: str, ten: str, dong: list[str]) -> dict | None:
    """Bộ luật mới thay bộ luật cùng tên gần nhất: số hiệu cũ và câu cho nó hết hiệu lực. Bộ luật ban đầu -> None."""
    nam = lambda sh: int(sh.split("/")[1])  # noqa: E731
    cu = [sh for sh, (t, _) in config.bo_luat().items() if t == ten and nam(sh) < nam(so_hieu)]
    if not cu:
        return None
    cu = max(cu, key=nam)
    cau = next((s for s in reversed(dong) if cu in s and "hết hiệu lực" in s), None)
    if not cau:
        raise LoiPipelineA(f"A07_KHONG_THAY_CAU_THAY_THE: văn bản không có câu cho {cu} ({ten} cũ) hết hiệu lực")
    return {"so_hieu": cu, "cau": cau}


def khep_bo_luat_cu(conn, so_hieu: str, cu: dict, ngay: date) -> int:
    """Mọi Điều đang mở của bộ luật cũ hết hiệu lực từ ngày bộ luật mới có hiệu lực."""
    cho = conn.execute("SELECT count(*) AS n FROM de_xuat WHERE so_hieu=%s AND trang_thai='cho_duyet'",
                       (cu["so_hieu"],)).fetchone()["n"]
    chua = [r["so_hieu"] for r in conn.execute("SELECT so_hieu FROM van_ban_sua_doi WHERE trang_thai_xu_ly<>'da_xu_ly'"
                                               " AND %s = ANY(tac_dong_den)", (cu["so_hieu"],)).fetchall()]
    if cho or chua:
        raise LoiPipelineA(f"A08_BO_LUAT_CU_CHUA_XONG: {cu['so_hieu']} còn {cho} đề xuất chờ duyệt, "
                           f"văn bản chưa xử lý xong: {chua}")
    lenh = {"so_hieu": so_hieu, "vi_tri": "", "loai_lenh": "thay_bo_luat", "trich_doan": cu["cau"],
            "ngay_hieu_luc": ngay.isoformat()}
    ds = conn.execute("UPDATE dieu_luat SET valid_to = greatest(valid_from, %s::date), lenh_ket_thuc=%s WHERE so_hieu=%s"
                      " AND valid_to IS NULL RETURNING hash, valid_from, valid_to",
                      (ngay, db.Jsonb(lenh), cu["so_hieu"])).fetchall()
    for r in ds:
        conn.execute("UPDATE dieu_luat SET trang_thai=%s WHERE hash=%s",
                     (trang_thai_tai(r["valid_from"], r["valid_to"], lenh, hom_nay()), r["hash"]))
        conn.execute("INSERT INTO su_kien (loai, bang, hash) VALUES ('doi_hieu_luc', 'dieu_luat', %s)", (r["hash"],))
    return len(ds)


def chuan_bi(so_hieu: str):
    """Đọc + tách + kiểm tra. Trả (thông tin văn bản, đường dẫn, danh sách dòng, danh sách Điều)."""
    cfg = config.tim("bo_luat", so_hieu)
    path = config.duong_dan(cfg["file"])
    dong = doc_dong(path)
    bd, kt = cat_than(dong)
    ds = phan_tich_van_ban(dong[bd:kt], bd)
    loi = kiem_tra(ds)
    if loi:
        raise LoiPipelineA("\n".join(loi))
    ngay_rieng, ngay_khac = doc_ngay_rieng(dong)
    llm = hieu_luc_bo_luat(so_hieu, dong)
    if llm:
        ngay_rieng, ngay_khac = {**ngay_rieng, **llm["rieng"]}, llm["chua_ap"] or ngay_khac * (not llm["rieng"])
    cfg = {**cfg, "ngay_ban_hanh": doc_ngay_ban_hanh(dong), "ngay_hieu_luc": doc_ngay_hieu_luc(dong),
           "thay": bo_luat_bi_thay(so_hieu, cfg["ten"], dong),
           "ngay_rieng": ngay_rieng, "ngay_khac": ngay_khac}
    return cfg, path, dong, ds


def ghi(cfg: dict, path, dong: list[str], ds: list[DieuNguCanh]) -> int:
    so_hieu = cfg["so_hieu"]
    hl: date = cfg["ngay_hieu_luc"]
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
                tu = cfg["ngay_rieng"].get(x.dieu.so, hl)
                lenh_goc = {"so_hieu": so_hieu, "vi_tri": "", "loai_lenh": "ban_goc", "trich_doan": "",
                            "ngay_hieu_luc": tu.isoformat()}
                h = tinh_hash(so_hieu, x.dieu.so, "goc", tu, nd)
                hang_dieu.append((h, so_hieu, x.dieu.so, x.dieu.tieu_de, x.phan, x.chuong, x.muc, nd,
                                  "goc", tu, None, trang_thai_tai(tu, None, None, hom_nay()), db.Jsonb([lenh_goc]), "he_thong"))
                hang_sk.append(("them_phien_ban", "dieu_luat", h))
            cur.executemany(
                "INSERT INTO dieu_luat (hash, so_hieu, so_dieu, tieu_de, phan, chuong, muc, noi_dung,"
                " loai, valid_from, valid_to, trang_thai, nguon_thay_doi, nguoi_duyet, ngay_duyet)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s, now())", hang_dieu)
            cur.executemany("INSERT INTO su_kien (loai, bang, hash) VALUES (%s,%s,%s)", hang_sk)
        if cfg["thay"]:
            n = khep_bo_luat_cu(conn, so_hieu, cfg["thay"], hl)
            print(f"  Thay {cfg['thay']['so_hieu']}: {n} Điều cũ hết hiệu lực từ {hl}")
            from lawdata.duyet.ra_soat_huong_dan import tinh_lai
            tinh_lai(conn)
    return len(ds)


def in_chu_y(cfg: dict) -> None:
    for s in cfg["ngay_khac"]:
        print(f"  CHÚ Ý, ngày hiệu lực riêng cho một phần của Điều (máy chưa áp): {s}")


def in_xem_truoc(cfg, ds: list[DieuNguCanh], so_mau: int = 3) -> None:
    print(f"{cfg['so_hieu']} - {cfg['ten']}: tách được {len(ds)} Điều, hiệu lực từ {cfg['ngay_hieu_luc']}")
    if cfg["thay"]:
        print(f"  THAY THẾ {cfg['thay']['so_hieu']} từ {cfg['ngay_hieu_luc']}: {cfg['thay']['cau']}")
    if cfg["ngay_rieng"]:
        print("  Điều có ngày hiệu lực riêng:", ", ".join(f"Điều {d} từ {n}" for d, n in cfg["ngay_rieng"].items()))
    in_chu_y(cfg)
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
    p = argparse.ArgumentParser(prog="python -m lawdata.nap.bo_luat", description=__doc__,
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
                in_chu_y(cfg)
                n = ghi(cfg, path, dong, ds)
                print(f"[{db.ten_db()}] {sh}: đã nạp {n} Điều vào dieu_luat "
                      f"(loai=goc, valid_from={cfg['ngay_hieu_luc']}).")
        except (LoiPipelineA, KeyError, FileNotFoundError) as e:
            print(f"LỖI {sh}:\n{e}")
            ma_loi = 1
    return ma_loi


if __name__ == "__main__":
    raise SystemExit(main())
