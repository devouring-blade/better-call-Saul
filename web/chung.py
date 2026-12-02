"""Phần dùng chung của trang web: thư mục mẫu, bộ lọc Jinja, so sánh hai bản, chạy lệnh, người duyệt."""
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

GOC = Path(__file__).resolve().parent
GOC = Path(__file__).resolve().parent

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

tpl.env.globals["phien_ban_css"] = lambda: int((GOC / "static" / "style.css").stat().st_mtime)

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
                 ten_phai: str = "Đề xuất", chi_doi: bool = False) -> Markup:
    """Bảng diff hai cột theo dòng, trong dòng đổi tô theo từ. chi_doi: chỉ hiện dòng có thay đổi."""
    a = (cu or "").split("\n") if cu else []
    b = (moi or "").split("\n") if moi else []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    hang = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(0 if chi_doi else i2 - i1):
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

def _ten_nguoi_duyet() -> str:
    """Người duyệt = tài khoản Windows đang đăng nhập (đổi được bằng biến môi trường DULIEU_NGUOI_DUYET)."""
    import getpass
    import os
    return os.environ.get("DULIEU_NGUOI_DUYET") or getpass.getuser()

NGUOI_DUYET = _ten_nguoi_duyet()

tpl.env.globals["nguoi_duyet"] = NGUOI_DUYET

def _nguoi(request: Request | None = None) -> str:
    return NGUOI_DUYET

tpl.env.globals["cau_tu_trich"] = VBG.cau_tu_trich_doan

tpl.env.filters["qs"] = lambda s: quote(str(s or ""), safe="")
