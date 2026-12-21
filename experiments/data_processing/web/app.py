"""Giao diện xem kho tầng 1 (chỉ đọc data_processing/data/, trừ trang Nạp văn bản).

  python -m data_processing.web            mở http://127.0.0.1:8001

Trang: Tổng quan (4 bước) · Nạp văn bản · Tra cứu Điều luật (bản theo ngày, lịch sử, hướng dẫn) · Văn bản · Đối chiếu VBHN.
"""
from __future__ import annotations

import argparse
import difflib
import html
import io
import re
import shutil
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

from experiments.data_processing import tra_cuu
from experiments.data_processing import kho

GOC = Path(__file__).resolve().parent
DATA = GOC.parents[1] / "data_raw"
THU_MUC_NAP = {"goc": DATA / "bo_luat", "sua_doi": DATA / "sua_doi", "huong_dan": DATA / "huong_dan",
               "doi_chieu": DATA / "vbhn"}
TEN_BUOC = {"goc": "1. Bộ luật gốc", "sua_doi": "2. Văn bản sửa đổi", "huong_dan": "3. Văn bản hướng dẫn",
            "doi_chieu": "4. Văn bản hợp nhất (đối chiếu)"}
TEN_NGAN = {"100/2015/QH13": "BLHS", "101/2015/QH13": "BLTTHS", "91/2015/QH13": "BLDS", "92/2015/QH13": "BLTTDS"}

app = FastAPI(title="Tầng 1: kho luật theo thời gian")
app.mount("/static", StaticFiles(directory=GOC / "static"), name="static")
T = Jinja2Templates(directory=GOC / "templates")
T.env.globals.update(hom_nay=lambda: date.today().isoformat(), ten_ngan=lambda s: TEN_NGAN.get(s, s), TEN_BUOC=TEN_BUOC)


def _khoa_dieu(s: str):
    m = re.match(r"(\d+)(.*)", s)
    return (int(m.group(1)), m.group(2)) if m else (10**6, s)


def so_sanh(cu: str, moi: str) -> Markup:
    """Chữ mới, đánh dấu chỗ bỏ (<del>) và chỗ thêm (<ins>) so với chữ cũ, theo từng từ."""
    a, b = re.findall(r"\S+|\s+", cu or ""), re.findall(r"\S+|\s+", moi or "")
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op in ("delete", "replace"):
            out.append(f"<del>{html.escape(''.join(a[i1:i2]))}</del>")
        if op in ("insert", "replace"):
            out.append(f"<ins>{html.escape(''.join(b[j1:j2]))}</ins>")
        if op == "equal":
            out.append(html.escape("".join(a[i1:i2])))
    return Markup("".join(out))


# ---------------- Tổng quan ----------------
@app.get("/", response_class=HTMLResponse)
def tong_quan(request: Request):
    bo_luat = []
    for vb in kho.tat_ca("b1_goc"):
        ls = kho.lich_su(vb["so_hieu"])
        bat_dau = min((b[0]["tu"] for b in ls["dieu"].values() if b), default=vb["ngay_hieu_luc"])
        bo_luat.append({**vb, "so_dieu": len(vb["dieu"]), "het": kho.het_hieu_luc_tu(vb["so_hieu"]), "bat_dau": bat_dau,
                        "dieu_sua": sum(1 for x in ls["dieu"].values() if any(b["nguon"] != vb["so_hieu"] for b in x)), "loi_ap": len(ls["loi_ap"])})
    sua_doi = sorted(kho.tat_ca("b2_sua_doi"), key=lambda v: (v["ngay_hieu_luc"] or "", v["so_hieu"]))
    huong_dan = sorted(kho.tat_ca("b3_huong_dan"), key=lambda v: (v["ngay_hieu_luc"] or "", v["so_hieu"]))
    doi_chieu = sorted((k for k in kho.tat_ca("b4_doi_chieu") if "tong" in k), key=lambda k: (k["bo_luat"], k["ngay_ky"] or ""))
    return T.TemplateResponse(request, "tong_quan.html", {
        "bo_luat": bo_luat, "sua_doi": sua_doi, "trong_kho": {v["so_hieu"] for v in bo_luat}, "huong_dan": huong_dan, "doi_chieu": doi_chieu,
        "het": {v["so_hieu"]: kho.het_hieu_luc_tu(v["so_hieu"]) for v in huong_dan}})


# ---------------- Nạp văn bản ----------------
@app.get("/nap", response_class=HTMLResponse)
def trang_nap(request: Request):
    return T.TemplateResponse(request, "nap.html", {})


@app.post("/nap", response_class=HTMLResponse)
def nap(request: Request, buoc: str = Form(...), tep: UploadFile = File(...), xem_truoc: bool = Form(False),
        khong_llm: bool = Form(False)):
    from experiments.data_processing.__main__ import chay_buoc
    ten = Path(tep.filename or "van_ban.docx").name
    thu_muc = THU_MUC_NAP[buoc] / ("_tam" if buoc == "doi_chieu" else "")
    thu_muc.mkdir(parents=True, exist_ok=True)
    dich = thu_muc / ten
    da_co = (THU_MUC_NAP[buoc] / ten).exists() or any(THU_MUC_NAP[buoc].glob(f"*/{ten}"))
    with dich.open("wb") as f:
        shutil.copyfileobj(tep.file, f)
    if buoc == "doi_chieu":     # VBHN để trong thư mục con theo bộ luật nó hợp nhất
        from experiments.data_processing.b4_doi_chieu.vbhn import doc_vbhn
        bl = doc_vbhn(dich)["bo_luat"]
        if bl:
            moi = THU_MUC_NAP[buoc] / bl.replace("/", "-") / ten
            moi.parent.mkdir(parents=True, exist_ok=True)
            dich = Path(shutil.move(dich, moi))
            shutil.rmtree(thu_muc, ignore_errors=True)
    kw = {"dung_llm": not khong_llm} if buoc == "sua_doi" else {}
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            ket_qua = chay_buoc(buoc, dich, xem_truoc, **kw)
        loi = None
    except Exception as e:  # noqa: BLE001 - hiện lỗi lên trang
        ket_qua, loi = [], f"{type(e).__name__}: {e}"
    if xem_truoc and not da_co:      # xem trước: không để lại file mới trong data_raw/
        dich.unlink(missing_ok=True)
    so_hieu = next((v.get("khoa") or v.get("so_hieu") or v.get("vbhn") for v in ket_qua), None)
    return T.TemplateResponse(request, "nap.html", {"buoc": buoc, "ten": ten, "xem_truoc": xem_truoc, "loi": loi,
                                                     "in_ra": buf.getvalue(), "so_hieu": so_hieu})


# ---------------- Tra cứu Điều ----------------
@app.get("/dieu", response_class=HTMLResponse)
def dieu(request: Request, bo_luat: str = "100/2015/QH13", so: str = "", ngay: str = "", tim: str = ""):
    ngay = ngay or date.today().isoformat()
    ds_bo_luat = [(v["so_hieu"], v["ten"]) for v in kho.tat_ca("b1_goc")]
    ls_all = kho.lich_su(bo_luat)["dieu"]
    muc_luc = []
    for s in sorted(ls_all, key=_khoa_dieu):
        ban = tra_cuu.lay_dieu(bo_luat, s, ngay)
        cuoi = ls_all[s][-1]
        if tim and tim.lower() not in f"điều {s} {cuoi['tieu_de'] or ''}".lower():
            continue
        muc_luc.append({"so": s, "tieu_de": (ban or cuoi)["tieu_de"], "phan": (ban or cuoi)["phan"],
                        "chuong": (ban or cuoi)["chuong"], "muc": (ban or cuoi)["muc"], "co_hl": bool(ban),
                        "so_ban": len(ls_all[s])})
    so = so or (muc_luc[0]["so"] if muc_luc else "")
    lich_su = tra_cuu.lich_su(bo_luat, so)
    cac_ban = []
    for i, b in enumerate(lich_su):
        cac_ban.append({**b, "hien": b["tu"] <= ngay and (b["den"] is None or ngay < b["den"]),
                        "khac": so_sanh(lich_su[i - 1]["noi_dung"], b["noi_dung"]) if i else None})
    return T.TemplateResponse(request, "dieu.html", {
        "bo_luat": bo_luat, "ds_bo_luat": ds_bo_luat, "so": so, "ngay": ngay, "tim": tim, "muc_luc": muc_luc,
        "ban": tra_cuu.lay_dieu(bo_luat, so, ngay) if so else None, "cac_ban": cac_ban[::-1],
        "huong_dan": tra_cuu.huong_dan(bo_luat, so, ngay) if so else []})


# ---------------- Một văn bản ----------------
@app.get("/van-ban", response_class=HTMLResponse)
def van_ban(request: Request, so: str):
    for buoc in ("b1_goc", "b2_sua_doi", "b3_huong_dan"):
        vb = kho.doc(buoc, so)
        if vb:
            break
    else:
        return HTMLResponse(f"Không có văn bản {html.escape(so)} trong kho", 404)
    theo_dieu = {}
    if buoc == "b2_sua_doi":
        for x in vb["lenh"]:
            for d in x["dich"] or [{}]:
                theo_dieu.setdefault((x["dich_van_ban"], d.get("so_dieu") or "?"), []).append(x)
    return T.TemplateResponse(request, "van_ban.html", {
        "vb": vb, "buoc": buoc, "het": kho.het_hieu_luc_tu(so),
        "theo_dieu": sorted(theo_dieu.items(), key=lambda kv: (kv[0][0], _khoa_dieu(kv[0][1])))})


# ---------------- Đối chiếu VBHN ----------------
@app.get("/doi-chieu", response_class=HTMLResponse)
def doi_chieu(request: Request, so: str):
    kq = kho.doc("b4_doi_chieu", so)      # so = khoa: "<bộ luật> <số VBHN>"
    if not kq:
        return HTMLResponse(f"Chưa chấm {html.escape(so)}", 404)
    return T.TemplateResponse(request, "doi_chieu.html", {"kq": kq})


def main(argv=None) -> int:
    import uvicorn
    p = argparse.ArgumentParser(prog="python -m data_processing.web")
    p.add_argument("--port", type=int, default=8001)
    a = p.parse_args(argv)
    uvicorn.run(app, host="127.0.0.1", port=a.port)
    return 0
