"""Hiển thị văn bản gốc (file Word lưu trong cột file_goc của DB) và tìm vùng cần đánh dấu.

Nguồn luôn là DB: file_goc là đúng bản đã dùng khi nạp, nên đường dẫn trích dẫn trỏ tới đúng chữ đã dựng tầng 1.
"""
from __future__ import annotations

import io
import re

from lawdata.kho import config
from lawdata.doc.chuan_hoa import chuan_hoa_dong

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
BANG_CO_FILE = [("bo_luat", "bo_luat"), ("van_ban_sua_doi", "van_ban_sua_doi"),
                ("nghi_quyet_hdtp", "nghi_quyet_hdtp"), ("an_le", "an_le"), ("van_ban_hop_nhat", "van_ban_hop_nhat")]
TEN_LOAI = {"bo_luat": "Bộ luật (bản gốc)", "van_ban_sua_doi": "Văn bản sửa đổi", "nghi_quyet_hdtp": "Nghị quyết HĐTP",
            "an_le": "Án lệ", "van_ban_hop_nhat": "Văn bản hợp nhất"}


def lay_file_goc(conn, so_hieu: str) -> dict | None:
    for bang, nhom in BANG_CO_FILE:
        cot_ten = "ten" if bang != "van_ban_hop_nhat" else "so_hieu AS ten"
        r = conn.execute(f"SELECT so_hieu, {cot_ten}, file_goc FROM {bang} WHERE so_hieu=%s", (so_hieu,)).fetchone()
        if r:
            ten_file = f"{so_hieu.replace('/', '-')}.docx"
            try:
                ten_file = config.duong_dan(config.tim(nhom, so_hieu)["file"]).name
            except Exception:  # noqa: BLE001
                pass
            return {"bang": bang, "loai": TEN_LOAI[bang], "so_hieu": r["so_hieu"], "ten": r["ten"],
                    "file_goc": bytes(r["file_goc"]), "ten_file": ten_file}
    return None


def doc_doan(file_goc: bytes) -> list[dict]:
    """Mọi paragraph của file Word theo đúng thứ tự (kể cả trong bảng), kèm kiểu trình bày cơ bản."""
    import docx
    tl = docx.Document(io.BytesIO(file_goc))
    out = []
    for p in tl.element.body.iter(W + "p"):
        chu = ""
        dam = nghieng = False
        for el in p.iter():
            if el.tag == W + "t":
                chu += el.text or ""
            elif el.tag == W + "tab":
                chu += " "
            elif el.tag in (W + "br", W + "cr"):
                chu += "\n"
            elif el.tag == W + "b" and el.get(W + "val") not in ("0", "false"):
                dam = True
            elif el.tag == W + "i" and el.get(W + "val") not in ("0", "false"):
                nghieng = True
        jc = p.find(f"{W}pPr/{W}jc")
        canh = jc.get(W + "val") if jc is not None else ""
        if not chu.strip():
            continue
        out.append({"i": len(out), "chu": chu, "chuan": chuan_hoa_dong(chu.replace("\n", " ")),
                    "dam": dam, "nghieng": nghieng, "giua": canh in ("center", "both") and len(chu) < 120 and canh == "center"})
    return out


RE_DAU_CAU_TRUC = re.compile(r"^(?:Điều\s+\d+[a-zđ]?\s*\.|(?i:Chương)\s+[IVXLC]+\b|(?i:Mục)\s+\d+|(?i:Phần thứ)\s)")


def vung_dieu(doan: list[dict], so_dieu: str) -> tuple[int, int] | None:
    """Vùng paragraph của 'Điều N.' trong văn bản (bỏ qua các lần nhắc trong ngoặc kép)."""
    rx = re.compile(rf"^Điều\s+{re.escape(so_dieu)}\s*\.")
    bd = next((d["i"] for d in doan if rx.match(d["chuan"])), None)
    if bd is None:
        return None
    kt = next((d["i"] for d in doan[bd + 1:] if RE_DAU_CAU_TRUC.match(d["chuan"])), len(doan))
    return bd, kt


def _do_sau(s: str, d: int) -> int:
    for ch in s:
        if ch == "“":
            d += 1
        elif ch == "”":
            d -= 1
    return d


def vung_cau(doan: list[dict], tim: str) -> tuple[int, int] | None:
    """Vùng của một câu dẫn (văn bản sửa đổi): paragraph chứa câu + nội dung trích trong ngoặc kép theo sau."""
    khoa = chuan_hoa_dong(tim)[:80]
    if not khoa:
        return None
    bd = next((d["i"] for d in doan if khoa in d["chuan"]), None)
    if bd is None:
        # câu dẫn trong DB có thể đã được nối nhiều dòng: thử 40 ký tự đầu
        bd = next((d["i"] for d in doan if khoa[:40] in d["chuan"]), None)
    if bd is None:
        return None
    kt = bd + 1
    if doan[bd]["chuan"].rstrip().endswith("như sau:"):
        d = 0
        j = bd + 1
        while j < len(doan) and (d > 0 or doan[j]["chuan"].startswith("“")):
            d = max(0, _do_sau(doan[j]["chuan"], d))
            j += 1
            if d == 0:
                break
        kt = max(kt, j)
    return bd, kt


def vung_vi_tri(doan: list[dict], vi_tri: str) -> tuple[int, int] | None:
    """Định vị chính xác một chỉ dẫn theo vị trí trong văn bản sửa đổi ('điểm a khoản 4 Điều 1'):
    tìm 'Điều D.' của chính văn bản (ngoài ngoặc kép), rồi khoản 'K.' trong Điều đó, rồi điểm 'X)'."""
    m = re.match(r"^(?:điểm\s+(?P<diem>[a-zđ])\s+)?(?:khoản\s+(?P<khoan>\d+)\s+)?Điều\s+(?P<dieu>\d+[a-zđ]?)$", vi_tri.strip())
    if not m:
        return None
    sau = 0  # độ sâu ngoặc kép
    cap = [("dieu", rf"^Điều\s+{re.escape(m['dieu'])}\s*\.")]
    if m["khoan"]:
        cap.append(("khoan", rf"^{m['khoan']}\.\s"))
    if m["diem"]:
        cap.append(("diem", rf"^{m['diem']}\)\s"))
    buoc, bd = 0, None
    for d in doan:
        s = d["chuan"]
        if sau == 0 and not s.startswith("“"):
            if re.match(cap[buoc][1], s):
                buoc += 1
                if buoc == len(cap):
                    bd = d["i"]
                    break
            elif buoc > 0 and re.match(r"^Điều\s+\d+", s):
                return None  # đã sang Điều khác của văn bản mà chưa thấy khoản/điểm
        sau = max(0, _do_sau(s, sau))
    if bd is None:
        return None
    # mở rộng qua nội dung trích (ngoặc kép) đi kèm
    kt, sau = bd + 1, 0
    j = bd + 1
    while j < len(doan) and (sau > 0 or doan[j]["chuan"].startswith("“")):
        sau = max(0, _do_sau(doan[j]["chuan"], sau))
        j += 1
        kt = j
        if sau == 0:
            break
    return bd, kt


def cau_tu_trich_doan(trich: str | None) -> str:
    """Lấy câu dẫn từ trich_doan của lệnh ('<câu dẫn> “<nội dung>”')."""
    if not trich:
        return ""
    return trich.split(" “")[0].strip()
