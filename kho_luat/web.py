"""Module 3 - trang web xem kho và duyệt đề xuất của agent.

  /                tổng quan: 4 bộ luật, các văn bản sửa đổi (chờ / duyệt / từ chối), bảng chấm với văn bản hợp nhất
  /van-ban?so=     từng Điều bị một văn bản sửa: chỉ dẫn, đối chiếu TRƯỚC | SAU, nút Duyệt / Từ chối
  /dieu?bo=&so=    tra một Điều: bản có hiệu lực tại một ngày và mọi chunk theo thời gian
Duyệt rồi thì kho chính thức (data/kho) được dựng lại ngay.
"""
from __future__ import annotations

import difflib
import re
from datetime import date
from html import escape as e

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, RedirectResponse

from kho_luat import kho

app = FastAPI()
NHAN = {kho.CHO: "chờ duyệt", kho.DUYET: "đã duyệt", kho.TU_CHOI: "từ chối"}
CSS = """body{font:15px/1.5 system-ui,sans-serif;max-width:1150px;margin:24px auto;padding:0 16px;color:#222}
table{border-collapse:collapse;width:100%;margin:8px 0 24px}td,th{border:1px solid #ddd;padding:5px 9px;text-align:left;vertical-align:top}
th{background:#f4f4f4}a{color:#0b57d0;text-decoration:none}h1{font-size:22px}h2{font-size:18px;margin-top:28px}
.the{border:1px solid #ccc;border-radius:6px;margin:16px 0;padding:12px}.hai{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.hai>div{white-space:pre-wrap;background:#fafafa;padding:8px;border-radius:4px;overflow-wrap:anywhere}
del{background:#ffd7d5;text-decoration:line-through}ins{background:#ccf2d4;text-decoration:none}
.nhan{font-size:12px;padding:2px 8px;border-radius:10px;background:#eee}.duyet{background:#ccf2d4}.tu_choi{background:#ffd7d5}
.lech{background:#fff0b3}.mo{color:#666;font-size:13px}form{display:inline}button{padding:4px 14px;margin-right:6px;cursor:pointer}"""


def trang(tieu_de: str, than: str) -> HTMLResponse:
    return HTMLResponse(f"<!doctype html><meta charset=utf-8><title>{e(tieu_de)}</title><style>{CSS}</style>"
                        f"<p><a href='/'>← Tổng quan</a></p><h1>{e(tieu_de)}</h1>{than}")


def doi_chieu(cu: str, moi: str) -> tuple[str, str]:
    """Hai đoạn HTML: bản trước (chữ bị bỏ gạch đỏ) và bản sau (chữ thêm tô xanh), so theo từng từ."""
    a, b = re.findall(r"\S+|\s+", cu), re.findall(r"\S+|\s+", moi)
    trai, phai = [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        x, y = e("".join(a[i1:i2])), e("".join(b[j1:j2]))
        trai.append(x if op == "equal" else f"<del>{x}</del>" if x else "")
        phai.append(y if op == "equal" else f"<ins>{y}</ins>" if y else "")
    return "".join(trai), "".join(phai)


def _chu(c: dict | None) -> str:
    if c is None:
        return "(chưa có Điều này)"
    return "(đã bãi bỏ)" if c.get("bai_bo") else f"Điều {c['so']}. {c['tieu_de']}\n{c['noi_dung']}"


def _lech() -> dict[tuple, list[str]]:
    """{(bộ luật, Điều, văn bản nguồn): [chỗ khác VBHN]} lấy từ lần chấm gần nhất."""
    out = {}
    for k in (kho.doc("", "cham") or {"ket_qua": []})["ket_qua"]:
        if k["chua_co"]:        # VBHN còn gộp văn bản agent chưa xử lý: lệch chưa nói được gì
            continue
        for so, ct in k["chi_tiet_lech"].items():
            out.setdefault((k["bo_luat"], so, ct["nguon"]), [f"VBHN {k['vbhn']}:"] + ct["khac"])
    return out


@app.get("/")
def tong_quan():
    cac_vb, goc = kho.tat_ca("de_xuat"), kho.tat_ca("goc")
    h = "<h2>Bộ luật</h2><table><tr><th>Số hiệu<th>Tên<th>Hiệu lực<th>Điều<th>Điều đã sửa (đã duyệt)"
    for g in goc:
        k = kho.doc("kho", g["so_hieu"]) or g
        h += (f"<tr><td>{g['so_hieu']}<td><a href='/dieu?bo={g['so_hieu']}&so=1'>{e(g['ten'])}</a>"
              f"<td>{next(iter(k['dieu'].values()))[0]['tu']}<td>{len(k['dieu'])}<td>{sum(len(c) > 1 for c in k['dieu'].values())}")
    h += "</table><h2>Văn bản sửa đổi (agent đề xuất)</h2><table><tr><th>Hiệu lực<th>Văn bản<th>Lệnh<th>Chờ<th>Duyệt<th>Từ chối"
    for v in cac_vb:
        tt = [kho.trang_thai(v, *k) for k in {(x["bo_luat"], x["dieu"]) for x in v["lenh"]}]
        h += (f"<tr><td>{v['ngay_hieu_luc']}<td><a href='/van-ban?so={v['so_hieu']}'>{v['so_hieu']}</a> {e(v['ten'] or '')}"
              f"<td>{len(v['lenh'])}" + "".join(f"<td>{tt.count(s)}" for s in NHAN))
    h += "</table><h2>Chấm với văn bản hợp nhất</h2><table><tr><th>Bộ luật<th>VBHN<th>Ký ngày<th>Khớp<th>Lệch<th>Thiếu<th>Thừa"
    for k in (kho.doc("", "cham") or {"ket_qua": []})["ket_qua"]:
        h += (f"<tr><td>{k['bo_luat']}<td>{k['vbhn']}<td>{k['ngay_ky']}<td>{k['ty_le_khop']:.1%}"
              + "".join(f"<td>{' '.join(k[c][:30])}" for c in ("lech", "thieu", "thua")))
    return trang("Kho luật theo thời gian", h + "</table>")


@app.get("/van-ban")
def van_ban(so: str):
    vb, cac_vb, lech = kho.doc("de_xuat", so), kho.tat_ca("de_xuat"), _lech()
    xem = [{**v, "duyet": {}} if v["so_hieu"] == so else v for v in cac_vb]     # hiện cả đề xuất đã từ chối
    h = (f"<p class=mo>Hiệu lực {vb['ngay_hieu_luc']} · {len(vb['lenh'])} lệnh · agent: {e(str(vb.get('agent', {}).get('model')))}</p>"
         f"<form method=post action=/duyet><input type=hidden name=vb value='{so}'><input type=hidden name=khoa value='*'>"
         f"<button name=tt value={kho.DUYET}>Duyệt cả văn bản</button></form>")
    for goc in kho.tat_ca("goc"):
        bo = goc["so_hieu"]
        dieu, loi = kho.dung(goc, xem, nhan=(kho.DUYET, kho.CHO))
        h += "".join(f"<p class=lech>Không áp được: {e(s)}</p>" for s in loi if s.startswith(so))
        for x in (x for x in vb["lenh"] if x["bo_luat"] == bo and x["lenh"] == "doi_ngay"):
            h += _the(vb, bo, "*", f"Đổi ngày có hiệu lực của bộ luật thành {x['ngay']}", [x], "", "", None)
        for ma, cac_ban in dieu.items():
            i = next((i for i, c in enumerate(cac_ban) if c["nguon"] == so), None)
            if i is not None:
                trai, phai = doi_chieu(_chu(cac_ban[i - 1] if i else None), _chu(cac_ban[i]))
                lenh = [x for x in vb["lenh"] if x["bo_luat"] == bo and x["dieu"] == ma]
                h += _the(vb, bo, ma, f"{ten_ngan(bo)} · Điều {ma}", lenh, trai, phai, lech.get((bo, ma, so)))
    return trang(f"{so} — {vb['ten']}", h)


def ten_ngan(bo: str) -> str:
    return {"100/2015/QH13": "BLHS", "101/2015/QH13": "BLTTHS", "91/2015/QH13": "BLDS", "92/2015/QH13": "BLTTDS"}.get(bo, bo)


def _the(vb: dict, bo: str, ma: str, ten: str, lenh: list[dict], trai: str, phai: str, lech: list[str] | None) -> str:
    """Một thẻ đề xuất: tên Điều, trạng thái, chỉ dẫn, đối chiếu, nút duyệt."""
    tt = kho.trang_thai(vb, bo, ma)
    chi_dan = "".join(f"<div class=mo>[{x['lenh']}{' khoản ' + x['khoan'] if x.get('khoan') else ''}"
                      f"{' điểm ' + x['diem'] if x.get('diem') else ''}] {e(x['chi_dan'])}</div>" for x in lenh)
    nut = "".join(f"<button name=tt value={s}>{t}</button>" for s, t in ((kho.DUYET, "Duyệt"), (kho.TU_CHOI, "Từ chối")))
    return (f"<div class=the id='{bo}-{ma}'><b><a href='/dieu?bo={bo}&so={ma}'>{e(ten)}</a></b> "
            f"<span class='nhan {tt}'>{NHAN[tt]}</span>" + (" <span class='nhan lech'>lệch VBHN</span>" if lech else "")
            + chi_dan + (f"<div class=hai><div>{trai}</div><div>{phai}</div></div>" if trai or phai else "")
            + ("<div class='mo lech'>" + "<br>".join(map(e, lech)) + "</div>" if lech else "")
            + f"<p><form method=post action=/duyet><input type=hidden name=vb value='{vb['so_hieu']}'>"
              f"<input type=hidden name=khoa value='{bo} {ma}'>{nut}</form></div>")


@app.post("/duyet")
def duyet(vb: str = Form(), khoa: str = Form(), tt: str = Form()):
    """Ghi trạng thái duyệt của một Điều (khoa = 'bộ luật số_điều') hoặc cả văn bản (khoa = '*'), rồi dựng lại kho."""
    v = kho.doc("de_xuat", vb)
    cac_khoa = {f"{x['bo_luat']} {x['dieu']}" for x in v["lenh"]} if khoa == "*" else {khoa}
    v["duyet"] = {**v.get("duyet", {}), **{k: tt for k in cac_khoa}}
    kho.ghi("de_xuat", v)
    kho.dung_kho()
    return RedirectResponse(f"/van-ban?so={vb}#{khoa.replace(' ', '-')}", status_code=303)


@app.get("/dieu")
def dieu(bo: str, so: str, ngay: str = ""):
    ngay = ngay or date.today().isoformat()
    k = kho.doc("kho", bo)
    cac_ban, ds = k["dieu"].get(so, []), list(k["dieu"])
    hien = kho.tai_ngay({so: cac_ban}, ngay).get(so)
    i = ds.index(so) if so in ds else 0
    h = (f"<form><input type=hidden name=bo value='{bo}'>Điều <input name=so value='{e(so)}' size=5> "
         f"ngày <input type=date name=ngay value='{ngay}'> <button>Xem</button></form> "
         + (f"<a href='/dieu?bo={bo}&so={ds[i - 1]}&ngay={ngay}'>← Điều {ds[i - 1]}</a> · " if i else "")
         + (f"<a href='/dieu?bo={bo}&so={ds[i + 1]}&ngay={ngay}'>Điều {ds[i + 1]} →</a>" if i + 1 < len(ds) else ""))
    if hien:
        cap = " › ".join(e(hien[c]) for c in ("phan", "chuong", "muc", "tieu_muc") if hien.get(c))
        h += f"<h2>Có hiệu lực ngày {ngay}</h2><p class=mo>{cap}</p><div class=hai><div>{e(_chu(hien))}</div></div>"
    else:
        h += f"<h2>Ngày {ngay}: không có hiệu lực (chưa có hoặc đã bãi bỏ)</h2>"
    h += "<h2>Các chunk theo thời gian</h2><table><tr><th>Từ<th>Đến<th>Nguồn<th>Thay đổi so với chunk trước"
    for j, c in enumerate(cac_ban):
        khac = doi_chieu(_chu(cac_ban[j - 1]), _chu(c))[1] if j else e(_chu(c))
        nguon = f"<a href='/van-ban?so={c['nguon']}#{bo}-{so}'>{c['nguon']}</a>" if j else c["nguon"]
        h += f"<tr><td>{c['tu']}<td>{c['den'] or 'nay'}<td>{nguon}<td style='white-space:pre-wrap'>{khac}"
    return trang(f"{k['ten']} — Điều {so}", h + "</table>")
