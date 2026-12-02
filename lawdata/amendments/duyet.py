"""B9-B10: duyệt / từ chối đề xuất, nhập tay chỉ dẫn, đóng văn bản (đặc tả 5.8, 5.10, 5.12).

  python -m lawdata.amendments.duyet ds [--so-hieu-nguon 86/2025/QH15]     # hàng chờ duyệt
  python -m lawdata.amendments.duyet xem --id 12                           # diff cũ/mới + căn cứ
  python -m lawdata.amendments.duyet duyet --id 12 --nguoi kien
  python -m lawdata.amendments.duyet tu_choi --id 12 --nguoi kien --ly-do "..."
  python -m lawdata.amendments.duyet chi_dan --so-hieu-nguon 12/2017/QH14 [--trang-thai loi]
  python -m lawdata.amendments.duyet nhap_tay --chi-dan 57 --lenh-file lenh.json --nguoi kien
  python -m lawdata.amendments.duyet tu_choi_chi_dan --chi-dan 57 --ly-do "ngoài phạm vi"
  python -m lawdata.amendments.duyet duyet_tat_ca --so-hieu-nguon 12/2017/QH14 --nguoi kien
"""
from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

from lawdata.nen import db
from lawdata.doc.chuan_hoa import tinh_hash
from lawdata.nen.thoi_gian import hom_nay, trang_thai_tai
from lawdata.amendments.de_xuat import sinh_de_xuat


class LoiDuyet(Exception):
    pass


# ---------------- B9 ----------------
def duyet(conn, id_de_xuat: int, nguoi: str) -> dict:
    """Một transaction: khóa + kiểm tra bản gốc, đóng bản gốc, chèn bản mới, cập nhật xử lý,
    gắn cờ rà soát, ghi sự kiện. Sau đó sinh đề xuất còn chờ và thử đóng văn bản."""
    with conn.transaction():
        dx = conn.execute("SELECT * FROM de_xuat WHERE id=%s FOR UPDATE", (id_de_xuat,)).fetchone()
        if dx is None:
            raise LoiDuyet(f"không có đề xuất #{id_de_xuat}")
        if dx["trang_thai"] != "cho_duyet":
            raise LoiDuyet(f"đề xuất #{id_de_xuat} đang ở trạng thái {dx['trang_thai']}")
        hom = hom_nay()
        lenh = dx["cac_lenh"]
        lenh_chinh = lenh[0] if lenh else None
        bang = dx["bang_dich"]
        if dx["hash_phien_ban_hien_tai"]:
            goc = conn.execute(f"SELECT * FROM {bang} WHERE hash=%s AND valid_to IS NULL FOR UPDATE",
                               (dx["hash_phien_ban_hien_tai"],)).fetchone()
            if goc is None:
                conn.execute("UPDATE de_xuat SET trang_thai='huy', ly_do='E06_PHIEN_BAN_DA_DOI' WHERE id=%s", (dx["id"],))
                raise LoiDuyet("E06_PHIEN_BAN_DA_DOI: phiên bản gốc không còn là phiên bản cuối; đề xuất bị hủy, chạy lại xu_ly_sua_doi để sinh lại")
            conn.execute(
                f"UPDATE {bang} SET valid_to=%s, lenh_ket_thuc=%s, trang_thai=%s WHERE hash=%s",
                (dx["valid_from"], db.Jsonb(lenh_chinh),
                 # nhãn bai_bo chỉ khi CẢ Điều bị bãi bỏ; bãi bỏ một khoản/điểm thì bản cũ là het_hieu_luc
                 trang_thai_tai(goc["valid_from"], dx["valid_from"],
                                lenh_chinh if dx["hanh_dong"] == "bai_bo" else None, hom), goc["hash"]))
            conn.execute("INSERT INTO su_kien (loai, bang, hash) VALUES ('doi_hieu_luc', %s, %s)", (bang, goc["hash"]))
        else:
            dang_mo = conn.execute(f"SELECT 1 FROM {bang} WHERE so_hieu=%s AND so_dieu=%s AND valid_to IS NULL",
                                   (dx["so_hieu"], dx["so_dieu"])).fetchone()
            if dang_mo:
                conn.execute("UPDATE de_xuat SET trang_thai='huy', ly_do='E06_PHIEN_BAN_DA_DOI' WHERE id=%s", (dx["id"],))
                raise LoiDuyet("E06_PHIEN_BAN_DA_DOI: Điều đã có phiên bản đang mở")
        hash_moi = None
        if dx["hanh_dong"] != "bai_bo":
            hash_moi = tinh_hash(dx["so_hieu"], dx["so_dieu"], "sua_doi", dx["valid_from"], dx["noi_dung_de_xuat"])
            vt = dx["vi_tri_de_xuat"] or {}
            tt = trang_thai_tai(dx["valid_from"], dx["valid_to"], None, hom)
            if bang == "dieu_luat":
                conn.execute(
                    "INSERT INTO dieu_luat (hash, so_hieu, so_dieu, tieu_de, phan, chuong, muc, noi_dung, loai,"
                    " valid_from, valid_to, trang_thai, nguon_thay_doi, chuyen_tiep, nguoi_duyet, ngay_duyet)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'sua_doi',%s,%s,%s,%s,%s,%s,now())",
                    (hash_moi, dx["so_hieu"], dx["so_dieu"], dx["tieu_de_de_xuat"], vt.get("phan"), vt.get("chuong"),
                     vt.get("muc"), dx["noi_dung_de_xuat"], dx["valid_from"], dx["valid_to"], tt,
                     db.Jsonb(lenh), db.Jsonb(dx["chuyen_tiep"]), nguoi))
            else:
                conn.execute(
                    "INSERT INTO huong_dan (hash, so_hieu, so_dieu, tieu_de, noi_dung, loai, valid_from, valid_to,"
                    " trang_thai, nguon_thay_doi, huong_dan_cho, nguoi_duyet, ngay_duyet)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())",
                    (hash_moi, dx["so_hieu"], dx["so_dieu"], dx["tieu_de_de_xuat"], dx["noi_dung_de_xuat"],
                     "goc" if dx["hash_phien_ban_hien_tai"] is None and lenh_chinh and lenh_chinh.get("loai_lenh") == "ban_goc" else "sua_doi",
                     dx["valid_from"], dx["valid_to"], tt, db.Jsonb(lenh), db.Jsonb(dx["huong_dan_cho"] or []), nguoi))
            conn.execute("INSERT INTO su_kien (loai, bang, hash) VALUES ('them_phien_ban', %s, %s)", (bang, hash_moi))
        conn.execute("UPDATE de_xuat SET trang_thai='da_duyet', nguoi_duyet=%s, ngay_duyet=now() WHERE id=%s",
                     (nguoi, dx["id"]))
        _cap_nhat_chi_dan_sau_duyet(conn, dx)
        # Cờ "cần rà soát" của hướng dẫn / án lệ tính lại theo ngày (một câu lệnh SQL, không phụ thuộc thứ tự nạp).
        from lawdata.amendments.ra_soat_huong_dan import tinh_lai
        tinh_lai(conn)
    # Ngoài transaction duyệt: sinh đề xuất các nhóm đang chờ phiên bản này, rồi B10.
    with conn.transaction():
        # Đề xuất của pipeline B (có chỉ dẫn): sinh tiếp các nhóm đang chờ phiên bản này.
        tk = sinh_de_xuat(conn, dx["so_hieu_nguon"]) if dx["chi_dan_ids"] else {}
        dong = dong_van_ban(conn, dx["so_hieu_nguon"])
    return {"hash_moi": hash_moi, "sinh_them": tk, "van_ban_da_xu_ly": dong}


def _cap_nhat_chi_dan_sau_duyet(conn, dx: dict) -> None:
    """Chỉ dẫn chuyển da_ap_dung khi mọi Điều nó tác động đã có đề xuất được duyệt."""
    for cid in dx["chi_dan_ids"]:
        cd = conn.execute("SELECT * FROM chi_dan WHERE id=%s", (cid,)).fetchone()
        can = set()
        for l in cd["lenh"] or []:
            for x in l["dich"]:
                can.add(x.get("so_dieu") or "*")
        da = {r["so_dieu"] for r in conn.execute(
            "SELECT so_dieu FROM de_xuat WHERE %s = ANY(chi_dan_ids) AND trang_thai='da_duyet'", (cid,)).fetchall()}
        if "*" in can or can <= da:
            # Đích chương/toàn bộ luật: coi là xong khi không còn đề xuất chờ của chỉ dẫn này.
            con_cho = conn.execute(
                "SELECT 1 FROM de_xuat WHERE %s = ANY(chi_dan_ids) AND trang_thai='cho_duyet'", (cid,)).fetchone()
            if not con_cho:
                conn.execute("UPDATE chi_dan SET trang_thai='da_ap_dung' WHERE id=%s", (cid,))


def tu_choi(conn, id_de_xuat: int, nguoi: str, ly_do: str) -> None:
    if not ly_do:
        raise LoiDuyet("từ chối bắt buộc nhập lý do")
    with conn.transaction():
        dx = conn.execute("SELECT * FROM de_xuat WHERE id=%s FOR UPDATE", (id_de_xuat,)).fetchone()
        if dx is None or dx["trang_thai"] != "cho_duyet":
            raise LoiDuyet(f"đề xuất #{id_de_xuat} không ở trạng thái chờ duyệt")
        conn.execute("UPDATE de_xuat SET trang_thai='tu_choi', ly_do=%s, nguoi_duyet=%s, ngay_duyet=now() WHERE id=%s",
                     (ly_do, nguoi, id_de_xuat))
        conn.execute("UPDATE chi_dan SET trang_thai='tu_choi', ly_do=%s WHERE id = ANY(%s)", (ly_do, dx["chi_dan_ids"]))
        dong_van_ban(conn, dx["so_hieu_nguon"])


# ---------------- Nhập tay ----------------
TRUONG_BAT_BUOC = {
    "sua_doi": ["dich", "noi_dung"], "bo_sung": ["dich", "neo", "noi_dung"], "bai_bo": ["dich"],
    "thay_cum_tu": ["dich", "cum_tu_cu", "cum_tu_moi"], "bo_cum_tu": ["dich", "cum_tu_cu"],
    "bo_sung_cum_tu": ["dich", "cum_tu_moi", "ngu_canh"], "doi_ten": ["dich", "noi_dung"],
}


def kiem_tra_lenh_nhap_tay(lenh: list[dict]) -> None:
    if not isinstance(lenh, list) or not lenh:
        raise LoiDuyet("lệnh nhập tay phải là một mảng JSON có ít nhất 1 lệnh")
    for l in lenh:
        loai = l.get("loai_lenh")
        if loai not in TRUONG_BAT_BUOC:
            raise LoiDuyet(f"loai_lenh {loai!r} không hợp lệ; chọn một trong {list(TRUONG_BAT_BUOC)}")
        for t in TRUONG_BAT_BUOC[loai]:
            if l.get(t) in (None, "", []) and not (t == "cum_tu_moi" and loai == "bo_cum_tu"):
                raise LoiDuyet(f"lệnh {loai} thiếu trường {t}")
        for x in l["dich"]:
            if not (x.get("so_dieu") or x.get("chuong") or x.get("toan_bo")):
                raise LoiDuyet(f"đích {x} thiếu so_dieu")
            x.setdefault("khoan", None)
            x.setdefault("diem", None)


def nhap_tay(conn, chi_dan_id: int, lenh: list[dict], nguoi: str) -> dict:
    kiem_tra_lenh_nhap_tay(lenh)
    with conn.transaction():
        cd = conn.execute("SELECT * FROM chi_dan WHERE id=%s FOR UPDATE", (chi_dan_id,)).fetchone()
        if cd is None:
            raise LoiDuyet(f"không có chỉ dẫn #{chi_dan_id}")
        if cd["trang_thai"] in ("da_ap_dung",):
            raise LoiDuyet("chỉ dẫn đã áp dụng, không nhập tay được")
        tron = []
        for l in lenh:
            l2 = {"neo": None, "cum_tu_cu": None, "cum_tu_moi": None, "ngu_canh": None, "noi_dung": None, **l}
            l2.update({"so_hieu": cd["so_hieu_nguon"], "vi_tri": cd["vi_tri"], "mau": "nhap_tay",
                       "nguoi_nhap": nguoi,
                       "trich_doan": cd["cau_dan"] + (f" “{cd['noi_dung_trich']}”" if cd["noi_dung_trich"] else ""),
                       "ngay_hieu_luc": l.get("ngay_hieu_luc") or cd["ngay_hieu_luc"].isoformat(),
                       "ngay_het_hieu_luc": l.get("ngay_het_hieu_luc")})
            tron.append(l2)
        conn.execute("UPDATE chi_dan SET trang_thai='nhap_tay', lenh=%s, loi='[]' WHERE id=%s",
                     (db.Jsonb(tron), chi_dan_id))
        # Các chỉ dẫn bị dừng theo nhóm được mở lại để sinh lại đề xuất.
        conn.execute(
            "UPDATE chi_dan SET trang_thai='da_nhan_dien', loi='[]' WHERE so_hieu_nguon=%s AND trang_thai='loi'"
            " AND lenh IS NOT NULL AND loi @> '[{\"ma\": \"DUNG_THEO_NHOM\"}]'::jsonb"
            " AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements(loi) e WHERE e->>'ma' <> 'DUNG_THEO_NHOM')",
            (cd["so_hieu_nguon"],))
        return sinh_de_xuat(conn, cd["so_hieu_nguon"])


def tu_choi_chi_dan(conn, chi_dan_id: int, ly_do: str) -> None:
    if not ly_do:
        raise LoiDuyet("từ chối chỉ dẫn bắt buộc nhập lý do")
    with conn.transaction():
        cd = conn.execute("SELECT * FROM chi_dan WHERE id=%s", (chi_dan_id,)).fetchone()
        if cd is None:
            raise LoiDuyet(f"không có chỉ dẫn #{chi_dan_id}")
        conn.execute("UPDATE chi_dan SET trang_thai='tu_choi', ly_do=%s WHERE id=%s", (ly_do, chi_dan_id))
        conn.execute("UPDATE de_xuat SET trang_thai='huy', ly_do='chỉ dẫn bị từ chối' WHERE trang_thai='cho_duyet'"
                     " AND %s = ANY(chi_dan_ids)", (chi_dan_id,))
        dong_van_ban(conn, cd["so_hieu_nguon"])


# ---------------- B10 ----------------
def dong_van_ban(conn, so_hieu_nguon: str) -> bool:
    con = conn.execute(
        "SELECT count(*) AS n FROM chi_dan WHERE so_hieu_nguon=%s AND NOT la_cha"
        " AND trang_thai NOT IN ('da_ap_dung','tu_choi')", (so_hieu_nguon,)).fetchone()["n"]
    # Nghị quyết HĐTP nạp ở pipeline C không có chỉ dẫn: xét thêm đề xuất còn chờ duyệt.
    con += conn.execute("SELECT count(*) AS n FROM de_xuat WHERE so_hieu_nguon=%s AND trang_thai='cho_duyet'",
                        (so_hieu_nguon,)).fetchone()["n"]
    if con == 0:
        conn.execute("UPDATE chi_dan SET trang_thai='da_ap_dung' WHERE so_hieu_nguon=%s AND la_cha", (so_hieu_nguon,))
        for bang in ("van_ban_sua_doi", "nghi_quyet_hdtp"):
            conn.execute(f"UPDATE {bang} SET trang_thai_xu_ly='da_xu_ly' WHERE so_hieu=%s", (so_hieu_nguon,))
        return True
    return False


# ---------------- Hiển thị ----------------
def _mau(s: str, ma: str, co_mau: bool) -> str:
    return f"\033[{ma}m{s}\033[0m" if co_mau else s


def in_de_xuat(dx: dict, co_mau: bool = True) -> None:
    print("=" * 78)
    print(f"Đề xuất #{dx['id']}  [{dx['trang_thai']}]  {dx['hanh_dong'].upper()}  "
          f"Điều {dx['so_dieu']} ({dx['so_hieu']})  từ {dx['valid_from']}"
          + (f" đến {dx['valid_to']}" if dx["valid_to"] else ""))
    print(f"Nguồn: {dx['so_hieu_nguon']}, chỉ dẫn {dx['chi_dan_ids']}"
          + (f"   hash bản gốc: {dx['hash_phien_ban_hien_tai'][:12]}…" if dx["hash_phien_ban_hien_tai"] else "   (Điều mới)"))
    for c in dx["canh_bao"]:
        print(_mau(f"  ⚠ {c['ma']}: {c['chi_tiet']}", "33", co_mau))
    print("-" * 78)
    print("Căn cứ (trích đoạn từng lệnh):")
    for l in dx["cac_lenh"]:
        t = l.get("trich_doan", "")
        print(f"  • [{l.get('vi_tri')}] {l['loai_lenh']} ({l.get('mau', '')}): {t[:300]}{'…' if len(t) > 300 else ''}")
    print("-" * 78)
    if dx["tieu_de_cu"] != dx["tieu_de_de_xuat"]:
        print(_mau(f"- Tiêu đề: {dx['tieu_de_cu']}", "31", co_mau))
        print(_mau(f"+ Tiêu đề: {dx['tieu_de_de_xuat']}", "32", co_mau))
    cu = (dx["noi_dung_cu"] or "").split("\n")
    moi = (dx["noi_dung_de_xuat"] or "").split("\n") if dx["noi_dung_de_xuat"] is not None else []
    if dx["hanh_dong"] == "bai_bo":
        print(_mau("(BÃI BỎ CẢ ĐIỀU — nội dung cũ được giữ nguyên trong phiên bản bị đóng)", "31", co_mau))
        return
    for d in difflib.unified_diff(cu, moi, "phiên bản hiện tại", "đề xuất", lineterm="", n=1):
        if d.startswith("+") and not d.startswith("+++"):
            print(_mau(d, "32", co_mau))
        elif d.startswith("-") and not d.startswith("---"):
            print(_mau(d, "31", co_mau))
        else:
            print(d)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.amendments.duyet", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    sp = p.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("ds"); a.add_argument("--so-hieu-nguon")
    a = sp.add_parser("xem"); a.add_argument("--id", type=int, required=True); a.add_argument("--khong-mau", action="store_true")
    a = sp.add_parser("duyet"); a.add_argument("--id", type=int, required=True); a.add_argument("--nguoi", required=True)
    a = sp.add_parser("tu_choi"); a.add_argument("--id", type=int, required=True); a.add_argument("--nguoi", required=True); a.add_argument("--ly-do", required=True)
    a = sp.add_parser("chi_dan"); a.add_argument("--so-hieu-nguon", required=True); a.add_argument("--trang-thai")
    a = sp.add_parser("nhap_tay"); a.add_argument("--chi-dan", type=int, required=True); a.add_argument("--lenh-file"); a.add_argument("--lenh"); a.add_argument("--nguoi", required=True)
    a = sp.add_parser("tu_choi_chi_dan"); a.add_argument("--chi-dan", type=int, required=True); a.add_argument("--ly-do", required=True)
    a = sp.add_parser("duyet_tat_ca"); a.add_argument("--so-hieu-nguon", required=True); a.add_argument("--nguoi", required=True)
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    with db.ket_noi() as conn:
        try:
            if a.cmd == "ds":
                sql = "SELECT * FROM de_xuat WHERE trang_thai='cho_duyet'"
                tham = []
                if a.so_hieu_nguon:
                    sql += " AND so_hieu_nguon=%s"
                    tham.append(a.so_hieu_nguon)
                ds = conn.execute(sql + " ORDER BY valid_from, id", tham).fetchall()
                print(f"[{db.ten_db()}] {len(ds)} đề xuất chờ duyệt")
                for dx in ds:
                    cb = ",".join(c["ma"][:3] for c in dx["canh_bao"])
                    print(f"  #{dx['id']:<5} {dx['hanh_dong']:8s} Điều {dx['so_dieu']:>5} ({dx['so_hieu']}) từ {dx['valid_from']}"
                          f"  nguồn {dx['so_hieu_nguon']}  {cb}")
            elif a.cmd == "xem":
                dx = conn.execute("SELECT * FROM de_xuat WHERE id=%s", (a.id,)).fetchone()
                if not dx:
                    print("Không có đề xuất này.")
                    return 1
                in_de_xuat(dx, not a.khong_mau)
            elif a.cmd == "duyet":
                kq = duyet(conn, a.id, a.nguoi)
                print(f"Đã duyệt #{a.id}. Hash phiên bản mới: {kq['hash_moi']}. Sinh thêm: {kq['sinh_them']}."
                      + (" Văn bản đã xử lý xong." if kq["van_ban_da_xu_ly"] else ""))
            elif a.cmd == "tu_choi":
                tu_choi(conn, a.id, a.nguoi, a.ly_do)
                print(f"Đã từ chối #{a.id}.")
            elif a.cmd == "chi_dan":
                sql = "SELECT * FROM chi_dan WHERE so_hieu_nguon=%s"
                tham = [a.so_hieu_nguon]
                if a.trang_thai:
                    sql += " AND trang_thai=%s"
                    tham.append(a.trang_thai)
                for cd in conn.execute(sql + " ORDER BY thu_tu", tham).fetchall():
                    print(f"#{cd['id']:<5} [{cd['trang_thai']:15s}] {cd['vi_tri']:28s} {'(cha) ' if cd['la_cha'] else ''}{cd['cau_dan'][:110]}")
                    for e in cd["loi"]:
                        print(f"        ! {e['ma']}: {e['chi_tiet'][:150]}")
            elif a.cmd == "nhap_tay":
                raw = Path(a.lenh_file).read_text(encoding="utf-8") if a.lenh_file else a.lenh
                lenh = json.loads(raw)
                if isinstance(lenh, dict):
                    lenh = lenh["lenh"] if "lenh" in lenh else [lenh]   # chấp nhận file mẫu examples/nhap_tay/*.json
                tk = nhap_tay(conn, a.chi_dan, lenh, a.nguoi)
                print(f"Đã lưu lệnh nhập tay cho chỉ dẫn #{a.chi_dan}. Kết quả sinh đề xuất: {tk}")
            elif a.cmd == "tu_choi_chi_dan":
                tu_choi_chi_dan(conn, a.chi_dan, a.ly_do)
                print(f"Đã từ chối chỉ dẫn #{a.chi_dan}.")
            elif a.cmd == "duyet_tat_ca":
                n = 0
                while True:
                    dx = conn.execute("SELECT id FROM de_xuat WHERE so_hieu_nguon=%s AND trang_thai='cho_duyet'"
                                      " ORDER BY valid_from, id LIMIT 1", (a.so_hieu_nguon,)).fetchone()
                    if not dx:
                        break
                    duyet(conn, dx["id"], a.nguoi)
                    n += 1
                st = conn.execute("SELECT trang_thai_xu_ly FROM van_ban_sua_doi WHERE so_hieu=%s", (a.so_hieu_nguon,)).fetchone()
                print(f"[{db.ten_db()}] Đã duyệt {n} đề xuất của {a.so_hieu_nguon}. "
                      f"Trạng thái văn bản: {st['trang_thai_xu_ly'] if st else '?'}")
        except LoiDuyet as e:
            print(f"LỖI: {e}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
