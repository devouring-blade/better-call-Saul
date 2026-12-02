"""B6-B8: từ các chỉ dẫn đã nhận diện, áp lệnh và ghi đề xuất (đặc tả 5.7-5.9).

sinh_de_xuat() chạy lại được nhiều lần (idempotent): chỉ xử lý các cặp (chỉ dẫn, Điều) chưa có
đề xuất đang chờ hoặc đã duyệt. Nó được gọi sau B5, sau mỗi lần duyệt (để sinh đề xuất cho các
nhóm phải chờ phiên bản trước) và sau mỗi lần nhập tay.
"""
from __future__ import annotations

import copy
from collections import defaultdict
from datetime import date

from lawdata.kho import db
from lawdata.doc.cay_dieu import khoa_so, phan_tich_dieu
from lawdata.doc.tham_chieu import bat_tham_chieu
from lawdata.doc.ten_bo_luat import bang_cua_van_ban
from lawdata.doc.ap_vao_cay import LoiLenh, TrangThaiDieu, ap_nhom


def bang_cua(so_hieu: str) -> str:
    """Bảng chứa văn bản đích: nghị quyết HĐTP -> huong_dan, bộ luật -> dieu_luat."""
    return "huong_dan" if so_hieu.endswith("/NQ-HĐTP") else "dieu_luat"


def phien_ban_cuoi(conn, so_hieu: str, so_dieu: str) -> dict | None:
    """Phiên bản cuối của Điều: đang mở (valid_to IS NULL), hoặc bản đã bãi bỏ mới nhất."""
    bang = bang_cua(so_hieu)
    r = conn.execute(
        f"SELECT * FROM {bang} WHERE so_hieu=%s AND so_dieu=%s AND valid_to IS NULL", (so_hieu, so_dieu)).fetchone()
    if r:
        return r
    return conn.execute(
        f"SELECT * FROM {bang} WHERE so_hieu=%s AND so_dieu=%s AND lenh_ket_thuc->>'loai_lenh'='bai_bo'"
        " ORDER BY valid_to DESC LIMIT 1", (so_hieu, so_dieu)).fetchone()


def _trang_thai_tu_dong(r: dict | None, so_dieu: str) -> TrangThaiDieu:
    if r is None:
        return TrangThaiDieu(so_dieu, None)
    bai_bo = r["valid_to"] is not None
    return TrangThaiDieu(so_dieu, phan_tich_dieu(so_dieu, r["tieu_de"], r["noi_dung"]),
                         r.get("phan"), r.get("chuong"), r.get("muc"), bai_bo)


def _mo_rong_dich(conn, so_hieu: str, x: dict, ngay: date) -> list[str]:
    """Đích là chương/mục/toàn bộ luật -> danh sách Điều đang hiệu lực thuộc đó."""
    if x.get("so_dieu"):
        return [x["so_dieu"]]
    sql = (f"SELECT so_dieu FROM {bang_cua(so_hieu)} WHERE so_hieu=%s AND valid_from <= %s"
           " AND (valid_to IS NULL OR %s < valid_to)")
    tham = [so_hieu, ngay, ngay]
    if x.get("chuong"):
        sql += " AND (chuong = %s OR chuong LIKE %s)"
        tham += [f"Chương {x['chuong']}", f"Chương {x['chuong']} %"]
    if x.get("muc"):
        sql += " AND (muc = %s OR muc LIKE %s)"
        tham += [f"Mục {x['muc']}", f"Mục {x['muc']} %"]
    ds = [r["so_dieu"] for r in conn.execute(sql, tham).fetchall()]
    return sorted(ds, key=khoa_so)


def _lenh_con(conn, cd: dict) -> list[tuple[str, dict]]:
    """Tách các lệnh của một chỉ dẫn thành (so_dieu, lệnh con chỉ chứa đích thuộc Điều đó)."""
    out = []
    for i, l in enumerate(cd["lenh"] or []):
        theo_dieu: dict[str, list] = defaultdict(list)
        for x in l["dich"]:
            for sd in _mo_rong_dich(conn, cd["so_hieu_dich"], x, cd["ngay_hieu_luc"]):
                y = dict(x)
                y["so_dieu"] = sd
                if not x.get("so_dieu"):  # chương/mục/toàn bộ: thao tác trên cả Điều
                    y = {"so_dieu": sd, "khoan": None, "diem": None}
                theo_dieu[sd].append(y)
        for sd, dich in theo_dieu.items():
            lc = copy.deepcopy(l)
            lc["dich"] = dich
            lc["_chi_dan_id"] = cd["id"]
            lc["_thu_tu"] = (cd["thu_tu"], i)
            out.append((sd, lc))
    return out


def _vi_tri_dieu_moi(conn, so_hieu: str, so_dieu: str, lenh: dict) -> tuple:
    """Phần/Chương/Mục của Điều mới: chép từ Điều neo, hoặc Điều liền trước theo số."""
    if bang_cua(so_hieu) != "dieu_luat":
        return None, None, None   # nghị quyết HĐTP không lưu Phần/Chương/Mục
    neo = (lenh.get("neo") or {}).get("so_dieu")
    if not neo:
        ds = [r["so_dieu"] for r in conn.execute(
            "SELECT DISTINCT so_dieu FROM dieu_luat WHERE so_hieu=%s", (so_hieu,)).fetchall()]
        nho_hon = [s for s in ds if khoa_so(s) < khoa_so(so_dieu)]
        neo = max(nho_hon, key=khoa_so) if nho_hon else None
    if not neo:
        return None, None, None
    r = phien_ban_cuoi(conn, so_hieu, neo)
    return (r["phan"], r["chuong"], r["muc"]) if r else (None, None, None)


def _huong_dan_cho_moi(conn, so_hieu_nq: str, goc_row: dict | None, moi, ten: dict[str, str]) -> list[dict]:
    """Điều hướng dẫn sau khi sửa trỏ tới đâu (đặc tả 6.2): tham chiếu tìm thấy trong nội dung mới;
    không có thì giữ liên kết của phiên bản trước; Điều mới bổ sung thì lấy phạm vi của nghị quyết."""
    tc = bat_tham_chieu((moi.tieu_de or "") + "\n" + moi.noi_dung(), ten)
    if tc:
        return tc
    if goc_row and goc_row.get("huong_dan_cho"):
        return goc_row["huong_dan_cho"]
    r = conn.execute("SELECT pham_vi FROM nghi_quyet_hdtp WHERE so_hieu=%s", (so_hieu_nq,)).fetchone()
    return r["pham_vi"] if r else []


def _lenh_luu(l: dict) -> dict:
    """Lệnh để lưu vào de_xuat.cac_lenh / dieu_luat.nguon_thay_doi (bỏ trường nội bộ)."""
    return {k: v for k, v in l.items() if not k.startswith("_")}


def sinh_de_xuat(conn, so_hieu_nguon: str) -> dict:
    """Trả thống kê {'de_xuat_moi', 'loi', 'cho_phien_ban_truoc'}."""
    vb = conn.execute("SELECT * FROM van_ban_sua_doi WHERE so_hieu=%s", (so_hieu_nguon,)).fetchone()
    chuyen_tiep = vb["chuyen_tiep"] if vb else []
    cds = conn.execute(
        "SELECT * FROM chi_dan WHERE so_hieu_nguon=%s AND NOT la_cha AND trang_thai IN ('da_nhan_dien','nhap_tay')"
        " ORDER BY thu_tu", (so_hieu_nguon,)).fetchall()
    da_co = set()
    for r in conn.execute(
            "SELECT so_dieu, chi_dan_ids FROM de_xuat WHERE so_hieu_nguon=%s AND trang_thai IN ('cho_duyet','da_duyet')",
            (so_hieu_nguon,)).fetchall():
        for i in r["chi_dan_ids"]:
            da_co.add((i, r["so_dieu"]))
    nhom: dict[tuple, list[dict]] = defaultdict(list)
    for cd in cds:
        for sd, lc in _lenh_con(conn, cd):
            if (cd["id"], sd) in da_co:
                continue
            nhom[(cd["so_hieu_dich"], sd, cd["ngay_hieu_luc"])].append(lc)
    tk = {"de_xuat_moi": 0, "loi": 0, "cho_phien_ban_truoc": 0}
    ngay_som_nhat: dict[tuple, date] = {}
    for (sh, sd, ngay) in nhom:
        k = (sh, sd)
        ngay_som_nhat[k] = min(ngay, ngay_som_nhat.get(k, ngay))
    nhap_tay = {cd["id"] for cd in cds if cd["trang_thai"] == "nhap_tay"}
    for (sh, sd, ngay), ds_lenh in sorted(nhom.items(), key=lambda kv: (kv[0][2], khoa_so(kv[0][1]))):
        ds_lenh.sort(key=lambda l: l["_thu_tu"])
        ids = sorted({l["_chi_dan_id"] for l in ds_lenh})
        # Một Điều có nhiều mốc ngày: chỉ xử lý mốc sớm nhất; mốc sau chờ phiên bản trước được duyệt.
        bang = bang_cua(sh)
        dang_cho = conn.execute(
            "SELECT 1 FROM de_xuat WHERE bang_dich=%s AND so_hieu=%s AND so_dieu=%s AND trang_thai='cho_duyet'",
            (bang, sh, sd)).fetchone()
        if ngay != ngay_som_nhat[(sh, sd)] or dang_cho:
            tk["cho_phien_ban_truoc"] += 1
            continue
        goc_row = phien_ban_cuoi(conn, sh, sd)
        try:
            if goc_row and goc_row["valid_from"] > ngay:
                raise LoiLenh("E05_SAI_THU_TU",
                              f"Điều {sd} đã có phiên bản bắt đầu {goc_row['valid_from']} sau ngày lệnh {ngay}")
            goc = _trang_thai_tu_dong(goc_row, sd)
            if goc.cay is None or goc.bai_bo:
                goc.phan, goc.chuong, goc.muc = _vi_tri_dieu_moi(conn, sh, sd, ds_lenh[0])
            moi = ap_nhom(goc, ds_lenh)
        except LoiLenh as e:
            tk["loi"] += 1
            hong = ds_lenh[getattr(e, "chi_so_lenh", 0)]["_chi_dan_id"]
            for i in ids:
                loi = ({"ma": e.ma, "chi_tiet": e.chi_tiet, "so_dieu": sd} if i == hong else
                       {"ma": "DUNG_THEO_NHOM", "chi_tiet": f"nhóm Điều {sd} dừng vì chỉ dẫn #{hong} lỗi {e.ma}", "so_dieu": sd})
                conn.execute("UPDATE chi_dan SET trang_thai='loi', loi = loi || %s::jsonb WHERE id=%s",
                             (db.Jsonb([loi]), i))
            continue
        canh_bao = list(moi.canh_bao or [])
        if ids and set(ids) & nhap_tay:
            canh_bao.append({"ma": "W01_NHAP_TAY", "chi_tiet": "có lệnh nhập tay"})
        if any(x.get("toan_bo") for l in ds_lenh for x in l["dich"]):
            canh_bao.append({"ma": "W02_PHAM_VI_TOAN_BO_LUAT", "chi_tiet": "thay/bỏ cụm từ trên toàn bộ luật"})
        hd = al = 0
        if bang == "dieu_luat":
            hd = conn.execute(
                "SELECT count(*) AS n FROM huong_dan WHERE valid_to IS NULL AND huong_dan_cho @> %s::jsonb",
                (db.Jsonb([{"so_hieu": sh, "so_dieu": sd}]),)).fetchone()["n"]
            al = conn.execute("SELECT count(*) AS n FROM an_le WHERE dieu_lien_quan @> %s::jsonb",
                              (db.Jsonb([{"so_hieu": sh, "so_dieu": sd}]),)).fetchone()["n"]
        if hd or al:
            canh_bao.append({"ma": "W04_CO_HUONG_DAN_LIEN_QUAN", "chi_tiet": f"{hd} hướng dẫn, {al} án lệ trỏ tới Điều này"})
        het = next((date.fromisoformat(l["ngay_het_hieu_luc"]) for l in ds_lenh if l.get("ngay_het_hieu_luc")), None)
        if het:
            canh_bao.append({"ma": "W03_SAU_THOI_HAN", "chi_tiet": f"quy định có thời hạn đến {het}; cần đề xuất bản sau hạn"})
        hanh_dong = "bai_bo" if moi.bai_bo else "tao_moi"
        hash_goc = goc_row["hash"] if goc_row and goc_row["valid_to"] is None else None
        huong_dan_cho = None
        if bang == "huong_dan" and not moi.bai_bo:
            huong_dan_cho = _huong_dan_cho_moi(conn, sh, goc_row, moi, bang_cua_van_ban(vb["toan_van"].split("\n")))
        conn.execute(
            "INSERT INTO de_xuat (bang_dich, so_hieu, so_dieu, hanh_dong, so_hieu_nguon, chi_dan_ids,"
            " hash_phien_ban_hien_tai, noi_dung_cu, noi_dung_de_xuat, tieu_de_cu, tieu_de_de_xuat, vi_tri_de_xuat,"
            " cac_lenh, valid_from, valid_to, chuyen_tiep, canh_bao, co_nhap_tay, huong_dan_cho)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (bang, sh, sd, hanh_dong, so_hieu_nguon, ids, hash_goc,
             goc_row["noi_dung"] if goc_row else None,
             None if moi.bai_bo else moi.noi_dung(),
             goc_row["tieu_de"] if goc_row else None,
             None if moi.bai_bo else moi.tieu_de,
             db.Jsonb({"phan": moi.phan, "chuong": moi.chuong, "muc": moi.muc}),
             db.Jsonb([_lenh_luu(l) for l in ds_lenh]), ngay, het,
             db.Jsonb(chuyen_tiep), db.Jsonb(canh_bao), bool(set(ids) & nhap_tay),
             db.Jsonb(huong_dan_cho) if huong_dan_cho is not None else None))
        tk["de_xuat_moi"] += 1
    return tk
