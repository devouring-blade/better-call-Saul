"""Trang chính: chọn cổng, đưa file vào, xem Điều nào đổi, bấm Đồng ý. Phần còn lại ở trang Nâng cao."""
from __future__ import annotations

import io
import re
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse

from lawdata.duyet import duyet as D
from lawdata.kho import config, db, quan_tri
from lawdata.nap import chung
from web.chung import NGUOI_DUYET, diff_hai_cot, tpl

router = APIRouter()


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


def bo_ma(s: str) -> str:
    """Bỏ mã lỗi nội bộ (E01_..., B0:, KHONG_NHAN_DIEN:) để câu báo dễ đọc."""
    return re.sub(r"\b(?:[A-Z]\d{1,2}_[A-Z_]+|[A-Z]\d{1,2}(?=:)|[A-Z]{3,}(?:_[A-Z]+)+):? ?", "", s or "").strip()


tpl.env.filters["bo_ma"] = bo_ma


# ---------------- danh sách văn bản trong các cổng ----------------
def _cong_cua(so_hieu: str) -> tuple[str, str] | None:
    """(cổng, nhóm) đang giữ văn bản."""
    for c in chung.CONG.values():
        for n in c.nhom:
            if any(v["so_hieu"] == so_hieu for v in config.doc_nguon().get(n) or []):
                return c.ten, n
    return None


def _trang_thai(conn, so_hieu: str) -> dict:
    """Đã đọc chưa, đã vào kho hết chưa, còn mấy thay đổi chờ đồng ý, còn mấy câu máy không hiểu."""
    if conn.execute("SELECT 1 FROM bo_luat WHERE so_hieu=%s", (so_hieu,)).fetchone():
        return {"nap": True, "xong": True, "cho": 0, "la": 0}
    r = conn.execute("SELECT trang_thai_xu_ly AS t FROM van_ban_sua_doi WHERE so_hieu=%s"
                     " UNION ALL SELECT trang_thai_xu_ly FROM nghi_quyet_hdtp WHERE so_hieu=%s",
                     (so_hieu, so_hieu)).fetchone()
    return {"nap": bool(r), "xong": bool(r) and r["t"] == "da_xu_ly",
            "cho": conn.execute("SELECT count(*) n FROM de_xuat WHERE so_hieu_nguon=%s AND trang_thai='cho_duyet'",
                                (so_hieu,)).fetchone()["n"],
            "la": conn.execute("SELECT count(*) n FROM chi_dan WHERE so_hieu_nguon=%s AND NOT la_cha"
                               " AND trang_thai IN ('khong_nhan_dien','loi')", (so_hieu,)).fetchone()["n"]}


@router.get("/", response_class=HTMLResponse)
def tong_quan(request: Request):
    so_dong = quan_tri.dem_dong()
    chua_tao = any(v < 0 for v in so_dong.values())
    ds = []
    if not chua_tao:
        with db.ket_noi() as conn:
            for nhom, ten in (("bo_luat", "Bộ luật"), ("van_ban_sua_doi", "Luật sửa đổi"),
                              ("nghi_quyet_hdtp", "Nghị quyết HĐTP"),
                              ("nghi_quyet_hdtp_sua_doi", "Nghị quyết HĐTP sửa nghị quyết")):
                vbs = chung.danh_sach(nhom) if "sua_doi" in nhom else config.doc_nguon().get(nhom) or []
                ds += [{"so_hieu": v["so_hieu"], "loai": ten, **_trang_thai(conn, v["so_hieu"])} for v in vbs]
    return tpl.TemplateResponse(request, "tong_quan.html", {
        "so_dong": so_dong, "chua_tao": chua_tao, "cac_cong": list(chung.CONG.values()),
        "chua_xong": [x for x in ds if not x["xong"]], "da_xong": [x for x in ds if x["xong"]]})


# ---------------- một văn bản: hiểu hết hay chưa, Điều nào đổi, từ ngày nào ----------------
def _bo_luat_moi(so_hieu: str) -> dict:
    from lawdata.nap.bo_luat import chuan_bi
    cfg, _, _, ds = chuan_bi(so_hieu)
    return {"ten": cfg["ten"], "so_dieu": len(ds), "ngay": cfg["ngay_hieu_luc"], "thay": cfg["thay"],
            "ngay_rieng": cfg["ngay_rieng"], "ngay_khac": cfg["ngay_khac"]}


def _thay_doi(conn, so_hieu: str) -> list[dict]:
    out = []
    for x in conn.execute("SELECT * FROM de_xuat WHERE so_hieu_nguon=%s AND trang_thai IN ('cho_duyet','da_duyet')"
                          " ORDER BY valid_from, so_hieu, id", (so_hieu,)).fetchall():
        viec = "Bãi bỏ" if x["hanh_dong"] == "bai_bo" else "Sửa" if x["noi_dung_cu"] else "Thêm mới"
        bang = diff_hai_cot(x["noi_dung_cu"], x["noi_dung_de_xuat"], "Cũ", "Mới", chi_doi=True) if viec == "Sửa" else ""
        out.append({**x, "viec": viec, "bang": bang})
    return out


def _trang(request: Request, so_hieu: str, loi: str = "", thong_bao: str = "") -> HTMLResponse:
    cong = _cong_cua(so_hieu)
    du = {"so_hieu": so_hieu, "loi": loi, "thong_bao": thong_bao, "cong": cong[0] if cong else "",
          "tt": None, "bl": None, "thay_doi": [], "cau_la": [], "doi_hieu_luc": {}}
    if cong and cong[0] != "vbhn":
        with db.ket_noi() as conn:
            du["tt"] = _trang_thai(conn, so_hieu)
            du["thay_doi"] = _thay_doi(conn, so_hieu)
            du["cau_la"] = conn.execute(
                "SELECT * FROM chi_dan WHERE so_hieu_nguon=%s AND NOT la_cha AND trang_thai IN ('khong_nhan_dien','loi')"
                " ORDER BY thu_tu", (so_hieu,)).fetchall()
        try:
            if cong[0] == "bo_luat":
                du["bl"] = _bo_luat_moi(so_hieu)
            elif cong[1] == "van_ban_sua_doi":
                from lawdata.nap.sua_doi import _doc_van_ban, doi_hieu_luc_bo_luat
                du["doi_hieu_luc"] = doi_hieu_luc_bo_luat(_doc_van_ban(so_hieu)[2])
        except Exception as e:  # noqa: BLE001 - văn bản đọc không được thì báo đỏ ngay trên trang
            du["loi"] = du["loi"] or str(e)
    return tpl.TemplateResponse(request, "van_ban.html", du)


def _nap(cong: str, so_hieu: str) -> str:
    """Gọi cổng nạp. Trả câu lỗi, rỗng là xong."""
    ma = []
    out = _chay(lambda _: ma.append(chung.nap(cong, so_hieu)))
    return "" if ma == [0] else out[max(out.find("LỖI"), 0):].removeprefix("LỖI").lstrip(": ").strip()


def _doc_vao(so_hieu: str) -> str:
    """Đọc văn bản trong cổng và lập bảng thay đổi. Trả câu lỗi, rỗng là đọc được."""
    cong, _ = _cong_cua(so_hieu)
    if cong == "bo_luat":
        chung.cho_llm_doc("bo_luat", so_hieu)
    if cong in ("bo_luat", "vbhn"):
        return ""      # bộ luật: chỉ ghi khi bấm Đồng ý; VBHN: chấm ở trang Benchmark
    with db.ket_noi() as conn:
        if _trang_thai(conn, so_hieu)["nap"]:
            return ""
    return _nap(cong, so_hieu)


@router.get("/van-ban", response_class=HTMLResponse)
def van_ban(request: Request, so_hieu: str):
    return _trang(request, so_hieu)


@router.post("/nhan-file", response_class=HTMLResponse)
def nhan_file(request: Request, cong: str = Form(...), tep: UploadFile = File(...), so_hieu: str = Form("")):
    """Nhận một file vào cổng, đọc luôn và hiện bảng thay đổi."""
    with tempfile.TemporaryDirectory() as tam:
        f = Path(tam) / ("van_ban" + Path(tep.filename or "").suffix)
        f.write_bytes(tep.file.read())
        try:
            sh = chung.nhan_file(cong, f, so_hieu.strip(), tep.filename or "")
        except (chung.LoiCong, KeyError) as e:
            return tpl.TemplateResponse(request, "van_ban.html", {"so_hieu": tep.filename, "loi": f"Không nhận file này: {e}"})
    return _trang(request, sh, loi=_doc_vao(sh))


@router.post("/doc-van-ban", response_class=HTMLResponse)
def doc_van_ban(request: Request, so_hieu: str = Form(...)):
    """Văn bản đã nằm trong cổng mà chưa đọc."""
    return _trang(request, so_hieu, loi=_doc_vao(so_hieu))


@router.post("/dong-y", response_class=HTMLResponse)
def dong_y(request: Request, so_hieu: str = Form(...)):
    """Đồng ý tất cả: bộ luật thì nạp; văn bản khác thì áp mọi thay đổi theo thứ tự ngày."""
    if _cong_cua(so_hieu)[0] == "bo_luat":
        loi = _nap("bo_luat", so_hieu)
        return _trang(request, so_hieu, loi=loi, thong_bao="" if loi else "Đã nạp bộ luật vào kho.")
    n, loi = 0, ""
    with db.ket_noi() as conn:
        while not loi:  # duyệt một cái có thể mở thêm cái sau nó (cùng Điều, ngày sau)
            r = conn.execute("SELECT id, so_dieu FROM de_xuat WHERE so_hieu_nguon=%s AND trang_thai='cho_duyet'"
                             " ORDER BY valid_from, id LIMIT 1", (so_hieu,)).fetchone()
            if not r:
                break
            try:
                D.duyet(conn, r["id"], NGUOI_DUYET)
                n += 1
            except D.LoiDuyet as e:
                loi = f"Điều {r['so_dieu']}: {e}"
    return _trang(request, so_hieu, loi=loi, thong_bao=f"Đã áp {n} thay đổi vào kho.")


# ---------------- nâng cao ----------------
@router.get("/nang-cao", response_class=HTMLResponse)
def nang_cao(request: Request):
    from lawdata.duyet import xac_nhan as XN
    from lawdata.kiem_chung import do_day_du as DD
    with db.ket_noi() as conn:
        tk_xn = XN.thong_ke(conn)
        day_du = {"vbhn": DD.tu_vbhn(conn, DD._da_khai_bao()), "so_tra": DD.tu_so_tra(DD.hom_nay())}
    return tpl.TemplateResponse(request, "nang_cao.html", {"tk_xn": tk_xn, "day_du": day_du})


@router.post("/chay", response_class=HTMLResponse)
def chay(request: Request, lenh: str = Form(...), dong_y: str = Form("")):
    from lawdata import dung_lai
    from lawdata.kho import job_trang_thai
    if lenh == "tao_bang":
        out = _chay(quan_tri.main, "tao_bang")
    elif lenh == "job_trang_thai":
        out = _chay(job_trang_thai.main)
    elif lenh == "dung_lai":
        out = _chay(dung_lai.main, "--dong-y") if dong_y else "Chưa đánh dấu xác nhận nên không dựng lại."
    elif lenh == "dung_lai_tiep":
        out = _chay(dung_lai.main, "--tiep")
    else:
        out = f"Lệnh không hỗ trợ: {lenh}"
    return tpl.TemplateResponse(request, "ket_qua_lenh.html", {"lenh": lenh, "out": out})
