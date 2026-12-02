"""Trang web duyệt và tra cứu (chạy trên máy, chỉ nghe 127.0.0.1).

  python -m web.app                 # DB chính, http://127.0.0.1:8000
  python -m web.app --db thu        # DB thử

Trang web chỉ gọi lại đúng các hàm của bản dòng lệnh (lawdata.*), nên kết quả hai cách như nhau."""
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
from functools import lru_cache
from fastapi.responses import Response
from urllib.parse import quote
from web import van_ban_goc as VBG

from web.chung import GOC, tpl  # noqa: F401
from web.trang import duyet, kiem_chung, tong_quan, tra_cuu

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
for _r in (tong_quan, duyet, kiem_chung, tra_cuu):
    app.include_router(_r.router)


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
