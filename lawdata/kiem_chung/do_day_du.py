"""Kiểm tra độ đầy đủ: có văn bản nào sửa 4 bộ luật mà kho chưa khai báo không?

  python -m lawdata.kiem_chung.do_day_du

Kho chỉ đúng khi danh sách văn bản sửa đổi trong nguon.yaml đủ. Thiếu một luật thì các phiên bản sau đó sai mà không
báo lỗi gì. Lệnh này dò bằng 4 cách, đều tất định, không đoán:

  1. VBHN: mọi luật mà các VBHN đã nạp liệt kê là "được hợp nhất" phải có trong nguon.yaml.
  2. Văn bản đã nạp: câu nào trong toàn văn các văn bản đã nạp nhắc "sửa đổi, bổ sung … <tên bộ luật>" kèm một số hiệu
     Luật/Bộ luật chưa khai báo -> ứng viên (người duyệt xem câu trích để quyết định).
  3. data_raw: file .docx trong thư mục văn bản tác động mà nguon.yaml không trỏ tới.
  4. Sổ tra cứu thủ công (lawdata/kiem_chung/kiem_tra_du.yaml): mỗi bộ luật ghi lần cuối người quản trị đối chiếu danh sách
     với lược đồ văn bản (vbpl.vn / Công báo). Chưa tra hoặc tra quá HAN_TRA_NGAY ngày -> cảnh báo. Đây là lưới duy
     nhất cho văn bản ban hành SAU VBHN mới nhất và cho BLDS (không có VBHN).
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

import yaml

from lawdata.nen import config, db
from lawdata.nen.thoi_gian import hom_nay

FILE_SO_TRA = Path(__file__).resolve().parent / "kiem_tra_du.yaml"
HAN_TRA_NGAY = 30
THU_MUC_TAC_DONG = "data_raw/02_Van_ban_tac_dong/01_Truc_tiep_4_bo_luat"


def _da_khai_bao() -> set[str]:
    n = config.doc_nguon()
    return ({x["so_hieu"] for x in n.get("bo_luat") or []} | {x["so_hieu"] for x in n.get("van_ban_sua_doi") or []}
            | {x["so_hieu"] for x in n.get("nghi_quyet_hdtp") or []}
            | {x["so_hieu"] for x in n.get("nghi_quyet_hdtp_sua_doi") or []})


def _doc_file_so() -> dict:
    if not FILE_SO_TRA.exists():
        return {}
    with open(FILE_SO_TRA, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def doc_so_tra() -> dict[str, dict]:
    """Bộ luật -> lần tra lược đồ văn bản gần nhất."""
    return {str(x["bo_luat"]): x for x in _doc_file_so().get("tra_cuu") or []}


def doc_da_xem() -> dict[str, str]:
    """File / số hiệu người quản trị đã xem và kết luận không cần khai báo -> kết luận."""
    return {str(x.get("file") or x.get("so_hieu")): x.get("ket_luan", "") for x in _doc_file_so().get("da_xem") or []}


def tu_vbhn(conn, khai_bao: set[str]) -> list[dict]:
    out = []
    for r in conn.execute("SELECT so_hieu, bo_luat, ds_hop_nhat FROM van_ban_hop_nhat ORDER BY so_hieu").fetchall():
        for x in r["ds_hop_nhat"]:
            if x["so_hieu"] not in khai_bao:
                out.append({"so_hieu": x["so_hieu"], "bo_luat": r["bo_luat"], "nguon": r["so_hieu"],
                            "ngay_hieu_luc": x.get("ngay_hieu_luc")})
    return out


def _mau_sua(ten: str) -> list[re.Pattern]:
    """Số hiệu phải đứng SÁT cụm "sửa đổi, bổ sung … <tên bộ luật>" (không lấy số hiệu khác cùng câu)."""
    so = r"(\d+/\d{4}/QH\d+)"
    t = re.escape(ten)
    return [re.compile(rf"{t}(?:\s+(?:năm \d{{4}}|số \d+/\d{{4}}/QH\d+))?\s*,?\s*(?:đã được\s+)?sửa đổi, bổ sung"
                       rf"(?: một số điều)?\s+(?:theo|bởi)\s+(?:Luật|Bộ luật)\s+số\s+{so}", re.IGNORECASE),
            re.compile(rf"(?:Luật|Bộ luật)\s+số\s+{so}\s+(?:về\s+)?sửa đổi, bổ sung(?: một số điều)?(?: của)?\s+{t}", re.IGNORECASE),
            re.compile(rf"Luật sửa đổi, bổ sung một số điều của {t}(?:\s+số\s+\d+/\d{{4}}/QH\d+)?\s+số\s+{so}", re.IGNORECASE)]


def tu_van_ban_da_nap(conn, khai_bao: set[str]) -> list[dict]:
    """Số hiệu luật được nêu là đã sửa một trong 4 bộ luật, nhưng chưa khai báo. Bỏ qua luật ban hành trước bộ luật
    (sửa bộ luật cũ đã bị thay thế, ví dụ Luật 37/2009 sửa BLHS 1999)."""
    bl = config.doc_nguon()["bo_luat"]
    mau = [(b, _mau_sua(b["ten"])) for b in bl]
    gom: dict[str, dict] = {}
    da_xem = doc_da_xem()
    rows = conn.execute("SELECT so_hieu, toan_van FROM van_ban_sua_doi UNION ALL SELECT so_hieu, toan_van FROM nghi_quyet_hdtp"
                        " UNION ALL SELECT so_hieu, toan_van FROM van_ban_hop_nhat").fetchall()
    for r in rows:
        for b, ds in mau:
            for m in (m for rx in ds for m in rx.finditer(r["toan_van"])):
                so = m.group(1)
                if so in khai_bao or so in da_xem or int(so.split("/")[1]) < b["ngay_ban_hanh"].year:
                    continue
                g = gom.setdefault(so, {"so_hieu": so, "bo_luat": b["so_hieu"], "nguon": [],
                                        "cau": r["toan_van"][max(0, m.start() - 150):m.end() + 100].replace("\n", " ")})
                if r["so_hieu"] not in g["nguon"]:
                    g["nguon"].append(r["so_hieu"])
    return sorted(gom.values(), key=lambda g: g["so_hieu"])


def tu_data_raw() -> list[str]:
    n = config.doc_nguon()
    dung = set()
    for nhom in ("van_ban_sua_doi", "nghi_quyet_hdtp_sua_doi"):
        for x in n.get(nhom) or []:
            try:
                dung.add(config.duong_dan(x["file"]).resolve())
            except FileNotFoundError:
                pass
    goc = config.GOC_DU_AN / THU_MUC_TAC_DONG
    da_xem = doc_da_xem()
    return sorted(str(p.relative_to(config.GOC_DU_AN).as_posix()) for p in goc.rglob("*.doc*")
                  if p.resolve() not in dung and not p.name.startswith("~$")
                  and p.relative_to(config.GOC_DU_AN).as_posix() not in da_xem) if goc.exists() else []


def tu_so_tra(ngay: date) -> list[dict]:
    so = doc_so_tra()
    out = []
    for b in config.doc_nguon()["bo_luat"]:
        x = so.get(b["so_hieu"])
        if not x or not x.get("ngay_tra"):
            out.append({"bo_luat": b["so_hieu"], "ten": b["ten"], "van_de": "chưa từng tra lược đồ văn bản"})
            continue
        tra = x["ngay_tra"] if isinstance(x["ngay_tra"], date) else date.fromisoformat(str(x["ngay_tra"]))
        if (ngay - tra).days > HAN_TRA_NGAY:
            out.append({"bo_luat": b["so_hieu"], "ten": b["ten"],
                        "van_de": f"tra lần cuối {tra.strftime('%d/%m/%Y')}, đã {(ngay - tra).days} ngày (hạn {HAN_TRA_NGAY})"})
    return out


def kiem_tra(conn, ngay: date | None = None) -> dict:
    kb = _da_khai_bao()
    return {"vbhn": tu_vbhn(conn, kb), "van_ban": tu_van_ban_da_nap(conn, kb), "data_raw": tu_data_raw(),
            "so_tra": tu_so_tra(ngay or hom_nay()), "so_tra_ds": list(doc_so_tra().values())}


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.kiem_chung.do_day_du", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    with db.ket_noi() as conn:
        kq = kiem_tra(conn)
    print(f"[{db.ten_db()}] Kiểm tra độ đầy đủ văn bản sửa đổi")
    print(f"1. VBHN liệt kê nhưng chưa khai báo: {len(kq['vbhn'])}")
    for x in kq["vbhn"]:
        print(f"   - {x['so_hieu']} (bộ luật {x['bo_luat']}, theo {x['nguon']}, hiệu lực {x['ngay_hieu_luc']})")
    print(f"2. Văn bản đã nạp nhắc tới luật sửa bộ luật mà chưa khai báo (ứng viên, cần người xem): {len(kq['van_ban'])}")
    for x in kq["van_ban"]:
        print(f"   - {x['so_hieu']} sửa {x['bo_luat']}? (nêu trong {', '.join(x['nguon'])}): …{x['cau']}…")
    print(f"3. File trong {THU_MUC_TAC_DONG} chưa khai báo trong nguon.yaml: {len(kq['data_raw'])}")
    for f in kq["data_raw"]:
        print(f"   - {f}")
    print(f"4. Sổ tra cứu thủ công ({FILE_SO_TRA.name}): {len(kq['so_tra'])} bộ luật cần tra lại")
    for x in kq["so_tra"]:
        print(f"   - {x['ten']} {x['bo_luat']}: {x['van_de']}")
    loi = bool(kq["vbhn"] or kq["so_tra"])
    print("=> " + ("CẦN XỬ LÝ" if loi or kq["van_ban"] or kq["data_raw"] else "Không phát hiện thiếu sót."))
    return 1 if loi else 0


if __name__ == "__main__":
    raise SystemExit(main())
