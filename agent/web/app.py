"""Ghép ba nhóm đường dẫn (tài khoản, hội thoại, chat) thành ứng dụng web, và trả trang chủ."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from agent.web import accounts, chat, conversations

GIAO_DIEN = Path(__file__).resolve().parent / "index.html"
app = FastAPI(title="Better Call Saul - luật sư AI")
for phan in (accounts, conversations, chat):
    app.include_router(phan.duong)


@app.get("/", response_class=HTMLResponse)
def trang_chu():
    return GIAO_DIEN.read_text(encoding="utf-8")
