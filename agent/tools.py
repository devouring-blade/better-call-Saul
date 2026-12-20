"""Các công cụ của agent luật sư. Mỗi công cụ: một mô tả (JSON schema gửi cho Claude) và một hàm Python chạy tại máy.

Dữ liệu lấy từ hai phần trước của hệ thống:
  phần 1 (kho_luat.kho)  bản Điều luật có hiệu lực vào một ngày, lịch sử sửa đổi, văn bản hướng dẫn
  phần 2 (retrieval.search)     bộ tìm Điều luật gộp RRF
         (retrieval.companion)  bảng tra "Điều đi kèm" thống kê từ bản án
         (retrieval.llm)        bước lọc: LLM chọn trong các Điều tìm được và Điều bảng tra đề cử
         (retrieval.graph)      đồ thị dẫn chiếu giữa các Điều
Ngoài ra có công cụ tính ngày, tính lãi và soạn văn bản ra file Word. Tìm trên web là công cụ chạy phía Anthropic
(web_search), chỉ trong vài trang pháp luật chính thống, dùng cho văn bản ngoài bốn bộ luật.
"""
from __future__ import annotations

import calendar
import difflib
import json
import re
import unicodedata
import uuid
from datetime import date, timedelta
from functools import cache
from pathlib import Path

from kho_luat import kho
from retrieval import companion, graph, llm
from retrieval.bm25 import BM25
from retrieval.chunk import doc_dieu, ma
from retrieval.search import TimKiem

DATA = Path(__file__).resolve().parent / "data"
SO_HIEU = {"BLHS": "100/2015/QH13", "BLTTHS": "101/2015/QH13", "BLDS": "91/2015/QH13", "BLTTDS": "92/2015/QH13"}
TEN_BO = {"BLHS": "Bộ luật Hình sự 2015", "BLTTHS": "Bộ luật Tố tụng hình sự 2015", "BLDS": "Bộ luật Dân sự 2015",
          "BLTTDS": "Bộ luật Tố tụng dân sự 2015"}
BO = list(SO_HIEU)
UNG_VIEN = 50   # số Điều bộ tìm đưa vào bảng tra
TRANG_WEB = ["thuvienphapluat.vn", "vbpl.vn", "luatvietnam.vn", "chinhphu.vn", "anle.toaan.gov.vn", "toaan.gov.vn",
             "quochoi.vn", "moj.gov.vn"]


# ---------- dữ liệu dùng chung, nạp khi cần ----------

@cache
def tim_kiem() -> TimKiem:
    return TimKiem()


@cache
def do_thi():
    ds = doc_dieu()
    return graph.dung(ds), {ma(d): d for d in ds}


@cache
def chi_muc_huong_dan():
    """BM25 trên từng Điều của các văn bản hướng dẫn (Nghị quyết HĐTP ...)."""
    muc = []
    for vb in kho.tat_ca("huong_dan"):
        for d in vb.get("dieu") or []:
            muc.append((vb["so_hieu"], d["so"], f"{d.get('tieu_de') or ''}\n{d.get('noi_dung') or ''}"))
    return muc, BM25([f"{vb_ten(s)} {t}" for s, _, t in muc])


def vb_ten(so_hieu: str) -> str:
    vb = kho.doc("huong_dan", so_hieu)
    return vb["ten"] if vb else so_hieu


def _bo(x: str) -> str:
    x = (x or "").strip().upper()
    if x not in SO_HIEU:
        raise ValueError(f"bo_luat phải là một trong {BO}")
    return x


def _so(x) -> str:
    m = re.search(r"\d+[a-z]?", str(x))
    if not m:
        raise ValueError("so_dieu phải là số Điều, ví dụ 173")
    return m.group()


def _ngay(x: str | None) -> str | None:
    if not x:
        return None
    date.fromisoformat(x)
    return x


def cat(van_ban: str, so_tu: int) -> str:
    tu = van_ban.split()
    return " ".join(tu[:so_tu]) + (" ..." if len(tu) > so_tu else "")


def _ly_do(cac_ly_do: list[dict], hang: dict[str, int]) -> str:
    """Một câu, theo Điều neo đứng cao nhất trong kết quả tìm (gần với Điều chính của vụ việc nhất)."""
    r = min(cac_ly_do, key=lambda x: hang.get(x["tu"], len(hang)))
    bo, so = r["tu"].split(" - ")
    cach = "nhắc cùng Điều {} trong nhận định của" if r["bang"] == "nhan_dinh" else "đi kèm Điều {} trong"
    return f"{cach.format(f'{so} {bo}')} {r['confidence']:.0%} bản án ({r['support']} bản án)"


# ---------- các công cụ ----------

def tim_dieu_luat(cau_hoi: str, khai_niem: list[str] | None = None, doan_gia_dinh: str = "") -> dict:
    """Bộ tìm lấy 50 Điều -> bảng tra đề cử thêm 15 Điều tòa hay áp dụng kèm -> LLM chọn các Điều cần viện dẫn.
    Điều bảng tra đề cử mà LLM không chọn trả riêng trong co_the_lien_quan, để agent hỏi lại người dùng."""
    ts = tim_kiem()
    _, dieu = do_thi()
    ds = companion.de_cu(ts.tim(cau_hoi, khai_niem, doan_gia_dinh, top=UNG_VIEN))
    cac_ma = [x["ma"] for x in ds]
    try:
        chon = llm.chon_loc(cac_ma, llm.hoi(llm.LOC, llm.de_loc(cau_hoi, cac_ma, dieu))[0])
    except Exception:                                                    # không gọi được LLM: dùng thẳng kết quả tìm
        chon = []
    da_loc = bool(chon)
    chon = chon or cac_ma[:10]
    truy = " ".join([cau_hoi, *(khai_niem or [])])
    hang, cua = {m: i for i, m in enumerate(cac_ma)}, {x["ma"]: x for x in ds}
    mo_ta = lambda m: {"dieu": m, "bo_luat": TEN_BO[m.split(" - ")[0]], "ten_dieu": (dieu.get(m) or {}).get("tieu_de")}
    ly_do = lambda m: {"ly_do": _ly_do(cua[m]["ly_do"], hang)} if cua[m]["ly_do"] else {}
    return {"ket_qua": [mo_ta(m) | {"doan_khop": cat(ts.doan_khop(m, truy), 90), "nguon": cua[m]["nguon"]} | ly_do(m)
                        for m in chon],
            "co_the_lien_quan": [mo_ta(m) | ly_do(m) for m in cac_ma if cua[m]["nguon"] == "di_kem" and m not in chon][:5],
            "ghi_chu": ("ket_qua là các Điều đã được lọc là cần cho câu hỏi" if da_loc else
                        "Không lọc được, ket_qua là 10 Điều khớp câu hỏi nhất") +
                       "; đây mới là đoạn khớp nhất, hãy đọc toàn văn Điều (doc_dieu_luat) trước khi viện dẫn. nguon: "
                       "truy_xuat = khớp câu hỏi; di_kem = không khớp câu hỏi nhưng tòa hay áp dụng kèm một Điều đứng "
                       "đầu; ca_hai = cả hai. co_the_lien_quan là các Điều tòa hay áp dụng kèm nhưng chưa đủ tình tiết "
                       "để viện dẫn: không viện dẫn chúng, chỉ dùng để biết cần hỏi người dùng thêm tình tiết nào. "
                       "ly_do là thống kê từ bản án, không phải căn cứ pháp lý."}


def doc_dieu_luat(bo_luat: str, so_dieu: str, ngay: str | None = None) -> dict:
    bo, so, ngay = _bo(bo_luat), _so(so_dieu), _ngay(ngay)
    d = kho.lay_dieu(SO_HIEU[bo], so, ngay)
    if not d:
        ls = kho.lich_su(SO_HIEU[bo], so)
        if not ls:
            return {"loi": f"{TEN_BO[bo]} không có Điều {so}."}
        return {"loi": f"Điều {so} {TEN_BO[bo]} không có hiệu lực vào ngày {ngay or 'hôm nay'} "
                       f"(chưa có hiệu lực, hết hiệu lực hoặc bị bãi bỏ). Xem lich_su_dieu_luat."}
    hd = kho.huong_dan(SO_HIEU[bo], so, ngay)
    return {"dieu": f"Điều {so}. {d.get('tieu_de') or ''}", "bo_luat": TEN_BO[bo],
            "vi_tri": " / ".join(x for x in (d.get("phan"), d.get("chuong"), d.get("muc")) if x),
            "hieu_luc": {"tu": d["tu"], "den": d["den"], "theo_van_ban": d["nguon"]},
            "noi_dung": d.get("noi_dung") or "",
            "van_ban_huong_dan": [{"so_hieu": h["so_hieu"], "ten": h["ten"]} for h in hd],
            "so_ban_trong_lich_su": len(kho.lich_su(SO_HIEU[bo], so))}


def lich_su_dieu_luat(bo_luat: str, so_dieu: str) -> dict:
    bo, so = _bo(bo_luat), _so(so_dieu)
    ls = kho.lich_su(SO_HIEU[bo], so)
    if not ls:
        return {"loi": f"{TEN_BO[bo]} không có Điều {so}."}
    return {"dieu": f"Điều {so} {TEN_BO[bo]}",
            "cac_ban": [{"tu": b["tu"], "den": b["den"], "theo_van_ban": b["nguon"], "bai_bo": b["bai_bo"],
                         "tieu_de": b.get("tieu_de"), "noi_dung": cat(b.get("noi_dung") or "", 600)} for b in ls]}


def so_sanh_dieu(bo_luat: str, so_dieu: str, ngay_cu: str, ngay_moi: str | None = None) -> dict:
    """Chỗ khác nhau giữa bản có hiệu lực ngày ngay_cu và bản có hiệu lực ngày ngay_moi (mặc định hôm nay)."""
    bo, so = _bo(bo_luat), _so(so_dieu)
    cu, moi = (kho.lay_dieu(SO_HIEU[bo], so, _ngay(n)) for n in (ngay_cu, ngay_moi))
    for ban, n in ((cu, ngay_cu), (moi, ngay_moi or "hôm nay")):
        if not ban:
            return {"loi": f"Điều {so} {TEN_BO[bo]} không có hiệu lực vào ngày {n}. Xem lich_su_dieu_luat."}

    def mo_ta(b):
        return {"tu": b["tu"], "den": b["den"], "theo_van_ban": b["nguon"], "tieu_de": b.get("tieu_de")}

    kq = {"dieu": f"Điều {so} {TEN_BO[bo]}", "ban_cu": mo_ta(cu), "ban_moi": mo_ta(moi)}
    if cu["tu"] == moi["tu"]:
        return kq | {"thay_doi": [], "ghi_chu": "Hai ngày rơi vào cùng một bản: Điều không thay đổi."}
    a, b = (re.findall(r"\S+", x.get("noi_dung") or "") for x in (cu, moi))
    thay_doi = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            thay_doi.append({"ngu_canh": " ".join(a[max(0, i1 - 10):i1]),
                             "bo": cat(" ".join(a[i1:i2]), 80), "them": cat(" ".join(b[j1:j2]), 80)})
    return kq | {"thay_doi": thay_doi[:40],
                 "ghi_chu": "'ngu_canh' là các chữ đứng ngay trước chỗ sửa trong bản cũ. Đọc toàn văn từng bản bằng "
                            "doc_dieu_luat trước khi viện dẫn; với BLHS cân nhắc bản có lợi cho người phạm tội."}


def dieu_lien_quan(bo_luat: str, so_dieu: str) -> dict:
    bo, so = _bo(bo_luat), _so(so_dieu)
    g, dieu = do_thi()
    m = f"{bo} - {so}"
    if m not in dieu:
        return {"loi": f"Không có {m} trong kho hiện hành."}

    def mo_ta(x):
        return {"dieu": x, "ten_dieu": dieu[x]["tieu_de"]} if x in dieu else {"dieu": x}

    d = dieu[m]
    cung_chuong = [x for x, v in dieu.items() if v["bo_luat"] == bo and v["chuong"] == d["chuong"]]
    return {"dieu": m, "ten_dieu": d["tieu_de"], "chuong": d["chuong"],
            "dan_chieu": [mo_ta(x) for x in sorted(g.get(m, ()))],
            "cung_chuong": [mo_ta(x) for x in cung_chuong][:60]}


def dieu_di_kem(bo_luat: str, so_dieu: str, loai_an: str | None = None) -> dict:
    m = f"{_bo(bo_luat)} - {_so(so_dieu)}"
    _, dieu = do_thi()
    if m not in dieu:
        return {"loi": f"Không có {m} trong kho hiện hành."}
    ds = [x | {"ten": (dieu.get(x["ma"]) or {}).get("tieu_de")} for x in companion.dieu_di_kem(m, loai_an or None)]
    return {"dieu": m, "ten_dieu": dieu[m]["tieu_de"], "di_kem": ds,
            "ghi_chu": "confidence = tỉ lệ bản án áp dụng Điều chính mà tòa áp dụng cả Điều này; support = số bản án đó. "
                       "Đây là thống kê thực tiễn, không phải căn cứ pháp lý: đọc toàn văn Điều trước khi viện dẫn."
                       if ds else "Kho bản án có quá ít vụ áp dụng Điều này nên không có thống kê."}


def muc_luc(bo_luat: str, chuong: str = "") -> dict:
    bo = _bo(bo_luat)
    _, dieu = do_thi()
    ds = [v for v in dieu.values() if v["bo_luat"] == bo]
    if not chuong:
        thu_tu = list(dict.fromkeys((v["phan"] or "", v["chuong"] or "") for v in ds))
        return {"bo_luat": TEN_BO[bo], "cac_chuong": [{"phan": p, "chuong": c} for p, c in thu_tu]}
    khop = [v for v in ds if chuong.lower() in (v["chuong"] or "").lower()]
    if not khop:
        return {"loi": "Không thấy chương nào khớp; gọi muc_luc không có chuong để xem danh sách."}
    return {"bo_luat": TEN_BO[bo], "chuong": khop[0]["chuong"],
            "cac_dieu": [{"dieu": f"Điều {v['so_dieu']}", "ten": v["tieu_de"], "muc": v["muc"]} for v in khop]}


def tim_van_ban_huong_dan(truy_van: str, so_ket_qua: int = 5) -> dict:
    muc, bm = chi_muc_huong_dan()
    d = bm.diem(truy_van)
    tt = [int(i) for i in d.argsort()[::-1][:max(1, min(int(so_ket_qua), 15))] if d[i] > 0]
    return {"ket_qua": [{"so_hieu": muc[i][0], "ten_van_ban": vb_ten(muc[i][0]), "dieu": muc[i][1],
                         "trich": cat(muc[i][2], 80)} for i in tt]}


def doc_van_ban_huong_dan(so_hieu: str, dieu: str = "") -> dict:
    vb = kho.doc("huong_dan", so_hieu.strip())
    if not vb:
        ds = [v["so_hieu"] for v in kho.tat_ca("huong_dan")]
        return {"loi": f"Không có văn bản {so_hieu}. Các văn bản hướng dẫn trong kho: {ds}"}
    dau = {"so_hieu": vb["so_hieu"], "ten": vb["ten"], "co_quan": vb.get("co_quan"),
           "hieu_luc_tu": vb.get("ngay_hieu_luc"), "het_hieu_luc": None,
           "huong_dan_cho": {next((b for b, s in SO_HIEU.items() if s == k), k): v
                             for k, v in (vb.get("huong_dan_cho") or {}).items()}}
    if dieu:
        so = _so(dieu)
        d = next((x for x in vb.get("dieu") or [] if x["so"] == so), None)
        if not d:
            return dau | {"loi": f"Văn bản không có Điều {so}."}
        return dau | {"dieu": f"Điều {so}. {d.get('tieu_de') or ''}", "noi_dung": d.get("noi_dung") or ""}
    return dau | {"cac_dieu": [f"Điều {x['so']}. {x.get('tieu_de') or ''}" for x in vb.get("dieu") or []]}


def _cong_thang(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def tinh_ngay(ngay_bat_dau: str, so_luong: int = 0, don_vi: str = "ngay", ngay_ket_thuc: str = "") -> dict:
    """Cộng thời hạn vào một ngày, hoặc đếm số ngày giữa hai ngày. Không tự áp quy tắc tính thời hạn của luật."""
    a = date.fromisoformat(ngay_bat_dau)
    if ngay_ket_thuc:
        b = date.fromisoformat(ngay_ket_thuc)
        return {"tu": a.isoformat(), "den": b.isoformat(), "so_ngay": (b - a).days}
    don_vi = don_vi.lower()
    if don_vi.startswith("ngay"):
        kq = a + timedelta(days=int(so_luong))
    elif don_vi.startswith("tuan"):
        kq = a + timedelta(weeks=int(so_luong))
    elif don_vi.startswith("thang"):
        kq = _cong_thang(a, int(so_luong))
    elif don_vi.startswith("nam"):
        kq = _cong_thang(a, 12 * int(so_luong))
    else:
        raise ValueError("don_vi: ngay, tuan, thang hoặc nam")
    thu = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"][kq.weekday()]
    return {"ngay_bat_dau": a.isoformat(), "cong": f"{so_luong} {don_vi}", "ket_qua": kq.isoformat(), "thu": thu}


def tinh_lai(so_tien: float, lai_suat_nam: float, tu_ngay: str, den_ngay: str) -> dict:
    """Lãi đơn theo ngày: tiền × lãi suất năm × số ngày / 365."""
    n = (date.fromisoformat(den_ngay) - date.fromisoformat(tu_ngay)).days
    lai = float(so_tien) * float(lai_suat_nam) / 100 * n / 365
    return {"so_ngay": n, "lai_suat_nam_phan_tram": lai_suat_nam, "tien_lai": round(lai),
            "tong_goc_va_lai": round(float(so_tien) + lai), "cach_tinh": "gốc × lãi suất năm × số ngày / 365"}


def soan_van_ban(tieu_de: str, noi_dung: str) -> dict:
    """Ghi văn bản (đơn, hợp đồng, bản tư vấn ...) ra file Word. Dòng bắt đầu bằng '# ' là đề mục."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(13)
    for dong in ("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", "Độc lập - Tự do - Hạnh phúc", ""):
        p = doc.add_paragraph(dong)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if dong:
            p.runs[0].bold = True
    p = doc.add_paragraph(tieu_de.upper())
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].bold = True
    p.runs[0].font.size = Pt(15)
    for dong in noi_dung.splitlines():
        if dong.startswith("# "):
            doc.add_paragraph().add_run(dong[2:].strip()).bold = True
        else:
            doc.add_paragraph(dong)
    DATA.mkdir(exist_ok=True)
    khong_dau = unicodedata.normalize("NFKD", tieu_de.lower().replace("đ", "d")).encode("ascii", "ignore").decode()
    ten = re.sub(r"[^a-z0-9]+", "_", khong_dau).strip("_")[:40] + f"_{uuid.uuid4().hex[:6]}.docx"
    doc.save(DATA / ten)
    return {"file": ten, "duong_dan_tai": f"/tai/{ten}"}


# ---------- mô tả cho Claude ----------

def _s(**props):
    return {"type": "object", "properties": props, "required": [k for k, v in props.items() if v.pop("_bat_buoc", False)]}


BO_LUAT = {"type": "string", "enum": BO, "description": "BLHS, BLTTHS, BLDS hoặc BLTTDS", "_bat_buoc": True}
SO_DIEU = {"type": "string", "description": "số Điều, ví dụ 173", "_bat_buoc": True}

MO_TA = [
    {"name": "tim_dieu_luat",
     "description": "Tìm các Điều luật liên quan trong 4 bộ luật (BLHS, BLTTHS, BLDS, BLTTDS 2015, bản hiện hành). "
                    "Bộ tìm gộp nhiều tín hiệu: khớp chữ, khớp nghĩa, khái niệm pháp lý, đoạn giả định và câu hỏi đời "
                    "thường. Kết quả tốt hơn hẳn khi điền khai_niem và doan_gia_dinh. Có thể gọi nhiều lần với các "
                    "vấn đề khác nhau của cùng một vụ việc. Sau khi tìm, hệ thống thêm các Điều tòa hay áp dụng "
                    "kèm rồi lọc lại theo câu hỏi: ket_qua là các Điều cần viện dẫn (số Điều, tên, đoạn khớp nhất); "
                    "co_the_lien_quan là các Điều hay đi kèm nhưng câu hỏi chưa đủ tình tiết, dùng để hỏi lại.",
     "input_schema": _s(
         cau_hoi={"type": "string", "_bat_buoc": True,
                  "description": "câu hỏi hoặc tình tiết cần tìm, viết đầy đủ bằng tiếng Việt"},
         khai_niem={"type": "array", "items": {"type": "string"},
                    "description": "3-8 khái niệm pháp lý mà vấn đề đụng tới, gọi đúng tên như bộ luật dùng "
                                   "(vd 'tội trộm cắp tài sản', 'phạm tội chưa đạt', 'thời hiệu khởi kiện'); "
                                   "không ghi số Điều"},
         doan_gia_dinh={"type": "string",
                        "description": "đoạn 60-120 từ viết theo văn phong điều luật, như thể trích từ Điều luật quy "
                                       "định đúng vấn đề này; không ghi số Điều"})},
    {"name": "doc_dieu_luat",
     "description": "Đọc toàn văn một Điều luật, bản có hiệu lực vào ngày chỉ định (mặc định hôm nay), kèm văn bản "
                    "đã sửa nó và các văn bản hướng dẫn đang áp dụng. Dùng ngày xảy ra hành vi / giao dịch khi cần "
                    "xác định luật áp dụng tại thời điểm đó.",
     "input_schema": _s(bo_luat=dict(BO_LUAT), so_dieu=dict(SO_DIEU),
                        ngay={"type": "string", "description": "YYYY-MM-DD; bỏ trống = hôm nay"})},
    {"name": "lich_su_dieu_luat",
     "description": "Danh sách các bản của một Điều luật theo thời gian (ngày hiệu lực, văn bản sửa đổi, bãi bỏ); nội "
                    "dung mỗi bản bị cắt ngắn. Chỉ dùng để biết Điều đã được sửa khi nào. Muốn biết sửa chỗ nào thì "
                    "dùng so_sanh_dieu; muốn đọc toàn văn bản cũ thì dùng doc_dieu_luat với ngay.",
     "input_schema": _s(bo_luat=dict(BO_LUAT), so_dieu=dict(SO_DIEU))},
    {"name": "so_sanh_dieu",
     "description": "So sánh hai bản của một Điều luật: bản có hiệu lực ngày ngay_cu và bản có hiệu lực ngày ngay_moi "
                    "(mặc định hôm nay). Trả về đủ từng chỗ bị bỏ / được thêm, trên toàn văn. Đây là cách chính để "
                    "xem một Điều đã thay đổi gì: dùng mỗi khi vụ việc xảy ra trước ngày Điều được sửa (doc_dieu_luat "
                    "báo so_ban_trong_lich_su > 1), để xem luật cũ hay luật mới có lợi hơn (BLHS Điều 7).",
     "input_schema": _s(bo_luat=dict(BO_LUAT), so_dieu=dict(SO_DIEU),
                        ngay_cu={"type": "string", "description": "YYYY-MM-DD, thường là ngày xảy ra vụ việc",
                                 "_bat_buoc": True},
                        ngay_moi={"type": "string", "description": "YYYY-MM-DD; bỏ trống = hôm nay"})},
    {"name": "dieu_lien_quan",
     "description": "Các Điều được Điều này dẫn chiếu tới hoặc dẫn chiếu tới Điều này (kể cả giữa các bộ luật), và "
                    "các Điều cùng chương. Dùng để không bỏ sót quy định đi kèm (vd tình tiết giảm nhẹ, thủ tục).",
     "input_schema": _s(bo_luat=dict(BO_LUAT), so_dieu=dict(SO_DIEU))},
    {"name": "dieu_di_kem",
     "description": "Các Điều tòa án thường áp dụng kèm một Điều, thống kê từ phần quyết định của bản án (đã bỏ Điều "
                    "thủ tục). Dùng sau khi đã xác định Điều chính (tội danh, loại hợp đồng, căn cứ bồi thường ...) để "
                    "biết các Điều phần chung tòa thường áp dụng kèm, và để quyết định có cần hỏi thêm tình tiết "
                    "không. muc: gan_nhu_luon (từ 80% bản án), tuy_tinh_tiet (30-80%, có áp dụng hay không tùy tình "
                    "tiết vụ việc), hiem (dưới 30%).",
     "input_schema": _s(bo_luat=dict(BO_LUAT), so_dieu=dict(SO_DIEU),
                        loai_an={"type": "string", "enum": ["hinh_su", "dan_su"],
                                 "description": "chỉ tính trên án hình sự hoặc án dân sự; bỏ trống = cả hai"})},
    {"name": "muc_luc",
     "description": "Mục lục một bộ luật: không có chuong thì trả danh sách Phần / Chương; có chuong (một phần tên "
                    "hoặc số La Mã, vd 'Chương XVI') thì trả các Điều trong chương đó.",
     "input_schema": _s(bo_luat=dict(BO_LUAT), chuong={"type": "string"})},
    {"name": "tim_van_ban_huong_dan",
     "description": "Tìm trong các văn bản hướng dẫn áp dụng (Nghị quyết Hội đồng Thẩm phán TANDTC ...) có trong kho.",
     "input_schema": _s(truy_van={"type": "string", "_bat_buoc": True}, so_ket_qua={"type": "integer"})},
    {"name": "doc_van_ban_huong_dan",
     "description": "Đọc một văn bản hướng dẫn theo số hiệu (vd 02/2018/NQ-HĐTP): không có dieu thì trả danh sách "
                    "Điều, có dieu thì trả toàn văn Điều đó.",
     "input_schema": _s(so_hieu={"type": "string", "_bat_buoc": True}, dieu={"type": "string"})},
    {"name": "tinh_ngay",
     "description": "Tính ngày: cộng so_luong ngày / tuần / tháng / năm vào ngay_bat_dau, hoặc đếm số ngày từ "
                    "ngay_bat_dau tới ngay_ket_thuc. Chỉ là phép tính lịch; quy tắc bắt đầu tính thời hạn, ngày "
                    "nghỉ... phải tự áp theo luật (BLDS Điều 144-148).",
     "input_schema": _s(ngay_bat_dau={"type": "string", "description": "YYYY-MM-DD", "_bat_buoc": True},
                        so_luong={"type": "integer"},
                        don_vi={"type": "string", "enum": ["ngay", "tuan", "thang", "nam"]},
                        ngay_ket_thuc={"type": "string", "description": "YYYY-MM-DD"})},
    {"name": "tinh_lai",
     "description": "Tính tiền lãi đơn: gốc × lãi suất năm (%) × số ngày / 365.",
     "input_schema": _s(so_tien={"type": "number", "_bat_buoc": True},
                        lai_suat_nam={"type": "number", "description": "phần trăm mỗi năm, vd 10", "_bat_buoc": True},
                        tu_ngay={"type": "string", "_bat_buoc": True}, den_ngay={"type": "string", "_bat_buoc": True})},
    {"name": "soan_van_ban",
     "description": "Xuất một văn bản pháp lý đã soạn (đơn khởi kiện, đơn tố giác, hợp đồng, văn bản tư vấn ...) ra "
                    "file Word để người dùng tải. Chỉ gọi khi người dùng muốn có văn bản. Dòng bắt đầu bằng '# ' là "
                    "đề mục.",
     "input_schema": _s(tieu_de={"type": "string", "_bat_buoc": True}, noi_dung={"type": "string", "_bat_buoc": True})},
]
HAM = {"tim_dieu_luat": tim_dieu_luat, "doc_dieu_luat": doc_dieu_luat, "lich_su_dieu_luat": lich_su_dieu_luat,
       "so_sanh_dieu": so_sanh_dieu, "dieu_lien_quan": dieu_lien_quan, "dieu_di_kem": dieu_di_kem,
       "muc_luc": muc_luc, "tim_van_ban_huong_dan": tim_van_ban_huong_dan,
       "doc_van_ban_huong_dan": doc_van_ban_huong_dan, "tinh_ngay": tinh_ngay, "tinh_lai": tinh_lai,
       "soan_van_ban": soan_van_ban}
WEB = {"type": "web_search_20260318", "name": "web_search", "max_uses": 5, "allowed_domains": TRANG_WEB}


def chay(ten: str, dau_vao: dict) -> tuple[str, bool]:
    """Chạy một công cụ; trả (kết quả JSON, có lỗi không)."""
    if ten not in HAM:
        return json.dumps({"loi": f"không có công cụ {ten}"}, ensure_ascii=False), True
    if not isinstance(dau_vao, dict):
        return json.dumps({"loi": "đầu vào phải là JSON object"}, ensure_ascii=False), True
    try:
        kq = HAM[ten](**dau_vao)
    except (TypeError, ValueError, KeyError) as e:
        return json.dumps({"loi": f"đầu vào không hợp lệ: {e}"}, ensure_ascii=False), True
    return json.dumps(kq, ensure_ascii=False), "loi" in kq
