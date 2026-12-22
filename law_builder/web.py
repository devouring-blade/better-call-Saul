"""Trang web xem kho và duyệt đề xuất của agent.

  /                tổng quan: 4 bộ luật, các văn bản sửa đổi (chờ / duyệt / từ chối), bảng chấm với văn bản hợp nhất
  /van-ban?so=     từng Điều bị một văn bản sửa: chỉ dẫn, đối chiếu TRƯỚC | SAU, nút Duyệt / Từ chối
  /dieu?bo=&so=    tra một Điều: bản có hiệu lực tại một ngày và mọi chunk theo thời gian
Duyệt rồi thì kho chính thức (data/law_store/3_store) được dựng lại ngay.
"""
from __future__ import annotations

import difflib
import re
from html import escape as e

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, RedirectResponse

from law_builder import store

app = FastAPI()
NHAN = {store.CHO: "chờ duyệt", store.DUYET: "đã duyệt", store.TU_CHOI: "từ chối"}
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
        chu_cu, chu_moi = e("".join(a[i1:i2])), e("".join(b[j1:j2]))
        if op == "equal":
            trai.append(chu_cu)
            phai.append(chu_moi)
        else:
            if chu_cu:
                trai.append(f"<del>{chu_cu}</del>")
            if chu_moi:
                phai.append(f"<ins>{chu_moi}</ins>")
    return "".join(trai), "".join(phai)


def _chu(c: dict | None) -> str:
    if c is None:
        return "(chưa có Điều này)"
    if c.get("bai_bo"):
        return "(đã bãi bỏ)"
    return f"Điều {c['so']}. {c['tieu_de']}\n{c['noi_dung']}"


def _ket_qua_cham() -> list[dict]:
    """Kết quả lần chấm gần nhất với các văn bản hợp nhất (data/law_store/score.json)."""
    return (store.doc("", "score") or {"ket_qua": []})["ket_qua"]


def _lech() -> dict[tuple, list[str]]:
    """{(bộ luật, Điều, văn bản nguồn): [chỗ khác VBHN]} lấy từ lần chấm gần nhất."""
    out = {}
    for k in _ket_qua_cham():
        if k["chua_co"]:        # VBHN còn gộp văn bản agent chưa xử lý: lệch chưa nói được gì
            continue
        for so, ct in k["chi_tiet_lech"].items():
            out.setdefault((k["bo_luat"], so, ct["nguon"]), [f"VBHN {k['vbhn']}:"] + ct["khac"])
    return out


@app.get("/")
def tong_quan():
    h = "<h2>Bộ luật</h2><table><tr><th>Số hiệu<th>Tên<th>Hiệu lực<th>Điều<th>Điều đã sửa (đã duyệt)"
    for goc in store.tat_ca(store.GOC):
        bo = store.doc(store.KHO, goc["so_hieu"]) or goc
        dieu_dau = next(iter(bo["dieu"].values()))
        so_dieu_da_sua = sum(len(cac_ban) > 1 for cac_ban in bo["dieu"].values())
        h += (f"<tr><td>{goc['so_hieu']}<td><a href='/dieu?bo={goc['so_hieu']}&so=1'>{e(goc['ten'])}</a>"
              f"<td>{dieu_dau[0]['tu']}<td>{len(bo['dieu'])}<td>{so_dieu_da_sua}")

    h += ("</table><h2>Văn bản sửa đổi (agent đề xuất)</h2>"
          "<table><tr><th>Hiệu lực<th>Văn bản<th>Lệnh<th>Chờ<th>Duyệt<th>Từ chối")
    for vb in store.tat_ca(store.DE_XUAT):
        cac_dieu = {(x["bo_luat"], x["dieu"]) for x in vb["lenh"]}
        trang_thai = [store.trang_thai(vb, bo, so) for bo, so in cac_dieu]
        h += (f"<tr><td>{vb['ngay_hieu_luc']}"
              f"<td><a href='/van-ban?so={vb['so_hieu']}'>{vb['so_hieu']}</a> {e(vb['ten'] or '')}"
              f"<td>{len(vb['lenh'])}")
        h += "".join(f"<td>{trang_thai.count(tt)}" for tt in NHAN)

    h += ("</table><h2>Chấm với văn bản hợp nhất</h2>"
          "<table><tr><th>Bộ luật<th>VBHN<th>Ký ngày<th>Khớp<th>Lệch<th>Thiếu<th>Thừa")
    for k in _ket_qua_cham():
        h += f"<tr><td>{k['bo_luat']}<td>{k['vbhn']}<td>{k['ngay_ky']}<td>{k['ty_le_khop']:.1%}"
        h += "".join(f"<td>{' '.join(k[cot][:30])}" for cot in ("lech", "thieu", "thua"))
    return trang("Kho luật theo thời gian", h + "</table>")


@app.get("/van-ban")
def van_ban(so: str):
    vb, lech = store.doc(store.DE_XUAT, so), _lech()
    cac_vb = []                                    # xem thử: bỏ trạng thái duyệt của văn bản này để hiện cả đề xuất đã từ chối
    for v in store.tat_ca(store.DE_XUAT):
        cac_vb.append({**v, "duyet": {}} if v["so_hieu"] == so else v)
    model = e(str(vb.get("agent", {}).get("model")))
    h = (f"<p class=mo>Hiệu lực {vb['ngay_hieu_luc']} · {len(vb['lenh'])} lệnh · agent: {model}</p>"
         f"<form method=post action=/duyet><input type=hidden name=vb value='{so}'>"
         f"<input type=hidden name=khoa value='*'>"
         f"<button name=tt value={store.DUYET}>Duyệt cả văn bản</button></form>")
    for goc in store.tat_ca(store.GOC):
        bo = goc["so_hieu"]
        dieu, loi = store.dung(goc, cac_vb, nhan=(store.DUYET, store.CHO))
        h += "".join(f"<p class=lech>Không áp được: {e(s)}</p>" for s in loi if s.startswith(so))
        for x in vb["lenh"]:
            if x["bo_luat"] == bo and x["lenh"] == "doi_ngay":
                h += _the(vb, bo, "*", f"Đổi ngày có hiệu lực của bộ luật thành {x['ngay']}", [x], "", "", None)
        for so_dieu, cac_ban in dieu.items():
            i = next((i for i, c in enumerate(cac_ban) if c["nguon"] == so), None)    # chunk do văn bản này tạo ra
            if i is None:
                continue
            ban_truoc = cac_ban[i - 1] if i else None
            trai, phai = doi_chieu(_chu(ban_truoc), _chu(cac_ban[i]))
            lenh = [x for x in vb["lenh"] if x["bo_luat"] == bo and x["dieu"] == so_dieu]
            h += _the(vb, bo, so_dieu, f"{ten_ngan(bo)} · Điều {so_dieu}", lenh, trai, phai, lech.get((bo, so_dieu, so)))
    return trang(f"{so} — {vb['ten']}", h)


TEN_NGAN = {"100/2015/QH13": "BLHS", "101/2015/QH13": "BLTTHS", "91/2015/QH13": "BLDS", "92/2015/QH13": "BLTTDS"}


def ten_ngan(bo: str) -> str:
    return TEN_NGAN.get(bo, bo)


def _the(vb: dict, bo: str, ma: str, ten: str, lenh: list[dict], trai: str, phai: str, lech: list[str] | None) -> str:
    """Một thẻ đề xuất: tên Điều, trạng thái, chỉ dẫn, đối chiếu, nút duyệt."""
    tt = store.trang_thai(vb, bo, ma)
    h = (f"<div class=the id='{bo}-{ma}'><b><a href='/dieu?bo={bo}&so={ma}'>{e(ten)}</a></b> "
         f"<span class='nhan {tt}'>{NHAN[tt]}</span>")
    if lech:
        h += " <span class='nhan lech'>lệch VBHN</span>"
    for x in lenh:                                                          # chỉ dẫn của văn bản sửa đổi
        khoan = f" khoản {x['khoan']}" if x.get("khoan") else ""
        diem = f" điểm {x['diem']}" if x.get("diem") else ""
        h += f"<div class=mo>[{x['lenh']}{khoan}{diem}] {e(x['chi_dan'])}</div>"
    if trai or phai:
        h += f"<div class=hai><div>{trai}</div><div>{phai}</div></div>"
    if lech:
        h += "<div class='mo lech'>" + "<br>".join(map(e, lech)) + "</div>"
    h += (f"<p><form method=post action=/duyet><input type=hidden name=vb value='{vb['so_hieu']}'>"
          f"<input type=hidden name=khoa value='{bo} {ma}'>"
          f"<button name=tt value={store.DUYET}>Duyệt</button>"
          f"<button name=tt value={store.TU_CHOI}>Từ chối</button></form></div>")
    return h


@app.post("/duyet")
def duyet(vb: str = Form(), khoa: str = Form(), tt: str = Form()):
    """Ghi trạng thái duyệt của một Điều (khoa = 'bộ luật số_điều') hoặc cả văn bản (khoa = '*'), rồi dựng lại kho."""
    v = store.doc(store.DE_XUAT, vb)
    if khoa == "*":
        cac_khoa = {f"{x['bo_luat']} {x['dieu']}" for x in v["lenh"]}
    else:
        cac_khoa = {khoa}
    v["duyet"] = {**v.get("duyet", {}), **dict.fromkeys(cac_khoa, tt)}
    store.ghi(store.DE_XUAT, v)
    store.dung_kho()
    return RedirectResponse(f"/van-ban?so={vb}#{khoa.replace(' ', '-')}", status_code=303)


@app.get("/dieu")
def dieu(bo: str, so: str, ngay: str = ""):
    ngay = ngay or store.hom_nay()
    k = store.doc(store.KHO, bo)
    cac_ban = k["dieu"].get(so, [])
    hien = store.tai_ngay({so: cac_ban}, ngay).get(so)
    ds = list(k["dieu"])                                        # mọi số Điều của bộ luật, để đi tới Điều trước / sau
    i = ds.index(so) if so in ds else 0

    h = (f"<form><input type=hidden name=bo value='{bo}'>Điều <input name=so value='{e(so)}' size=5> "
         f"ngày <input type=date name=ngay value='{ngay}'> <button>Xem</button></form> ")
    if i:
        h += f"<a href='/dieu?bo={bo}&so={ds[i - 1]}&ngay={ngay}'>← Điều {ds[i - 1]}</a> · "
    if i + 1 < len(ds):
        h += f"<a href='/dieu?bo={bo}&so={ds[i + 1]}&ngay={ngay}'>Điều {ds[i + 1]} →</a>"

    if hien:
        vi_tri = " › ".join(e(hien[cap]) for cap in ("phan", "chuong", "muc", "tieu_muc") if hien.get(cap))
        h += f"<h2>Có hiệu lực ngày {ngay}</h2><p class=mo>{vi_tri}</p><div class=hai><div>{e(_chu(hien))}</div></div>"
    else:
        h += f"<h2>Ngày {ngay}: không có hiệu lực (chưa có hoặc đã bãi bỏ)</h2>"

    h += "<h2>Các chunk theo thời gian</h2><table><tr><th>Từ<th>Đến<th>Nguồn<th>Thay đổi so với chunk trước"
    for j, c in enumerate(cac_ban):
        if j:                                                   # chunk sau: chỉ tô chỗ khác chunk trước
            khac = doi_chieu(_chu(cac_ban[j - 1]), _chu(c))[1]
            nguon = f"<a href='/van-ban?so={c['nguon']}#{bo}-{so}'>{c['nguon']}</a>"
        else:                                                   # chunk đầu: bản gốc
            khac = e(_chu(c))
            nguon = c["nguon"]
        h += f"<tr><td>{c['tu']}<td>{c['den'] or 'nay'}<td>{nguon}<td style='white-space:pre-wrap'>{khac}"
    return trang(f"{k['ten']} — Điều {so}", h + "</table>")
