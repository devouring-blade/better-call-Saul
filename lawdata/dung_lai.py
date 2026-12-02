"""Dựng lại tầng 1 mà vẫn giữ kết quả đã duyệt (dùng khi đã sửa code hoặc sửa file nguồn).

  python -m lawdata.dung_lai --dong-y            # lưu kết quả duyệt, xóa tầng 1, nạp và xử lý lại từ đầu
  python -m lawdata.dung_lai --tiep              # chạy tiếp sau khi đã duyệt các đề xuất mới trên trang Hàng chờ duyệt
  (thêm --db thu để chạy trên DB thử)

Cách giữ kết quả duyệt:
  - Mỗi đề xuất đã duyệt / đã từ chối được lưu bằng "dấu vết" = mã băm của mọi thứ người duyệt nhìn thấy
    (bộ luật, Điều, ngày hiệu lực, tên Điều, nội dung, vị trí, chuyển tiếp, liên kết hướng dẫn, văn bản nguồn).
    Khi dựng lại, đề xuất nào có dấu vết trùng thì tự áp lại đúng quyết định cũ, giữ người duyệt và ngày duyệt cũ.
  - Lệnh nhập tay và chỉ dẫn bị từ chối được lưu theo (văn bản, vị trí, nguyên văn câu dẫn): câu dẫn không đổi thì áp lại.
  - Đề xuất khác đi (vì code hoặc file nguồn đã sửa) thì để lại hàng chờ cho người duyệt. Luật sửa đổi sau đó của
    cùng bộ luật phải chờ (B0); duyệt xong thì chạy --tiep.
Kết quả đã lưu nằm ở bảng duyet_da_luu và chỉ được thêm/ghi đè, không bao giờ bị xóa khi dựng lại.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter

from lawdata.kho import config, db
from lawdata.duyet.duyet import LoiDuyet, duyet, nhap_tay, tu_choi, tu_choi_chi_dan
from lawdata.duyet.luu_quyet_dinh import _ghi_luu, dau_vet, khoa_chi_dan, luu_ket_qua_duyet  # noqa: F401
from lawdata.nap.chung import danh_sach
from lawdata.nap.sua_doi import LoiPipelineB, ghi as ghi_sua_doi, phan_tich_van_ban
from lawdata.kiem_chung.doi_chieu_vbhn import LoiVBHN, doi_chieu
from lawdata.nap.bo_luat import LoiPipelineA, chuan_bi, ghi as ghi_bo_luat

# Bảng do pipeline A, B, C, E sinh ra: xóa khi dựng lại. an_le không thuộc chuỗi này nên giữ nguyên.
BANG_DUNG_LAI = ["su_kien", "de_xuat", "chi_dan", "van_ban_hop_nhat", "huong_dan", "nghi_quyet_hdtp",
                 "van_ban_sua_doi", "dieu_luat", "bo_luat"]


def xoa_tang_1(conn) -> None:
    with conn.transaction():
        conn.execute("TRUNCATE " + ", ".join(BANG_DUNG_LAI) + " RESTART IDENTITY CASCADE")


# ---------------- ai quyết định ----------------
class DuyetTatCa:
    """Chạy thử tự động: duyệt mọi đề xuất; lệnh nhập tay lấy từ lawdata/duyet/nhap_tay_*.json."""

    def __init__(self, nguoi: str = "chay_thu"):
        self.nguoi = nguoi
        self.lenh = {}
        thu_muc = config.GOC_DU_AN / "lawdata" / "duyet"
        for f in sorted(thu_muc.glob("nhap_tay_*.json")) if thu_muc.exists() else []:
            x = json.loads(f.read_text(encoding="utf-8"))
            self.lenh[(x["so_hieu_nguon"], x["vi_tri"])] = x["lenh"]

    def lenh_nhap_tay(self, cd):
        l = self.lenh.get((cd["so_hieu_nguon"], cd["vi_tri"]))
        return (l, self.nguoi) if l else None

    def ly_do_tu_choi_chi_dan(self, cd):
        return None

    def quyet_dinh(self, dx):
        return {"trang_thai": "da_duyet", "nguoi_duyet": self.nguoi}


class TheoKetQuaDaLuu:
    """Dựng lại: chỉ áp lại đúng quyết định người duyệt đã đưa ra cho đúng nội dung đó."""

    def __init__(self, conn):
        self.luu: dict[str, dict] = {}
        for r in conn.execute("SELECT loai, khoa, du_lieu FROM duyet_da_luu").fetchall():
            self.luu.setdefault(r["loai"], {})[r["khoa"]] = r["du_lieu"]

    def lenh_nhap_tay(self, cd):
        x = self.luu.get("nhap_tay", {}).get(khoa_chi_dan(cd))
        return (x["lenh"], x["nguoi"] or "nhap_tay") if x else None

    def ly_do_tu_choi_chi_dan(self, cd):
        x = self.luu.get("tu_choi_chi_dan", {}).get(khoa_chi_dan(cd))
        return x["ly_do"] if x else None

    def quyet_dinh(self, dx):
        return self.luu.get("de_xuat", {}).get(dau_vet(dx))


# ---------------- chạy chuỗi ----------------
def _ap_quyet_dinh(conn, dx: dict, d: dict) -> str:
    ngay = d.get("ngay_duyet")
    if d["trang_thai"] == "da_duyet":
        kq = duyet(conn, dx["id"], d["nguoi_duyet"])
        if ngay:  # giữ đúng ngày duyệt cũ
            conn.execute("UPDATE de_xuat SET ngay_duyet=%s, ly_do='giữ kết quả duyệt cũ khi dựng lại' WHERE id=%s",
                         (ngay, dx["id"]))
            if kq["hash_moi"]:
                conn.execute(f"UPDATE {dx['bang_dich']} SET ngay_duyet=%s WHERE hash=%s", (ngay, kq["hash_moi"]))
        return "duyet"
    tu_choi(conn, dx["id"], d["nguoi_duyet"], d["ly_do"])
    if ngay:
        conn.execute("UPDATE de_xuat SET ngay_duyet=%s WHERE id=%s", (ngay, dx["id"]))
    return "tu_choi"


def _xu_ly_de_xuat(conn, so_hieu_nguon: str, qd, tk: Counter, in_ra) -> None:
    """Áp quyết định cho mọi đề xuất đang chờ của văn bản; duyệt có thể sinh thêm đề xuất mới nên lặp tới khi hết."""
    da_thu: set[int] = set()
    while True:
        moi = [r for r in conn.execute(
            "SELECT * FROM de_xuat WHERE so_hieu_nguon=%s AND trang_thai='cho_duyet' ORDER BY valid_from, id",
            (so_hieu_nguon,)).fetchall() if r["id"] not in da_thu]
        co_lam = False
        for dx in moi:
            da_thu.add(dx["id"])
            d = qd.quyet_dinh(dx)
            if not d:
                continue
            # một lần duyệt trước có thể đã hủy đề xuất này (E06): kiểm tra lại trước khi áp
            if conn.execute("SELECT trang_thai FROM de_xuat WHERE id=%s", (dx["id"],)).fetchone()["trang_thai"] != "cho_duyet":
                continue
            try:
                tk[_ap_quyet_dinh(conn, dx, d)] += 1
                co_lam = True
            except LoiDuyet as e:
                tk["loi_duyet"] += 1
                in_ra(f"    ! đề xuất #{dx['id']} Điều {dx['so_dieu']}: {e}")
        if not co_lam:
            return


def _xu_ly_chi_dan(conn, so_hieu_nguon: str, qd, tk: Counter) -> None:
    for cd in conn.execute("SELECT * FROM chi_dan WHERE so_hieu_nguon=%s AND NOT la_cha"
                           " AND trang_thai NOT IN ('da_ap_dung','tu_choi') ORDER BY thu_tu", (so_hieu_nguon,)).fetchall():
        ly_do = qd.ly_do_tu_choi_chi_dan(cd)
        if ly_do:
            tu_choi_chi_dan(conn, cd["id"], ly_do)
            tk["tu_choi_chi_dan"] += 1
            continue
        hien = conn.execute("SELECT trang_thai FROM chi_dan WHERE id=%s", (cd["id"],)).fetchone()["trang_thai"]
        x = qd.lenh_nhap_tay(cd) if hien in ("khong_nhan_dien", "loi") else None
        if x:
            nhap_tay(conn, cd["id"], json.loads(json.dumps(x[0])), x[1])
            tk["nhap_tay"] += 1


def _nap_bo_luat(conn, kq: tuple, in_ra) -> None:
    cfg, path, dong, ds = kq
    if not conn.execute("SELECT 1 FROM bo_luat WHERE so_hieu=%s", (cfg["so_hieu"],)).fetchone():
        try:
            ghi_bo_luat(cfg, path, dong, ds)
            in_ra(f"Nạp {cfg['so_hieu']}: {len(ds)} Điều")
        except LoiPipelineA as e:
            in_ra(f"  {cfg['so_hieu']:15s} CHỜ     {e}")


def _nap_bo_luat_moi(conn, vb: dict | None, in_ra) -> None:
    """Bộ luật mới thay bộ luật cũ: nạp đúng lượt theo ngày hiệu lực, sau các văn bản sửa bộ luật cũ (kể cả cùng ngày),
    trước văn bản sửa chính nó. vb = văn bản sửa đổi sắp xử lý; None = hết văn bản."""
    for b in config.doc_nguon()["bo_luat"]:
        if b["so_hieu"] not in config.BO_LUAT:
            kq = chuan_bi(b["so_hieu"])
            if vb is None or kq[0]["ngay_hieu_luc"] < vb["ngay"] or b["so_hieu"] in vb["dich"]:
                _nap_bo_luat(conn, kq, in_ra)


def _xu_ly_van_ban_sua(conn, nhom: str, qd, tk: Counter, in_ra) -> None:
    """Pipeline B cho từng văn bản sửa đổi của nhóm, theo thứ tự ngày hiệu lực; văn bản đã xử lý xong thì bỏ qua."""
    for vb in danh_sach(nhom):
        sh = vb["so_hieu"]
        if vb["ngay"] is None:
            in_ra(f"  {sh:15s} LỖI ĐỌC  {vb['loi_doc']}")
            continue
        if nhom == "van_ban_sua_doi":
            _nap_bo_luat_moi(conn, vb, in_ra)
        r = conn.execute("SELECT trang_thai_xu_ly FROM van_ban_sua_doi WHERE so_hieu=%s", (sh,)).fetchone()
        if r and r["trang_thai_xu_ly"] == "da_xu_ly":
            continue
        try:
            ghi_sua_doi(phan_tich_van_ban(sh), sh)
        except LoiPipelineB as e:
            in_ra(f"  {sh:15s} CHỜ     {str(e).splitlines()[0]}")
            continue
        _xu_ly_chi_dan(conn, sh, qd, tk)
        _xu_ly_de_xuat(conn, sh, qd, tk, in_ra)
        st = conn.execute("SELECT trang_thai_xu_ly FROM van_ban_sua_doi WHERE so_hieu=%s", (sh,)).fetchone()
        cho = conn.execute("SELECT count(*) AS n FROM de_xuat WHERE so_hieu_nguon=%s AND trang_thai='cho_duyet'",
                           (sh,)).fetchone()["n"]
        tt = Counter(x["trang_thai"] for x in conn.execute(
            "SELECT trang_thai FROM chi_dan WHERE so_hieu_nguon=%s AND NOT la_cha", (sh,)).fetchall())
        in_ra(f"  {sh:15s} {st['trang_thai_xu_ly']:10s} chờ duyệt {cho}; chỉ dẫn {dict(tt)}")


def chay_chuoi(conn, qd, in_ra=print) -> Counter:
    """Nạp bộ luật còn thiếu, xử lý mọi luật sửa đổi theo thứ tự, nạp nghị quyết HĐTP, rồi xử lý nghị quyết HĐTP
    sửa nghị quyết HĐTP; mọi quyết định do qd đưa ra.
    Gọi lại được nhiều lần: văn bản đã xử lý xong thì bỏ qua."""
    tk = Counter()
    for b in config.doc_nguon()["bo_luat"]:
        if b["so_hieu"] in config.BO_LUAT:
            _nap_bo_luat(conn, chuan_bi(b["so_hieu"]), in_ra)
    in_ra("\n=== Văn bản sửa đổi ===")
    _xu_ly_van_ban_sua(conn, "van_ban_sua_doi", qd, tk, in_ra)
    _nap_bo_luat_moi(conn, None, in_ra)
    in_ra("\n=== Nghị quyết HĐTP ===")
    from lawdata.nap.huong_dan import LoiPipelineC, ghi as ghi_nq, phan_tich as phan_tich_nq
    for nq in config.doc_nguon()["nghi_quyet_hdtp"]:
        sh = nq["so_hieu"]
        if not conn.execute("SELECT 1 FROM nghi_quyet_hdtp WHERE so_hieu=%s", (sh,)).fetchone():
            try:
                ghi_nq(phan_tich_nq(sh))
            except (LoiPipelineC, FileNotFoundError) as e:
                in_ra(f"  {sh:18s} BỎ QUA: {str(e)[:110]}")
                continue
        _xu_ly_de_xuat(conn, sh, qd, tk, in_ra)
        cho = conn.execute("SELECT count(*) AS n FROM de_xuat WHERE so_hieu_nguon=%s AND trang_thai='cho_duyet'",
                           (sh,)).fetchone()["n"]
        n = conn.execute("SELECT count(*) AS n FROM huong_dan WHERE so_hieu=%s", (sh,)).fetchone()["n"]
        in_ra(f"  {sh:18s} {n} Điều hướng dẫn đã ghi" + (f"; chờ duyệt {cho}" if cho else ""))
    in_ra("\n=== Nghị quyết HĐTP sửa nghị quyết HĐTP ===")
    _xu_ly_van_ban_sua(conn, "nghi_quyet_hdtp_sua_doi", qd, tk, in_ra)
    from lawdata.duyet.ra_soat_huong_dan import tinh_lai
    n = tinh_lai(conn)
    in_ra(f"\nHướng dẫn cần rà soát (Điều luật được hướng dẫn đã bị sửa sau khi hướng dẫn ra đời): {n['huong_dan']}")
    return tk


def doi_chieu_tat_ca(conn, in_ra=print) -> None:
    in_ra("\n=== Đối chiếu văn bản hợp nhất ===")
    for cfg in config.doc_nguon()["van_ban_hop_nhat"]:
        try:
            kq = doi_chieu(conn, cfg)
        except (LoiVBHN, FileNotFoundError) as e:
            in_ra(f"  {cfg['so_hieu']:22s} BỎ QUA: {str(e)[:120]}")
            continue
        tk = kq["thong_ke"]
        in_ra(f"  {cfg['so_hieu']:22s} {cfg['bo_luat']:14s} khớp {kq['ti_le']:6.2%} | nội dung {kq['ti_le_noi_dung']:6.2%}"
              f" | lệch bản gốc {tk.get('lech_ban_goc', 0):3d} | lệch theo luật sửa đổi {tk.get('lech_van_ban_sua_doi', 0):2d}"
              f" | không tương ứng {tk.get('khong_tuong_ung', 0)} | lệch {tk.get('lech', 0):3d}"
              f" | thiếu {tk.get('thieu_o_tang_1', 0)} thừa {tk.get('thua_o_tang_1', 0)}"
              f" | chưa giải thích {len(kq['chua_giai_thich'])} {kq['chua_giai_thich'] or ''}")


def con_lai(conn) -> dict:
    """Việc còn lại cho người duyệt sau khi dựng lại."""
    return {
        "de_xuat": conn.execute("SELECT so_hieu_nguon, so_hieu, so_dieu, valid_from FROM de_xuat"
                                " WHERE trang_thai='cho_duyet' ORDER BY valid_from, so_hieu, so_dieu").fetchall(),
        "chi_dan": conn.execute("SELECT so_hieu_nguon, vi_tri, trang_thai FROM chi_dan WHERE NOT la_cha"
                                " AND trang_thai IN ('khong_nhan_dien','loi') ORDER BY so_hieu_nguon, thu_tu").fetchall(),
        "van_ban": [r["so_hieu"] for r in conn.execute(
            "SELECT so_hieu FROM van_ban_sua_doi WHERE trang_thai_xu_ly='da_xu_ly'").fetchall()],
    }


def giu_ket_qua_ra_soat(conn) -> None:
    """Áp lại kết quả rà soát hướng dẫn / án lệ đã lưu (cùng vân tay hướng dẫn, cùng số hiệu án lệ), rồi tính lại cờ."""
    from lawdata.duyet.ra_soat_huong_dan import tinh_lai
    with conn.transaction():
        for bang, khoa in (("huong_dan", "trim(h.hash)"), ("an_le", "h.so_hieu")):
            conn.execute(
                f"UPDATE {bang} h SET da_ra_soat_den = (l.du_lieu->>'da_ra_soat_den')::date, nguoi_ra_soat = l.du_lieu->>'nguoi',"
                f" ngay_ra_soat = (l.du_lieu->>'ngay')::timestamptz, ghi_chu_ra_soat = l.du_lieu->>'ghi_chu'"
                f" FROM duyet_da_luu l WHERE l.loai = 'ra_soat' AND l.khoa = '{bang}|' || {khoa}")
    tinh_lai(conn)


def giu_ngay_nap_goc(conn) -> None:
    """Điều gốc không đổi nội dung thì giữ ngày nạp cũ (pipeline A ghi ngày lúc nạp)."""
    with conn.transaction():
        conn.execute(
            "UPDATE dieu_luat d SET ngay_duyet = (l.du_lieu->>'ngay_duyet')::timestamptz FROM duyet_da_luu l"
            " WHERE d.loai='goc' AND l.loai='ban_goc' AND l.khoa = d.so_hieu || '|' || d.so_dieu"
            " AND l.du_lieu->>'hash' = trim(d.hash) AND l.du_lieu->>'ngay_duyet' IS NOT NULL")


def ban_goc_thay_doi(conn) -> list[str]:
    """Điều gốc có nội dung khác lần lưu trước (do file bộ luật đã sửa hoặc code đọc file đã đổi)."""
    cu = {r["khoa"]: r["du_lieu"]["hash"] for r in conn.execute(
        "SELECT khoa, du_lieu FROM duyet_da_luu WHERE loai='ban_goc'").fetchall()}
    out = []
    for r in conn.execute("SELECT so_hieu, so_dieu, hash FROM dieu_luat WHERE loai='goc' ORDER BY so_hieu").fetchall():
        k = f"{r['so_hieu']}|{r['so_dieu']}"
        if k in cu and cu[k] != r["hash"].strip():
            out.append(f"{r['so_hieu']} Điều {r['so_dieu']}")
    return out


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.dung_lai", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--dong-y", action="store_true", help="xác nhận dựng lại từ đầu (xóa tầng 1 sau khi đã lưu kết quả duyệt)")
    g.add_argument("--tiep", action="store_true", help="chạy tiếp sau khi đã duyệt các đề xuất mới")
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    t0 = time.time()
    with db.ket_noi() as conn:
        if a.dong_y:
            from lawdata.kho.sao_luu import LoiSaoLuu, tu_sao_luu_neu_chinh
            try:
                tu_sao_luu_neu_chinh("dung-lai")
            except LoiSaoLuu as e:
                print(f"LỖI: không sao lưu được DB chính nên KHÔNG dựng lại: {e}")
                return 1
            n = luu_ket_qua_duyet(conn)
            print(f"[{db.ten_db()}] Đã lưu kết quả duyệt: {n['de_xuat_da_duyet']} đề xuất đã duyệt,"
                  f" {n['de_xuat_tu_choi']} đề xuất bị từ chối, {n['nhap_tay']} lệnh nhập tay,"
                  f" {n['tu_choi_chi_dan']} chỉ dẫn bị từ chối, {n['ra_soat']} hướng dẫn đã rà soát.")
            xoa_tang_1(conn)
            print("Đã xóa tầng 1, bắt đầu dựng lại.")
        tk = chay_chuoi(conn, TheoKetQuaDaLuu(conn))
        giu_ngay_nap_goc(conn)
        giu_ket_qua_ra_soat(conn)
        doi_chieu_tat_ca(conn)
        cl = con_lai(conn)
        print(f"\n=== Kết quả dựng lại ({time.time() - t0:.0f} giây) ===")
        print(f"Giữ nguyên quyết định cũ: {tk['duyet']} đề xuất duyệt lại, {tk['tu_choi']} đề xuất từ chối lại,"
              f" {tk['nhap_tay']} lệnh nhập tay, {tk['tu_choi_chi_dan']} chỉ dẫn từ chối lại.")
        if a.dong_y:
            goc = ban_goc_thay_doi(conn)
            print(f"Điều gốc có nội dung khác trước: {len(goc)}" + (f" ({', '.join(goc[:20])})" if goc else ""))
        if cl["de_xuat"] or cl["chi_dan"]:
            print(f"CẦN NGƯỜI DUYỆT: {len(cl['de_xuat'])} đề xuất mới, {len(cl['chi_dan'])} chỉ dẫn chờ nhập tay.")
            for r in cl["de_xuat"][:30]:
                print(f"  - {r['so_hieu_nguon']}: {r['so_hieu']} Điều {r['so_dieu']} (hiệu lực {r['valid_from']})")
            for r in cl["chi_dan"][:30]:
                print(f"  - {r['so_hieu_nguon']} {r['vi_tri']}: {r['trang_thai']}")
            print("Duyệt ở trang Hàng chờ duyệt, rồi chạy: python -m lawdata.dung_lai --tiep")
            return 2
        print(f"Xong: {len(cl['van_ban'])} văn bản sửa đổi đã xử lý, không còn gì chờ duyệt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
