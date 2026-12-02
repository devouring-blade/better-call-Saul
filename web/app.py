"""Trang web duyệt và tra cứu (chạy trên máy, chỉ nghe 127.0.0.1).

  python -m web.app                 # DB chính, http://127.0.0.1:8000
  python -m web.app --db thu        # DB thử

Trang web chỉ gọi lại đúng các hàm của bản dòng lệnh (lawdata.*), nên kết quả hai cách như nhau.
"""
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

from lawdata.nen import config, db, quan_tri
from lawdata.truy_van import truy_van
from lawdata.doc import vi_tri as VT
from lawdata.duyet import duyet as D
from lawdata.nen.thoi_gian import hom_nay

GOC = Path(__file__).resolve().parent
app = FastAPI(title="Hệ thống dữ liệu luật theo thời gian")


_ngay_da_kiem = None


@app.middleware("http")
async def _trang_thai_hom_nay(request: Request, call_next):
    """Sang ngày mới thì tự chạy job cập nhật trang_thai (một lần mỗi ngày) trước khi hiện trang."""
    global _ngay_da_kiem
    if _ngay_da_kiem != hom_nay() and not request.url.path.startswith("/static"):
        from lawdata.truy_van.job_trang_thai import dam_bao_hom_nay
        try:
            with db.ket_noi() as conn:
                dam_bao_hom_nay(conn)
            _ngay_da_kiem = hom_nay()
        except Exception:  # noqa: BLE001 — DB chưa tạo bảng: trang Tổng quan sẽ hướng dẫn tạo
            pass
    return await call_next(request)


app.mount("/static", StaticFiles(directory=GOC / "static"), name="static")
tpl = Jinja2Templates(directory=GOC / "templates")
tpl.env.globals["ten_db"] = lambda: db.ten_db()
tpl.env.globals["hom_nay"] = lambda: hom_nay()
def _khoang(r) -> str:
    """Khoảng hiệu lực viết rõ: '01/01/2018 → 01/07/2025' hoặc '01/01/2018 → nay (chưa có mốc kết thúc)'."""
    bd = r["valid_from"].strftime("%d/%m/%Y")
    if r["valid_to"] is None:
        return f"{bd} → nay (chưa có mốc kết thúc)"
    if r["valid_to"] == r["valid_from"]:
        return f"{bd} → {bd} (khoảng rỗng: bị sửa ngay ngày có hiệu lực)"
    return f"{bd} → {r['valid_to'].strftime('%d/%m/%Y')} (hết hiệu lực từ ngày này)"


tpl.env.globals["khoang"] = _khoang
# số phiên bản CSS theo thời điểm sửa file, để trình duyệt không dùng bản cũ đã lưu đệm
tpl.env.globals["phien_ban_css"] = lambda: int((GOC / "static" / "style.css").stat().st_mtime)


# ---------------- tiện ích ----------------
def _tach_tu(s: str) -> list[str]:
    return re.findall(r"\s+|[^\s]+", s)


def diff_dong(cu: str, moi: str) -> tuple[str, str]:
    """Diff mức từ trong một dòng: trả (html cũ, html mới)."""
    a, b = _tach_tu(cu), _tach_tu(moi)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    x, y = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        A, B = html.escape("".join(a[i1:i2])), html.escape("".join(b[j1:j2]))
        if op == "equal":
            x.append(A); y.append(B)
        else:
            if A:
                x.append(f"<del>{A}</del>")
            if B:
                y.append(f"<ins>{B}</ins>")
    return "".join(x), "".join(y)


def diff_hai_cot(cu: str | None, moi: str | None, ten_trai: str = "Phiên bản hiện tại",
                 ten_phai: str = "Đề xuất") -> Markup:
    """Bảng diff hai cột theo dòng, trong dòng đổi tô theo từ."""
    a = (cu or "").split("\n") if cu else []
    b = (moi or "").split("\n") if moi else []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    hang = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                t = html.escape(a[i1 + k])
                hang.append(f'<tr><td class="eq">{t}</td><td class="eq">{t}</td></tr>')
        elif op == "replace" and (i2 - i1) == (j2 - j1):
            for k in range(i2 - i1):
                x, y = diff_dong(a[i1 + k], b[j1 + k])
                hang.append(f'<tr><td class="old">{x}</td><td class="new">{y}</td></tr>')
        else:
            n = max(i2 - i1, j2 - j1)
            for k in range(n):
                x = f'<del>{html.escape(a[i1 + k])}</del>' if i1 + k < i2 else ""
                y = f'<ins>{html.escape(b[j1 + k])}</ins>' if j1 + k < j2 else ""
                hang.append(f'<tr><td class="{"old" if x else "empty"}">{x}</td>'
                            f'<td class="{"new" if y else "empty"}">{y}</td></tr>')
    return Markup(f"<table class='diff'><thead><tr><th>{html.escape(ten_trai)}</th><th>{html.escape(ten_phai)}</th></tr></thead><tbody>"
                  + "".join(hang) + "</tbody></table>")


def _chay(ham, *args) -> str:
    """Chạy một lệnh CLI và gom output để hiện trên trang."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        try:
            ham(list(args))
        except SystemExit:
            pass
        except Exception as e:  # noqa: BLE001
            print(f"LỖI: {type(e).__name__}: {e}")
    return buf.getvalue()


def _ten_nguoi_duyet() -> str:
    """Người duyệt = tài khoản Windows đang đăng nhập (đổi được bằng biến môi trường DULIEU_NGUOI_DUYET)."""
    import getpass
    import os
    return os.environ.get("DULIEU_NGUOI_DUYET") or getpass.getuser()


NGUOI_DUYET = _ten_nguoi_duyet()
tpl.env.globals["nguoi_duyet"] = NGUOI_DUYET


def _nguoi(request: Request | None = None) -> str:
    return NGUOI_DUYET


# ---------------- trang ----------------
@app.get("/", response_class=HTMLResponse)
def tong_quan(request: Request):
    from lawdata.cong.chung import danh_sach
    so_dong = quan_tri.dem_dong()
    chua_tao = any(v < 0 for v in so_dong.values())
    bo_luat, vb, nq, tk_xn, day_du = {}, {}, {}, None, None
    if not chua_tao:
        with db.ket_noi() as conn:
            bo_luat = {r["so_hieu"]: r for r in conn.execute(
                "SELECT b.so_hieu, b.ten, b.ngay_hieu_luc, (SELECT count(*) FROM dieu_luat d WHERE d.so_hieu=b.so_hieu) AS n"
                " FROM bo_luat b").fetchall()}
            vb = {r["so_hieu"]: r for r in conn.execute(
                "SELECT v.so_hieu, v.trang_thai_xu_ly,"
                " (SELECT count(*) FROM chi_dan c WHERE c.so_hieu_nguon=v.so_hieu AND NOT c.la_cha) AS n_cd,"
                " (SELECT count(*) FROM chi_dan c WHERE c.so_hieu_nguon=v.so_hieu AND c.trang_thai IN ('khong_nhan_dien','loi')) AS n_loi,"
                " (SELECT count(*) FROM de_xuat x WHERE x.so_hieu_nguon=v.so_hieu AND x.trang_thai='cho_duyet') AS n_cho"
                " FROM van_ban_sua_doi v").fetchall()}
            nq = {r["so_hieu"]: r for r in conn.execute(
                "SELECT n.so_hieu, n.trang_thai_xu_ly,"
                " (SELECT count(*) FROM de_xuat x WHERE x.so_hieu_nguon=n.so_hieu AND x.trang_thai='cho_duyet') AS n_cho"
                " FROM nghi_quyet_hdtp n").fetchall()}
            from lawdata.duyet import xac_nhan as XN
            from lawdata.kiem_chung import do_day_du as DD
            tk_xn = XN.thong_ke(conn)
            day_du = {"vbhn": DD.tu_vbhn(conn, DD._da_khai_bao()), "data_raw": DD.tu_data_raw(),
                      "so_tra": DD.tu_so_tra(DD.hom_nay())}
    return tpl.TemplateResponse(request, "tong_quan.html", {
        "so_dong": so_dong, "chua_tao": chua_tao, "cfg_bo_luat": config.doc_nguon()["bo_luat"],
        "bo_luat": bo_luat, "ds_vb": danh_sach(), "ds_nq_sua": danh_sach("nghi_quyet_hdtp_sua_doi"), "vb": vb, "nq": nq,
        "cfg_nq": config.doc_nguon()["nghi_quyet_hdtp"], "cfg_vbhn": config.doc_nguon()["van_ban_hop_nhat"],
        "nguoi": _nguoi(request), "tk_xn": tk_xn, "day_du": day_du})


@app.post("/chay", response_class=HTMLResponse)
def chay(request: Request, lenh: str = Form(...), so_hieu: str = Form(""), xem_truoc: str = Form(""),
         dong_y: str = Form("")):
    from lawdata import dung_lai
    from lawdata.cong import chung
    from lawdata.truy_van import job_trang_thai
    # Nút nạp trên trang Tổng quan -> cổng nạp (lawdata/cong/chung.py), cùng hàm với lệnh python -m lawdata.cong
    cong = {"nap_bo_luat": "bo_luat", "xu_ly_sua_doi": "sua_doi", "nap_hdtp": "huong_dan"}.get(lenh)
    if cong == "sua_doi" and any(v["so_hieu"] == so_hieu for v in config.doc_nguon().get("nghi_quyet_hdtp_sua_doi") or []):
        cong = "huong_dan"  # nghị quyết sửa nghị quyết đi qua cổng hướng dẫn
    if lenh == "tao_bang":
        out = _chay(quan_tri.main, "tao_bang")
    elif cong:
        def _nap(_args):
            try:
                return chung.nap(cong, so_hieu, tat_ca=not so_hieu, xem_truoc=bool(xem_truoc))
            except chung.LoiCong as e:
                print(f"LỖI: {e}")
        out = _chay(_nap)
    elif lenh == "job_trang_thai":
        out = _chay(job_trang_thai.main)
    elif lenh == "dung_lai":
        out = _chay(dung_lai.main, "--dong-y") if dong_y else "Chưa đánh dấu xác nhận nên không dựng lại."
    elif lenh == "dung_lai_tiep":
        out = _chay(dung_lai.main, "--tiep")
    else:
        out = f"Lệnh không hỗ trợ: {lenh}"
    return tpl.TemplateResponse(request, "ket_qua_lenh.html", {"lenh": lenh, "so_hieu": so_hieu, "out": out,
                                                                "xem_truoc": bool(xem_truoc)})


@app.get("/hang-cho", response_class=HTMLResponse)
def hang_cho(request: Request, nguon: str = "", bang: str = "", thong_bao: str = ""):
    sql = "SELECT * FROM de_xuat WHERE trang_thai='cho_duyet'"
    tham = []
    if nguon:
        sql += " AND so_hieu_nguon=%s"; tham.append(nguon)
    if bang:
        sql += " AND bang_dich=%s"; tham.append(bang)
    with db.ket_noi() as conn:
        ds = conn.execute(sql + " ORDER BY valid_from, id LIMIT 1000", tham).fetchall()
        nguon_ds = conn.execute("SELECT so_hieu_nguon, count(*) n FROM de_xuat WHERE trang_thai='cho_duyet'"
                                " GROUP BY 1 ORDER BY 1").fetchall()
    return tpl.TemplateResponse(request, "hang_cho.html", {"ds": ds, "nguon": nguon, "nguon_ds": nguon_ds,
                                                            "thong_bao": thong_bao})


@app.post("/hang-cho/duyet")
async def duyet_hang_loat(request: Request):
    """Duyệt hàng loạt các đề xuất được tick (theo thứ tự ngày hiệu lực)."""
    form = await request.form()
    ids = sorted({int(x) for x in form.getlist("id")})
    nguon = form.get("nguon", "")
    ok, loi = 0, []
    with db.ket_noi() as conn:
        thu_tu = [r["id"] for r in conn.execute(
            "SELECT id FROM de_xuat WHERE id = ANY(%s) AND trang_thai='cho_duyet' ORDER BY valid_from, id",
            (ids,)).fetchall()] if ids else []
        for i in thu_tu:
            try:
                D.duyet(conn, i, NGUOI_DUYET)
                ok += 1
            except D.LoiDuyet as e:
                loi.append(f"#{i}: {e}")
    tb = (f"Đã duyệt {ok} đề xuất." + (f" Lỗi {len(loi)}: " + "; ".join(loi[:5]) if loi else "")) if ids else "Chưa chọn đề xuất nào."
    return RedirectResponse(f"/hang-cho?nguon={quote(nguon)}&thong_bao={quote(tb)}", status_code=303)


@app.get("/de-xuat/{id}", response_class=HTMLResponse)
def xem_de_xuat(request: Request, id: int, thong_bao: str = ""):
    with db.ket_noi() as conn:
        dx = conn.execute("SELECT * FROM de_xuat WHERE id=%s", (id,)).fetchone()
        if not dx:
            return HTMLResponse("Không có đề xuất này", 404)
        ke = conn.execute("SELECT id FROM de_xuat WHERE trang_thai='cho_duyet' AND so_hieu_nguon=%s AND id<>%s"
                          " ORDER BY valid_from, id LIMIT 1", (dx["so_hieu_nguon"], id)).fetchone()
    diff = diff_hai_cot(dx["noi_dung_cu"], dx["noi_dung_de_xuat"])
    td = diff_dong(dx["tieu_de_cu"] or "", dx["tieu_de_de_xuat"] or "") if dx["tieu_de_cu"] != dx["tieu_de_de_xuat"] else None
    return tpl.TemplateResponse(request, "de_xuat.html", {"dx": dx, "diff": diff, "td": td, "ke": ke,
                                                           "thong_bao": thong_bao, "nguoi": _nguoi(request),
                                                           "mo_ta": VT.mo_ta})


def _ke_tiep(conn, id: int):
    return conn.execute("SELECT x.id FROM de_xuat x JOIN de_xuat y ON y.id=%s WHERE x.trang_thai='cho_duyet'"
                        " AND x.id<>y.id AND x.so_hieu_nguon=y.so_hieu_nguon"
                        " ORDER BY x.valid_from, x.id LIMIT 1", (id,)).fetchone()


def _ve(id: int, tb: str, tiep: bool, ke) -> RedirectResponse:
    if tiep and ke and not tb.startswith("LỖI"):
        return RedirectResponse(f"/de-xuat/{ke['id']}?thong_bao={quote(tb)}", status_code=303)
    return RedirectResponse(f"/de-xuat/{id}?thong_bao={quote(tb)}", status_code=303)


@app.post("/de-xuat/{id}/duyet")
def duyet_de_xuat(id: int, tiep: str = Form("")):
    with db.ket_noi() as conn:
        try:
            D.duyet(conn, id, NGUOI_DUYET)
            tb = f"Đã duyệt #{id}."
        except D.LoiDuyet as e:
            tb = f"LỖI: {e}"
        ke = _ke_tiep(conn, id)
    return _ve(id, tb, bool(tiep), ke)


@app.post("/de-xuat/{id}/tu-choi")
def tu_choi_de_xuat(id: int, ly_do: str = Form(...), tiep: str = Form("")):
    with db.ket_noi() as conn:
        try:
            D.tu_choi(conn, id, NGUOI_DUYET, ly_do)
            tb = f"Đã từ chối #{id}."
        except D.LoiDuyet as e:
            tb = f"LỖI: {e}"
        ke = _ke_tiep(conn, id)
    return _ve(id, tb, bool(tiep), ke)


# ---------------- xác nhận quyết định máy tự đưa ra (chay_thu) ----------------
@app.get("/xac-nhan", response_class=HTMLResponse)
def trang_xac_nhan(request: Request, nguon: str = "", thong_bao: str = ""):
    from lawdata.duyet import xac_nhan as XN
    with db.ket_noi() as conn:
        tk = XN.thong_ke(conn)
        ds = XN.ds_de_xuat(conn, nguon)[:500]
        nhap_tay = XN.ds_nhap_tay(conn)
        nguon_ds = conn.execute("SELECT so_hieu_nguon, count(*) n FROM de_xuat WHERE trang_thai IN ('da_duyet','tu_choi')"
                                " AND nguoi_duyet = ANY(%s) GROUP BY 1 ORDER BY 1", (list(XN.NGUOI_TU_DONG),)).fetchall()
    return tpl.TemplateResponse(request, "xac_nhan.html", {"tk": tk, "ds": ds, "nhap_tay": nhap_tay, "nguon": nguon,
                                                            "nguon_ds": nguon_ds, "thong_bao": thong_bao})


@app.post("/xac-nhan")
async def xac_nhan_hang_loat(request: Request):
    from lawdata.duyet import xac_nhan as XN
    form = await request.form()
    ids = [int(x) for x in form.getlist("id")]
    cds = [int(x) for x in form.getlist("chi_dan")]
    ok, loi = 0, []
    with db.ket_noi() as conn:
        for i in ids:
            try:
                XN.xac_nhan(conn, i, NGUOI_DUYET); ok += 1
            except XN.LoiXacNhan as e:
                loi.append(f"#{i}: {e}")
        for i in cds:
            try:
                XN.xac_nhan_nhap_tay(conn, i, NGUOI_DUYET); ok += 1
            except XN.LoiXacNhan as e:
                loi.append(f"chỉ dẫn #{i}: {e}")
    tb = f"Đã xác nhận {ok} mục." + (f" LỖI {len(loi)}: " + "; ".join(loi[:5]) if loi else "")
    return RedirectResponse(f"/xac-nhan?nguon={quote(form.get('nguon', ''))}&thong_bao={quote(tb)}", status_code=303)


@app.post("/de-xuat/{id}/xac-nhan")
def xac_nhan_mot(id: int, ly_do: str = Form(""), khong_dong_y: str = Form("")):
    from lawdata.duyet import xac_nhan as XN
    with db.ket_noi() as conn:
        try:
            if khong_dong_y:
                XN.khong_dong_y(conn, id, NGUOI_DUYET, ly_do)
                tb = f"Đã lưu ý kiến không đồng ý với #{id}. Dựng lại kho (trang Tổng quan) để áp quyết định mới."
            else:
                XN.xac_nhan(conn, id, NGUOI_DUYET)
                tb = f"Đã xác nhận #{id}."
        except XN.LoiXacNhan as e:
            tb = f"LỖI: {e}"
        ke = conn.execute("SELECT x.id FROM de_xuat x JOIN de_xuat y ON y.id=%s WHERE x.nguoi_duyet = ANY(%s)"
                          " AND x.trang_thai IN ('da_duyet','tu_choi') AND x.so_hieu_nguon=y.so_hieu_nguon AND x.id<>y.id"
                          " ORDER BY x.valid_from, x.id LIMIT 1", (id, list(XN.NGUOI_TU_DONG))).fetchone()
    return _ve(id, tb, True, ke)


# ---------------- chấm liên kết hướng dẫn -> Điều luật ----------------
@app.get("/lien-ket", response_class=HTMLResponse)
def trang_lien_ket(request: Request, thong_bao: str = ""):
    from lawdata.kiem_chung import lien_ket as LK
    from lawdata.truy_van import truy_van as TV
    da_xem = LK.doc_da_xem()
    with db.ket_noi() as conn:
        kq = LK.cham(conn)
        ds = LK.mau(LK.tat_ca_lien_ket(conn))
        noi_dung_hd = {}
        for x in ds:
            h, t = x["huong_dan"], x["dich"]
            if h["hash"] not in noi_dung_hd:
                noi_dung_hd[h["hash"]] = conn.execute("SELECT noi_dung FROM huong_dan WHERE hash=%s", (h["hash"],)).fetchone()["noi_dung"]
            # bản Điều luật tại ngày hướng dẫn có hiệu lực; chưa có (C03) thì bản hiện hành
            d = TV.lay_dieu(conn, t["so_hieu"], str(t["so_dieu"]), h["valid_from"])                 or TV.lay_dieu(conn, t["so_hieu"], str(t["so_dieu"]))
            x["dieu_luat"] = d
            x["noi_dung_hd"] = noi_dung_hd[h["hash"]]
            x["mo_ta"] = LK.mo_ta_dich(t)
            x["kl"] = da_xem.get(x["khoa"])
    return tpl.TemplateResponse(request, "lien_ket.html", {"kq": kq, "ds": ds, "thong_bao": thong_bao})


@app.post("/lien-ket")
def ghi_lien_ket(khoa: str = Form(...), ket_luan: str = Form(""), ghi_chu: str = Form("")):
    from lawdata.kiem_chung import lien_ket as LK
    LK.ghi_ket_luan(khoa, ket_luan, NGUOI_DUYET, ghi_chu)
    tb = "Đã lưu." if ket_luan else "Đã xóa kết luận."
    return RedirectResponse(f"/lien-ket?thong_bao={quote(tb)}#k-{quote(khoa, safe='')}", status_code=303)


@app.get("/ra-soat-huong-dan", response_class=HTMLResponse)
def ra_soat_huong_dan(request: Request, thong_bao: str = ""):
    """Hướng dẫn / án lệ có Điều luật được trỏ tới đã bị sửa sau khi chúng ra đời: xem bản Điều luật trước và
    sau khi sửa, rồi bấm Đã rà soát."""
    from lawdata.duyet import ra_soat_huong_dan as R
    with db.ket_noi() as conn:
        R.tinh_lai(conn)
        ds = R.danh_sach(conn)
        da = conn.execute("SELECT so_hieu, so_dieu, da_ra_soat_den, nguoi_ra_soat, ngay_ra_soat, ghi_chu_ra_soat"
                          " FROM huong_dan WHERE ngay_ra_soat IS NOT NULL ORDER BY ngay_ra_soat DESC LIMIT 50").fetchall()
    for r in ds:
        for x in r["lan_sua"]:
            tr = x["ban_truoc"]
            x["bang"] = diff_hai_cot(tr["noi_dung"] if tr else None, x["ban_sau"],
                                     f"Điều {x['so_dieu']} trước lần sửa" + (f" (bản từ {tr['valid_from'].strftime('%d/%m/%Y')})" if tr else ""),
                                     f"Điều {x['so_dieu']} sau khi sửa (từ {x['valid_from'].strftime('%d/%m/%Y')})")
    return tpl.TemplateResponse(request, "ra_soat_huong_dan.html", {"ds": ds, "da": da, "thong_bao": thong_bao})


@app.post("/ra-soat-huong-dan")
async def ra_soat_huong_dan_luu(request: Request):
    from lawdata.duyet import ra_soat_huong_dan as R
    form = await request.form()
    chon = [form["mot"]] if form.get("mot") else form.getlist("chon")
    ghi_chu = str(form.get("ghi_chu") or "")
    n, loi = 0, []
    with db.ket_noi() as conn:
        for x in chon:
            bang, khoa = str(x).split("|", 1)
            try:
                R.da_ra_soat(conn, bang, khoa, _nguoi(request), ghi_chu)
                n += 1
            except ValueError as e:
                loi.append(str(e))
    tb = f"Đã ghi rà soát {n} mục." + (f" LỖI: {'; '.join(loi)}" if loi else "") if chon else "Chưa chọn mục nào."
    return RedirectResponse(f"/ra-soat-huong-dan?thong_bao={quote(tb)}", status_code=303)


@app.get("/chi-dan", response_class=HTMLResponse)
def chi_dan(request: Request, nguon: str, trang_thai: str = "", thong_bao: str = ""):
    sql = "SELECT * FROM chi_dan WHERE so_hieu_nguon=%s"
    tham = [nguon]
    if trang_thai:
        sql += " AND trang_thai=%s"; tham.append(trang_thai)
    with db.ket_noi() as conn:
        ds = conn.execute(sql + " ORDER BY thu_tu", tham).fetchall()
        vb = conn.execute("SELECT * FROM van_ban_sua_doi WHERE so_hieu=%s", (nguon,)).fetchone()
        tk = conn.execute("SELECT trang_thai, count(*) n FROM chi_dan WHERE so_hieu_nguon=%s AND NOT la_cha GROUP BY 1",
                          (nguon,)).fetchall()
    return tpl.TemplateResponse(request, "chi_dan.html", {"ds": ds, "nguon": nguon, "vb": vb, "tk": tk,
                                                           "trang_thai": trang_thai, "thong_bao": thong_bao,
                                                           "nguoi": _nguoi(request), "mo_ta": VT.mo_ta})


@app.get("/chi-dan/{id}/nhap-tay", response_class=HTMLResponse)
def form_nhap_tay(request: Request, id: int, loi: str = ""):
    with db.ket_noi() as conn:
        cd = conn.execute("SELECT * FROM chi_dan WHERE id=%s", (id,)).fetchone()
    return tpl.TemplateResponse(request, "nhap_tay.html", {"cd": cd, "loi": loi, "nguoi": _nguoi(request)})


@app.post("/chi-dan/{id}/nhap-tay")
def luu_nhap_tay(id: int, loai_lenh: str = Form(...), dich: str = Form(...),
                 cum_tu_cu: str = Form(""), cum_tu_moi: str = Form(""), ngu_canh_vi_tri: str = Form(""),
                 ngu_canh_cum_tu: str = Form(""), neo: str = Form(""), noi_dung: str = Form("")):
    try:
        ds_dich = VT.phan_tich(dich)
        lenh = {"loai_lenh": loai_lenh, "dich": ds_dich}
        if cum_tu_cu:
            lenh["cum_tu_cu"] = cum_tu_cu
        if cum_tu_moi or loai_lenh == "bo_cum_tu":
            lenh["cum_tu_moi"] = cum_tu_moi
        if ngu_canh_vi_tri:
            lenh["ngu_canh"] = {"vi_tri": ngu_canh_vi_tri, "cum_tu": ngu_canh_cum_tu or None}
        if noi_dung.strip():
            lenh["noi_dung"] = noi_dung.strip().replace("\r\n", "\n")
        if loai_lenh == "bo_sung":
            lenh["neo"] = VT.phan_tich(neo)[0] if neo.strip() else {"cuoi_cua": {}}
        with db.ket_noi() as conn:
            tk = D.nhap_tay(conn, id, [lenh], NGUOI_DUYET)
            nguon = conn.execute("SELECT so_hieu_nguon FROM chi_dan WHERE id=%s", (id,)).fetchone()["so_hieu_nguon"]
    except (D.LoiDuyet, VT.LoiViTri, ValueError) as e:
        return RedirectResponse(f"/chi-dan/{id}/nhap-tay?loi={e}", status_code=303)
    return RedirectResponse(f"/chi-dan?nguon={nguon}&thong_bao=Đã lưu lệnh nhập tay; sinh đề xuất: {tk}", status_code=303)


@app.post("/chi-dan/{id}/tu-choi")
def tu_choi_cd(id: int, ly_do: str = Form(...)):
    with db.ket_noi() as conn:
        nguon = conn.execute("SELECT so_hieu_nguon FROM chi_dan WHERE id=%s", (id,)).fetchone()["so_hieu_nguon"]
        D.tu_choi_chi_dan(conn, id, ly_do)
    return RedirectResponse(f"/chi-dan?nguon={nguon}&thong_bao=Đã từ chối chỉ dẫn #{id}", status_code=303)


@app.get("/tra-cuu", response_class=HTMLResponse)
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


@app.get("/benchmark", response_class=HTMLResponse)
def benchmark(request: Request, vbhn: str = "", xem: str = "", thong_bao: str = ""):
    """Benchmark VBHN: mỗi VBHN một dòng (bấm Đối chiếu để chấm lại); chọn một VBHN để xem từng Điều chưa khớp,
    mở ra thấy nguyên văn bản kho và bản VBHN cạnh nhau. xem=da_sua: các chỗ đã sửa trực tiếp trong file nguồn."""
    from lawdata.kiem_chung import ra_soat as RS
    from lawdata.kiem_chung import sua_chinh_ta as SC
    ctx = {"vbhn": vbhn, "xem": xem, "thong_bao": thong_bao, "ket_luan": RS.KET_LUAN, "so_da_sua": len(SC.danh_sach())}
    if xem == "da_sua":
        ctx["da_sua"] = SC.da_sua()
        for x in ctx["da_sua"]:
            x["bang"] = diff_hai_cot(x["truoc"], x["sau"], "Trước khi sửa", "Sau khi sửa")
        return tpl.TemplateResponse(request, "benchmark.html", ctx)
    try:
        with db.ket_noi() as conn:
            ctx["tong_hop"] = RS.tong_hop(conn)
            ct = RS.chi_tiet(conn, vbhn) if vbhn else None
    except Exception as e:  # noqa: BLE001 — DB chưa tạo bảng
        ctx.update(tong_hop=[], loi=str(e))
        ct = None
    if ct:
        for h in ct["ds_khac"] + ct["ds_bien_tap"]:
            ve = f"Kho hệ thống (phiên bản từ {date.fromisoformat(h['tu_ngay']).strftime('%d/%m/%Y')})" if h.get("tu_ngay") else "Kho hệ thống"
            h["bang"] = diff_hai_cot(h.get("kho"), h.get("vbhn"), ve, f"Văn bản hợp nhất {vbhn}")
    ctx["ct"] = ct
    return tpl.TemplateResponse(request, "benchmark.html", ctx)


@app.post("/benchmark/doi-chieu")
def benchmark_doi_chieu(so_hieu: str = Form("")):
    """Chấm lại một VBHN (so_hieu) hoặc tất cả (so_hieu rỗng) trên DB đang mở."""
    from lawdata.kiem_chung.doi_chieu_vbhn import LoiVBHN, doi_chieu as dc
    ds = [config.tim("van_ban_hop_nhat", so_hieu)] if so_hieu else config.doc_nguon()["van_ban_hop_nhat"]
    tb = []
    with db.ket_noi() as conn:
        for cfg in ds:
            try:
                kq = dc(conn, cfg)
                tb.append(f"{cfg['so_hieu']}: khớp nội dung {kq['ti_le_noi_dung']:.2%}")
            except (LoiVBHN, FileNotFoundError) as e:
                tb.append(f"{cfg['so_hieu']}: không chấm được — {e}")
    dich = f"/benchmark?vbhn={quote(so_hieu)}&" if so_hieu else "/benchmark?"
    return RedirectResponse(dich + "thong_bao=" + quote(" · ".join(tb)), status_code=303)


@app.post("/benchmark/ket-luan")
def benchmark_ket_luan(vbhn: str = Form(...), bo_luat: str = Form(...), dieu: str = Form(...),
                       ket_luan: str = Form(""), ghi_chu: str = Form("")):
    from lawdata.kiem_chung import ra_soat as RS
    RS.ghi_ket_luan(bo_luat, dieu, ket_luan, ghi_chu)
    tb = f"Đã lưu kết luận cho Điều {dieu}." if ket_luan else f"Đã xóa kết luận của Điều {dieu}."
    return RedirectResponse(f"/benchmark?vbhn={quote(vbhn)}&thong_bao={quote(tb)}#d-{dieu}", status_code=303)


@app.get("/doi-chieu")
@app.get("/ra-soat")
def _trang_cu():
    return RedirectResponse("/benchmark", status_code=301)


def _so_dieu_trong_tim(tim: str) -> str | None:
    """'điều 253', 'Điều 256a', '253' -> số Điều; chữ thường khác -> None (tìm theo nội dung)."""
    m = re.fullmatch(r"(?:điều\s*)?(\d+[a-zđ]?)\.?", (tim or "").strip(), re.IGNORECASE)
    return m.group(1).lower() if m else None


@app.get("/du-lieu", response_class=HTMLResponse)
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


@app.get("/kho", response_class=HTMLResponse)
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


from functools import lru_cache


@lru_cache(maxsize=8)
def _phan_tich_file_bo_luat(so_hieu: str):
    """Đọc + tách một bộ luật từ file (giống hệt pipeline A), lưu đệm để trang Soi chạy nhanh."""
    from lawdata.doc.doc_file import _dong_docx
    from lawdata.cong.bo_luat import cat_than
    from lawdata.doc.cay_dieu import phan_tich_van_ban
    from lawdata.doc.doc_file import doc_dong
    cfg = config.tim("bo_luat", so_hieu)
    path = config.duong_dan(cfg["file"])
    tho = _dong_docx(path)                      # paragraph thô trong file Word, chưa chuẩn hóa
    dong = doc_dong(path)                       # sau chuẩn hóa 3.1 (bỏ dòng rỗng, gộp khoảng trắng, NFC)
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


@app.get("/soi", response_class=HTMLResponse)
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
                      "Nạp ở trang Tổng quan (Bước 1) rồi quay lại.")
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


from fastapi.responses import Response
from urllib.parse import quote

from web import van_ban_goc as VBG

tpl.env.globals["cau_tu_trich"] = VBG.cau_tu_trich_doan
tpl.env.filters["qs"] = lambda s: quote(str(s or ""), safe="")


@app.get("/goc", response_class=HTMLResponse)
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


@app.get("/goc/tai")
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


@app.get("/bang", response_class=HTMLResponse)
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


@app.get("/dieu-luat", response_class=HTMLResponse)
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


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    import uvicorn
    p = argparse.ArgumentParser(prog="python -m web.app")
    db.them_tham_so_db(p)
    p.add_argument("--port", type=int, default=8000)
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    print(f"Trang web: http://127.0.0.1:{a.port}  (DB: {db.ten_db()})")
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
