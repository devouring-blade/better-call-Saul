"""Tra cứu Điều luật, kho dữ liệu, soi file nguồn, văn bản gốc, xem bảng."""
from __future__ import annotations

import argparse
import difflib
import html
import io
import json
import re
import sys
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from urllib.parse import quote
from lawdata.kho import config, db, quan_tri
from lawdata.kho import truy_van
from lawdata.doc import vi_tri as VT
from lawdata.duyet import duyet as D
from lawdata.kho.thoi_gian import hom_nay
from functools import lru_cache
from fastapi.responses import Response
from urllib.parse import quote
from web import van_ban_goc as VBG
from fastapi import APIRouter

from web.chung import *  # noqa: F401,F403
from web.chung import GOC, NGUOI_DUYET, _khoang, _nguoi, _tach_tu, _ten_nguoi_duyet, diff_dong, diff_hai_cot  # noqa: F401

router = APIRouter()


@router.get("/tra-cuu", response_class=HTMLResponse)
def tra_cuu(request: Request, so_hieu: str = "100/2015/QH13", dieu: str = "", ngay: str = ""):
    ngay_d = date.fromisoformat(ngay) if ngay else hom_nay()
    ctx = {"so_hieu": so_hieu, "dieu": dieu, "ngay": ngay_d.isoformat(), "bo_luat": config.doc_nguon()["bo_luat"]}
    if dieu:
        with db.ket_noi() as conn:
            ls = truy_van.lich_su(conn, so_hieu, dieu)
            hien = truy_van.lay_dieu(conn, so_hieu, dieu, ngay_d)
            cuoi = None if hien else truy_van.lay_dieu_cuoi_truoc(conn, so_hieu, dieu, ngay_d)
            pb = []
            truoc = None
            for r in ls:
                pb.append({"r": r, "trich_dan": truy_van.trich_dan(conn, r),
                           "diff": diff_hai_cot(
                               truoc["noi_dung"], r["noi_dung"],
                               f"Phiên bản trước ({_khoang(truoc).split(' (')[0]}) — phần bị thay/bỏ gạch đỏ",
                               f"Phiên bản này ({_khoang(r).split(' (')[0]}) — phần mới tô xanh") if truoc else None,
                           "vbhn": truy_van.vbhn_chua(conn, r["hash"])})
                truoc = r
            hd = truy_van.huong_dan_cho_dieu(conn, so_hieu, dieu, ngay_d)
        ctx.update(ls=pb, hien=hien, cuoi=cuoi, hd=hd)
    return tpl.TemplateResponse(request, "tra_cuu.html", ctx)


def _so_dieu_trong_tim(tim: str) -> str | None:
    """'điều 253', 'Điều 256a', '253' -> số Điều; chữ thường khác -> None (tìm theo nội dung)."""
    m = re.fullmatch(r"(?:điều\s*)?(\d+[a-zđ]?)\.?", (tim or "").strip(), re.IGNORECASE)
    return m.group(1).lower() if m else None


@router.get("/du-lieu", response_class=HTMLResponse)
def du_lieu(request: Request, so_hieu: str = "100/2015/QH13", ngay: str = "", tim: str = "", chi_sua: str = ""):
    """Xem cả bộ luật tại một ngày như một văn bản: mục lục Phần > Chương > Mục > Điều."""
    ngay_d = date.fromisoformat(ngay) if ngay else hom_nay()
    nhom: list[dict] = []
    tk = {"tong": 0, "da_sua": 0, "bai_bo": 0, "hien": 0}
    with db.ket_noi() as conn:
        co_bang = conn.execute("SELECT to_regclass('dieu_luat') AS t").fetchone()["t"]
        da_nap = co_bang and conn.execute("SELECT 1 FROM bo_luat WHERE so_hieu=%s", (so_hieu,)).fetchone()
        if da_nap:
            # Mỗi Điều: phiên bản hiệu lực tại ngày (hoặc bản cuối nếu đã hết/bãi bỏ) + số phiên bản
            rows = conn.execute(
                "SELECT DISTINCT ON (so_dieu) *, count(*) OVER (PARTITION BY so_dieu) AS so_pb,"
                " count(*) FILTER (WHERE loai = 'goc') OVER (PARTITION BY so_dieu) AS so_goc,"
                " (valid_from <= %(n)s AND (valid_to IS NULL OR %(n)s < valid_to)) AS hl_tai_ngay"
                " FROM dieu_luat WHERE so_hieu=%(s)s"
                " ORDER BY so_dieu, (valid_from <= %(n)s AND (valid_to IS NULL OR %(n)s < valid_to)) DESC,"
                " valid_from DESC, valid_to DESC NULLS FIRST",
                {"s": so_hieu, "n": ngay_d}).fetchall()
            from lawdata.doc.cay_dieu import khoa_so
            rows.sort(key=lambda r: khoa_so(r["so_dieu"]))
            hien = None
            m_so = _so_dieu_trong_tim(tim)
            for r in rows:
                tk["tong"] += 1
                tk["da_sua"] += r["so_pb"] > 1
                tk["bai_bo"] += (not r["hl_tai_ngay"]) and bool(r["lenh_ket_thuc"]) and r["lenh_ket_thuc"].get("loai_lenh") == "bai_bo"
                if chi_sua and r["so_pb"] <= 1:
                    continue
                if m_so:                      # gõ "điều 253" hoặc "253": tìm theo số Điều
                    if r["so_dieu"] != m_so:
                        continue
                elif tim and tim.lower() not in (r["tieu_de"] + "\n" + r["noi_dung"]).lower():
                    continue
                tk["hien"] += 1
                khoa = (r["phan"], r["chuong"], r["muc"])
                if hien is None or hien["khoa"] != khoa:
                    hien = {"khoa": khoa, "phan": r["phan"], "chuong": r["chuong"], "muc": r["muc"], "dieu": []}
                    nhom.append(hien)
                hien["dieu"].append(r)
    return tpl.TemplateResponse(request, "du_lieu.html", {
        "so_hieu": so_hieu, "ngay": ngay_d.isoformat(), "tim": tim, "chi_sua": chi_sua, "nhom": nhom, "tk": tk,
        "da_nap": bool(da_nap), "bo_luat": config.doc_nguon()["bo_luat"]})


@router.get("/kho", response_class=HTMLResponse)
def kho(request: Request, trang: int = 1):
    """Toàn cảnh kho: ảnh chụp hiện tại, nhật ký thay đổi (theo từng lần nạp/duyệt), dòng thời gian của luật."""
    hom = hom_nay()
    ctx = {"chua_tao": False, "bo_luat": [], "khac": {}, "nhat_ky": [], "dong_tg": [], "trang": trang}
    with db.ket_noi() as conn:
        if not conn.execute("SELECT to_regclass('su_kien') AS t").fetchone()["t"]:
            ctx["chua_tao"] = True
            return tpl.TemplateResponse(request, "kho.html", ctx)
        # 1. Ảnh chụp theo bộ luật
        ctx["bo_luat"] = conn.execute("""
            SELECT b.so_hieu, b.ten_ngan, b.ten,
              count(d.*) AS phien_ban,
              count(DISTINCT d.so_dieu) AS so_dieu,
              count(*) FILTER (WHERE d.loai = 'goc') AS goc,
              count(*) FILTER (WHERE d.loai = 'sua_doi') AS sua_doi,
              count(DISTINCT d.so_dieu) FILTER (WHERE d.loai = 'sua_doi') AS dieu_da_sua,
              count(*) FILTER (WHERE d.valid_from = d.valid_to) AS khoang_rong,
              count(DISTINCT d.so_dieu) FILTER (WHERE d.valid_from <= %(h)s AND (d.valid_to IS NULL OR %(h)s < d.valid_to)) AS hieu_luc_hom_nay,
              count(*) FILTER (WHERE d.valid_from > %(h)s) AS chua_hieu_luc,
              count(DISTINCT d.so_dieu) FILTER (WHERE d.valid_to IS NOT NULL AND d.lenh_ket_thuc->>'loai_lenh' = 'bai_bo'
                AND NOT EXISTS (SELECT 1 FROM dieu_luat s WHERE s.so_hieu = d.so_hieu AND s.so_dieu = d.so_dieu
                                AND s.valid_from >= d.valid_to AND s.hash <> d.hash)) AS bai_bo
            FROM bo_luat b LEFT JOIN dieu_luat d ON d.so_hieu = b.so_hieu
            GROUP BY b.so_hieu, b.ten_ngan, b.ten ORDER BY b.ngay_hieu_luc DESC, b.so_hieu""", {"h": hom}).fetchall()
        def dem(sql):
            return {r["k"]: r["n"] for r in conn.execute(sql).fetchall()}
        ctx["khac"] = {
            "Văn bản sửa đổi": dem("SELECT trang_thai_xu_ly k, count(*) n FROM van_ban_sua_doi GROUP BY 1"),
            "Chỉ dẫn": dem("SELECT trang_thai k, count(*) n FROM chi_dan WHERE NOT la_cha GROUP BY 1"),
            "Đề xuất": dem("SELECT trang_thai k, count(*) n FROM de_xuat GROUP BY 1"),
            "Nghị quyết HĐTP": dem("SELECT trang_thai_xu_ly k, count(*) n FROM nghi_quyet_hdtp GROUP BY 1"),
            "Hướng dẫn (Điều)": dem("SELECT CASE WHEN can_ra_soat THEN 'cần rà soát' ELSE trang_thai END k, count(*) n FROM huong_dan GROUP BY 1"),
            "Văn bản hợp nhất": dem("SELECT 'đã đối chiếu' k, count(*) n FROM van_ban_hop_nhat"),
            "Án lệ": dem("SELECT trang_thai k, count(*) n FROM an_le GROUP BY 1"),
            "Sự kiện cho tầng 2": dem("SELECT loai k, count(*) n FROM su_kien GROUP BY 1"),
        }
        # 2. Nhật ký: gom sự kiện theo lần thao tác (cùng giây, cùng loại, cùng văn bản nguồn)
        co = 40
        ctx["nhat_ky"] = conn.execute("""
            WITH sk AS (
              SELECT s.id, s.tao_luc, s.loai, s.bang,
                     coalesce(d.so_hieu, h.so_hieu) AS dich,
                     coalesce(d.so_dieu, h.so_dieu) AS so_dieu,
                     CASE WHEN s.loai = 'them_phien_ban' THEN coalesce(d.nguon_thay_doi, h.nguon_thay_doi)->-1->>'so_hieu'
                          ELSE coalesce(d.lenh_ket_thuc, h.lenh_ket_thuc)->>'so_hieu' END AS nguon,
                     CASE WHEN s.loai = 'them_phien_ban' THEN coalesce(d.nguon_thay_doi, h.nguon_thay_doi)->-1->>'loai_lenh'
                          ELSE coalesce(d.lenh_ket_thuc, h.lenh_ket_thuc)->>'loai_lenh' END AS loai_lenh,
                     coalesce(d.nguoi_duyet, h.nguoi_duyet) AS nguoi
              FROM su_kien s
              LEFT JOIN dieu_luat d ON s.bang = 'dieu_luat' AND d.hash = s.hash
              LEFT JOIN huong_dan h ON s.bang = 'huong_dan' AND h.hash = s.hash)
            SELECT date_trunc('second', tao_luc) AS luc, bang, dich, nguon,
                   max(nguoi) FILTER (WHERE loai = 'them_phien_ban') AS nguoi,
                   count(*) FILTER (WHERE loai = 'them_phien_ban') AS them,
                   count(*) FILTER (WHERE loai = 'doi_hieu_luc' AND loai_lenh = 'bai_bo') AS bai_bo,
                   count(*) FILTER (WHERE loai = 'doi_hieu_luc' AND coalesce(loai_lenh, '') <> 'bai_bo') AS dong,
                   (array_agg(DISTINCT so_dieu))[1:12] AS mau_dieu, count(DISTINCT so_dieu) AS so_dieu,
                   min(id) AS id_dau, max(id) AS id_cuoi
            FROM sk GROUP BY 1, 2, 3, 4 ORDER BY max(id) DESC
            LIMIT %s OFFSET %s""", (co + 1, (max(1, trang) - 1) * co)).fetchall()
        ctx["con_trang_sau"] = len(ctx["nhat_ky"]) > co
        ctx["nhat_ky"] = ctx["nhat_ky"][:co]
        # 3. Dòng thời gian của luật: mỗi mốc ngày, văn bản nào làm đổi bao nhiêu Điều
        ctx["dong_tg"] = conn.execute("""
            SELECT ngay, so_hieu, string_agg(DISTINCT nguon, ', ') AS nguon,
                   count(*) FILTER (WHERE kieu = 'mo') AS mo, count(*) FILTER (WHERE kieu = 'bai_bo') AS bai_bo
            FROM (
              SELECT valid_from AS ngay, so_hieu, nguon_thay_doi->-1->>'so_hieu' AS nguon, 'mo' AS kieu
              FROM dieu_luat WHERE loai = 'sua_doi'
              UNION ALL
              SELECT valid_to, so_hieu, lenh_ket_thuc->>'so_hieu', 'bai_bo'
              FROM dieu_luat WHERE lenh_ket_thuc->>'loai_lenh' = 'bai_bo'
              UNION ALL
              SELECT valid_from, so_hieu, 'bản gốc', 'goc' FROM dieu_luat WHERE loai = 'goc' AND valid_from = (
                SELECT ngay_hieu_luc FROM bo_luat b WHERE b.so_hieu = dieu_luat.so_hieu)
            ) x GROUP BY ngay, so_hieu ORDER BY ngay, so_hieu""").fetchall()
        ten_ngan = {r["so_hieu"]: r["ten_ngan"] for r in ctx["bo_luat"]}
        ctx["ten_ngan"] = ten_ngan
    ctx["hom_nay_s"] = hom.isoformat()
    return tpl.TemplateResponse(request, "kho.html", ctx)


@lru_cache(maxsize=8)
def _phan_tich_file_bo_luat(so_hieu: str):
    """Đọc + tách một bộ luật từ file (giống hệt pipeline A), lưu đệm để trang Soi chạy nhanh."""
    from lawdata.doc.doc_file import _dong_docx
    from lawdata.nap.bo_luat import cat_than, doc_ngay_hieu_luc
    from lawdata.doc.cay_dieu import phan_tich_van_ban
    from lawdata.doc.doc_file import doc_dong
    cfg = config.tim("bo_luat", so_hieu)
    path = config.duong_dan(cfg["file"])
    tho = _dong_docx(path)                      # paragraph thô trong file Word, chưa chuẩn hóa
    dong = doc_dong(path)                       # sau chuẩn hóa 3.1 (bỏ dòng rỗng, gộp khoảng trắng, NFC)
    cfg["ngay_hieu_luc"] = doc_ngay_hieu_luc(dong)
    bd, kt = cat_than(dong)
    ds = phan_tich_van_ban(dong[bd:kt], bd)
    return cfg, path, tho, dong, bd, kt, ds


def _loai_dong(s: str, trong_dieu: bool, trong_khoan: bool) -> str:
    from lawdata.doc.cay_dieu import RE_CHUONG, RE_DIEM, RE_DIEU, RE_KHOAN, RE_MUC, RE_PHAN
    if RE_PHAN.match(s):
        return "Phần"
    if RE_CHUONG.match(s):
        return "Chương"
    if RE_MUC.match(s):
        return "Mục"
    if RE_DIEU.match(s):
        return "Điều"
    if trong_dieu and RE_KHOAN.match(s):
        return "Khoản"
    if trong_khoan and RE_DIEM.match(s):
        return "Điểm"
    return "Dòng tiếp"


@router.get("/soi", response_class=HTMLResponse)
def soi(request: Request, so_hieu: str = "100/2015/QH13", dieu: str = "3"):
    """Hành trình của một Điều: file Word -> dòng -> nhận dạng -> cây -> noi_dung + hash -> dòng trong dieu_luat."""
    from lawdata.doc.cay_dieu import tuan_tu_hoa
    from lawdata.doc.chuan_hoa import chuan_hoa, tinh_hash
    ctx = {"so_hieu": so_hieu, "dieu": dieu, "bo_luat": config.doc_nguon()["bo_luat"], "loi": "", "da_nap": set()}
    # Trang này soi dữ liệu ĐÃ NẠP: bộ luật chưa có trong DB thì không hiện kết quả.
    with db.ket_noi() as conn:
        if conn.execute("SELECT to_regclass('bo_luat') AS t").fetchone()["t"]:
            ctx["da_nap"] = {r["so_hieu"] for r in conn.execute("SELECT so_hieu FROM bo_luat").fetchall()}
    if so_hieu not in ctx["da_nap"]:
        ctx["loi"] = (f"Bộ luật {so_hieu} chưa được nạp vào DB này nên chưa có gì để soi. "
                      "Nạp ở trang Nạp văn bản rồi quay lại.")
        ctx["chua_nap"] = True
        return tpl.TemplateResponse(request, "soi.html", ctx)
    try:
        cfg, path, tho, dong, bd, kt, ds = _phan_tich_file_bo_luat(so_hieu)
    except Exception as e:  # noqa: BLE001
        ctx["loi"] = f"Không đọc được file: {e}"
        return tpl.TemplateResponse(request, "soi.html", ctx)
    vt = next((i for i, x in enumerate(ds) if x.dieu.so == dieu), None)
    if vt is None:
        ctx["loi"] = f"File không có Điều {dieu} (bộ luật gốc có {len(ds)} Điều, đánh số 1..{len(ds)})."
        return tpl.TemplateResponse(request, "soi.html", ctx)
    x = ds[vt]
    dong_bd = x.dong
    dong_kt = ds[vt + 1].dong if vt + 1 < len(ds) else kt
    # lùi lên để thấy cả tiêu đề Phần/Chương/Mục đứng ngay trước Điều
    lui = dong_bd
    while lui > bd and _loai_dong(dong[lui - 1], False, False) in ("Phần", "Chương", "Mục") or (
            lui > bd and lui - 1 >= 0 and dong[lui - 1].isupper() and not dong[lui - 1].startswith("Điều")):
        lui -= 1
        if dong_bd - lui > 6:
            break
    cac_dong = []
    trong_dieu = trong_khoan = False
    for i in range(lui, dong_kt):
        s = dong[i]
        loai = _loai_dong(s, trong_dieu, trong_khoan)
        if loai == "Điều":
            trong_dieu, trong_khoan = True, False
        elif loai == "Khoản":
            trong_khoan = True
        elif loai in ("Phần", "Chương", "Mục"):
            trong_dieu = trong_khoan = False
        if i < dong_bd:
            loai = loai if loai in ("Phần", "Chương", "Mục") else "Tiêu đề Phần/Chương/Mục"
        cac_dong.append({"so": i + 1, "loai": loai, "chu": s})
    # dòng thô trong Word tương ứng (trước chuẩn hóa) để thấy bước chuẩn hóa làm gì
    tieu_de_dong = dong[dong_bd]
    tho_sach = [t for t in tho if t.strip()]
    k = next((i for i, t in enumerate(tho_sach) if " ".join(t.split()) == tieu_de_dong or t.strip().startswith(f"Điều {dieu}.")), None)
    tho_mau = tho_sach[k:k + min(8, dong_kt - dong_bd)] if k is not None else []
    nd = tuan_tu_hoa(x.dieu)
    hl = cfg["ngay_hieu_luc"]
    chuoi_hash = "|".join([so_hieu, dieu, "goc", hl.isoformat(), chuan_hoa(nd)])
    hash_tinh = tinh_hash(so_hieu, dieu, "goc", hl, nd)
    with db.ket_noi() as conn:
        co_bang = conn.execute("SELECT to_regclass('dieu_luat') AS t").fetchone()["t"]
        hang_db = conn.execute("SELECT * FROM dieu_luat WHERE so_hieu=%s AND so_dieu=%s ORDER BY valid_from, valid_to NULLS LAST",
                               (so_hieu, dieu)).fetchall() if co_bang else []
    ctx.update(file=path.name, kich_thuoc=path.stat().st_size // 1024, tong_dong=len(dong), tong_dieu=len(ds),
               cac_dong=cac_dong, tho_mau=tho_mau, cay=x.dieu, phan=x.phan, chuong=x.chuong, muc=x.muc,
               noi_dung=nd, chuoi_hash=chuoi_hash, hash_tinh=hash_tinh, hl=hl, hang_db=hang_db,
               dieu_truoc=ds[vt - 1].dieu.so if vt > 0 else None, dieu_sau=ds[vt + 1].dieu.so if vt + 1 < len(ds) else None)
    return tpl.TemplateResponse(request, "soi.html", ctx)


@router.get("/goc", response_class=HTMLResponse)
def van_ban_goc(request: Request, so_hieu: str, dieu: str = "", tim: str = "", vt: str = ""):
    """Hiển thị văn bản gốc từ file_goc trong DB; đánh dấu và cuộn tới Điều, vị trí chỉ dẫn hoặc câu được chỉ định."""
    with db.ket_noi() as conn:
        co_bang = conn.execute("SELECT to_regclass('bo_luat') AS t").fetchone()["t"]
        vb = VBG.lay_file_goc(conn, so_hieu) if co_bang else None
    if vb is None:
        return tpl.TemplateResponse(request, "goc.html", {"vb": None, "so_hieu": so_hieu})
    doan = VBG.doc_doan(vb["file_goc"])
    vung, mo_ta, khong_thay = None, "", False
    if dieu:
        vung = VBG.vung_dieu(doan, dieu)
        mo_ta = f"Điều {dieu}"
    elif vt:
        vung = VBG.vung_vi_tri(doan, vt)
        mo_ta = vt
        if vung is None and tim:          # dự phòng: tìm theo chữ của câu dẫn
            vung = VBG.vung_cau(doan, tim)
    elif tim:
        vung = VBG.vung_cau(doan, tim)
        mo_ta = f"câu “{tim[:90]}{'…' if len(tim) > 90 else ''}”"
    if (dieu or tim) and vung is None:
        khong_thay = True
    hl = set(range(*vung)) if vung else set()
    return tpl.TemplateResponse(request, "goc.html", {
        "vb": vb, "so_hieu": so_hieu, "doan": doan, "hl": hl, "vung": vung, "mo_ta": mo_ta,
        "khong_thay": khong_thay, "kich_thuoc": len(vb["file_goc"]) // 1024})


@router.get("/goc/tai")
def tai_van_ban_goc(so_hieu: str):
    """Tải nguyên file Word gốc đã lưu trong DB."""
    with db.ket_noi() as conn:
        vb = VBG.lay_file_goc(conn, so_hieu)
    if vb is None:
        return HTMLResponse("Văn bản chưa có trong DB", 404)
    return Response(vb["file_goc"], media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(vb['ten_file'])}"})


BANG_XEM = {
    "bo_luat": "so_hieu", "dieu_luat": "so_hieu, so_dieu, valid_from", "van_ban_sua_doi": "ngay_hieu_luc",
    "chi_dan": "so_hieu_nguon, thu_tu", "de_xuat": "id", "nghi_quyet_hdtp": "so_hieu",
    "huong_dan": "so_hieu, so_dieu, valid_from", "an_le": "so_hieu", "van_ban_hop_nhat": "so_hieu", "su_kien": "id",
}


def _o(v) -> str:
    """Hiển thị gọn một ô: bỏ bytea, cắt chữ dài, JSON viết gọn."""
    if v is None:
        return "∅"
    if isinstance(v, (bytes, memoryview)):
        return f"[file {len(bytes(v)) // 1024} KB]"
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    s = str(v)
    return s if len(s) <= 220 else s[:220] + f"… (+{len(s) - 220} ký tự)"


@router.get("/bang", response_class=HTMLResponse)
def xem_bang(request: Request, ten: str = "dieu_luat", trang: int = 1, loc: str = ""):
    """Duyệt thô một bảng, có phân trang và lọc chữ đơn giản trên mọi cột chữ."""
    if ten not in BANG_XEM:
        return HTMLResponse("Bảng không hợp lệ", 400)
    co = 50
    with db.ket_noi() as conn:
        if not conn.execute("SELECT to_regclass(%s) AS t", (ten,)).fetchone()["t"]:
            return tpl.TemplateResponse(request, "bang.html", {"ten": ten, "cot": [], "hang": [], "tong": 0, "trang": 1,
                                                                "so_trang": 1, "loc": loc, "ds_bang": list(BANG_XEM)})
        cot = [r["column_name"] for r in conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name=%s ORDER BY ordinal_position", (ten,))]
        where, tham = "", []
        if loc:
            where = " WHERE " + " OR ".join(f"{c}::text ILIKE %s" for c in cot if c not in ("file_goc",))
            tham = [f"%{loc}%"] * (len([c for c in cot if c != "file_goc"]))
        tong = conn.execute(f"SELECT count(*) AS n FROM {ten}{where}", tham).fetchone()["n"]
        so_trang = max(1, (tong + co - 1) // co)
        trang = min(max(1, trang), so_trang)
        hang = conn.execute(f"SELECT * FROM {ten}{where} ORDER BY {BANG_XEM[ten]} LIMIT {co} OFFSET {(trang - 1) * co}",
                            tham).fetchall()
    hang = [[_o(r[c]) for c in cot] for r in hang]
    return tpl.TemplateResponse(request, "bang.html", {"ten": ten, "cot": cot, "hang": hang, "tong": tong,
                                                        "trang": trang, "so_trang": so_trang, "loc": loc,
                                                        "ds_bang": list(BANG_XEM)})


@router.get("/dieu-luat", response_class=HTMLResponse)
def dieu_luat(request: Request, so_hieu: str = "100/2015/QH13", dieu: str = "", ngay: str = "", tim: str = "",
              chi_sua: str = "", tab: str = "noi_dung"):
    """Trang gộp: mục lục bộ luật (trái) + Điều đang chọn (phải) với tab Nội dung & lịch sử / Từ file đến tầng 1."""
    ctx = dict(du_lieu(request, so_hieu=so_hieu, ngay=ngay, tim=tim, chi_sua=chi_sua).context)
    if not dieu and _so_dieu_trong_tim(tim):
        dieu = _so_dieu_trong_tim(tim)          # tìm theo số Điều thì mở luôn Điều đó
    if tab not in ("noi_dung", "lich_su", "soi"):
        tab = "noi_dung"
    ctx.update(dieu=dieu, tab=tab, gop=True)
    if dieu and ctx["da_nap"]:
        if tab == "soi":
            ctx.update({k: v for k, v in soi(request, so_hieu=so_hieu, dieu=dieu).context.items()
                        if k not in ("request", "bo_luat", "so_hieu", "dieu")})
            # phiên bản đang hiệu lực tại ngày chọn: nếu là bản sửa đổi thì vẽ thêm cây của nó
            from lawdata.doc.cay_dieu import phan_tich_dieu
            with db.ket_noi() as conn:
                hien_pb = truy_van.lay_dieu(conn, so_hieu, dieu, date.fromisoformat(ctx["ngay"]))
            ctx["hien_pb"] = hien_pb
            ctx["cay_hien"] = (phan_tich_dieu(dieu, hien_pb["tieu_de"], hien_pb["noi_dung"])
                               if hien_pb and hien_pb["loai"] == "sua_doi" else None)
        else:
            ctx.update({k: v for k, v in tra_cuu(request, so_hieu=so_hieu, dieu=dieu, ngay=ngay).context.items()
                        if k not in ("request", "bo_luat", "so_hieu", "dieu", "ngay")})
    return tpl.TemplateResponse(request, "dieu_luat.html", ctx)
