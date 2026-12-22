"""Công cụ xuất văn bản đã soạn ra file Word. File nằm ở agent/data, web/conversations.py cho người dùng tải."""
from __future__ import annotations

import re
import unicodedata
import uuid
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from langchain_core.tools import tool

from agent.tools.schemas import SoanVanBan

DATA = Path(__file__).resolve().parents[1] / "data"
QUOC_HIEU = ("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", "Độc lập - Tự do - Hạnh phúc", "")


def _ten_file(tieu_de: str) -> str:
    """'Đơn khởi kiện' -> 'don_khoi_kien_5b96a0.docx'."""
    khong_dau = unicodedata.normalize("NFKD", tieu_de.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", khong_dau).strip("_")[:40] + f"_{uuid.uuid4().hex[:6]}.docx"


def _dung_van_ban(tieu_de: str, noi_dung: str):
    """Quốc hiệu, tiêu đề ở giữa trang, rồi từng dòng nội dung; dòng '# ...' in đậm."""
    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(13)
    for dong in (*QUOC_HIEU, tieu_de.upper()):
        p = doc.add_paragraph(dong)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if dong:
            p.runs[0].bold = True
    p.runs[0].font.size = Pt(15)                        # đoạn cuối vừa thêm là tiêu đề
    for dong in noi_dung.splitlines():
        if dong.startswith("# "):
            doc.add_paragraph().add_run(dong[2:].strip()).bold = True
        else:
            doc.add_paragraph(dong)
    return doc


@tool(args_schema=SoanVanBan)
def soan_van_ban(tieu_de: str, noi_dung: str) -> dict:
    """Xuất một văn bản pháp lý đã soạn (đơn khởi kiện, đơn tố giác, hợp đồng, văn bản tư vấn ...) ra file Word để
    người dùng tải. Chỉ gọi khi người dùng muốn có văn bản."""
    try:
        doc = _dung_van_ban(tieu_de, noi_dung)
    except ValueError:                                  # ký tự điều khiển, Word không chứa được
        return {"loi": "tiêu đề hoặc nội dung có ký tự không ghi được ra Word"}
    DATA.mkdir(exist_ok=True)
    ten = _ten_file(tieu_de)
    doc.save(DATA / ten)
    return {"file": ten, "duong_dan_tai": f"/tai/{ten}"}
