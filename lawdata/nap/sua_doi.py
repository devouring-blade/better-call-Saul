"""Pipeline B, bước B0-B8: xử lý một văn bản sửa đổi bộ luật (đặc tả mục 5), hoặc một nghị quyết HĐTP
sửa nghị quyết HĐTP (đặc tả 6.2: cùng các bước, bảng đích là huong_dan).

  python -m lawdata.nap.sua_doi --so-hieu 12/2017/QH14 --xem-truoc   # chỉ phân tích và in, không ghi
  python -m lawdata.nap.sua_doi --so-hieu 12/2017/QH14

Sau bước này: duyệt bằng `python -m lawdata.duyet.duyet` (B9, B10) hoặc trang web.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from datetime import date
from functools import lru_cache

from lawdata.kho import config, db
from lawdata.nap.llm_doc import hang_tu_llm, tep_da_doc
from lawdata.doc import vi_tri as VT
from lawdata.doc.chuan_hoa import tinh_hash
from lawdata.doc.doc_file import doc_dong
from lawdata.doc.cau_dan import KhongNhanDien, ngu_canh_tu_cau, phan_tich
from lawdata.duyet.de_xuat import sinh_de_xuat
from lawdata.doc.hieu_luc import HieuLuc, LoiNgayHieuLuc, doc_chuyen_tiep, doc_doi_hieu_luc, doc_hieu_luc, doc_ngay_ban_hanh
from lawdata.doc.tach_chi_dan import LoiTachChiDan, tac_dong_den, tach
from lawdata.kho.thoi_gian import hom_nay, trang_thai_tai


class LoiPipelineB(Exception):
    pass


# Nhóm văn bản (lawdata/kho/config.py) mà file này xử lý
NHOM = ("van_ban_sua_doi", "nghi_quyet_hdtp_sua_doi")
# Chỉ dẫn chỉ sửa biểu mẫu kèm theo nghị quyết: biểu mẫu không lưu trong hệ thống -> từ chối sẵn, ghi rõ lý do.
RE_BIEU_MAU = re.compile(r"^(?:Bãi bỏ|Thay thế)\s+(?:một số\s+|các\s+)?(?:biểu\s+)?mẫu\b", re.IGNORECASE)
LY_DO_BIEU_MAU = "Ngoài phạm vi: biểu mẫu kèm theo nghị quyết không lưu trong hệ thống"


@lru_cache(maxsize=1)
def lenh_thay_the() -> dict[tuple[str, str], dict]:
    """Lệnh người quản trị chọn thay cho lệnh máy hiểu (lenh_thay_the.yaml), theo (văn bản, vị trí chỉ dẫn)."""
    import yaml
    from pathlib import Path
    f = Path(__file__).resolve().parents[1] / "doc" / "lenh_thay_the.yaml"
    ds = yaml.safe_load(f.read_text(encoding="utf-8")) if f.exists() else []
    return {(x["so_hieu_nguon"], x["vi_tri"]): x for x in ds or []}


def nhom_cua(so_hieu: str) -> str:
    for nhom in NHOM:
        if any(v["so_hieu"] == so_hieu for v in config.doc_nguon().get(nhom) or []):
            return nhom
    raise KeyError(f"{so_hieu} chưa có trong cổng sua_doi / huong_dan")


@lru_cache(maxsize=None)
def _doc_van_ban(so_hieu: str):
    cfg = config.tim(nhom_cua(so_hieu), so_hieu)
    path = config.duong_dan(cfg["file"])
    dong = doc_dong(path)
    cds, dan_y = tach(dong)
    return cfg, path, dong, cds, dan_y


def dich_bi_sua(so_hieu: str) -> list[str]:
    """Bộ luật / nghị quyết bị văn bản này sửa, tự đọc từ nội dung."""
    _, _, dong, cds, _ = _doc_van_ban(so_hieu)
    if tep_da_doc(so_hieu).is_file():
        return sorted({h["tho"].so_hieu_dich for h in hang_tu_llm(so_hieu, dong)} | set(tac_dong_den(_chi_dan_dung_dich(so_hieu, cds)))
                      | set(doi_hieu_luc_bo_luat(dong)))
    return tac_dong_den(_chi_dan_dung_dich(so_hieu, cds)) + list(doi_hieu_luc_bo_luat(dong))


def _hieu_luc(so_hieu: str, dong: list[str], dan_y: list) -> HieuLuc:
    """Câu hiệu lực code không đọc được mà LLM đã đọc: ngày chung = ngày sớm nhất LLM chỉ ra."""
    try:
        return doc_hieu_luc(dan_y, doc_ngay_ban_hanh(dong))
    except LoiNgayHieuLuc:
        if not tep_da_doc(so_hieu).is_file():
            raise
        ngay = [h["ngay_hieu_luc"] for h in hang_tu_llm(so_hieu, dong) if h["ngay_hieu_luc"]]
        if not ngay:
            raise
        return HieuLuc(min(ngay))


def doi_hieu_luc_bo_luat(dong: list[str]) -> dict[str, date]:
    """Ngày hiệu lực mới mà văn bản định cho bộ luật nào trong 4 bộ luật (vd NQ 41/2017/QH14)."""
    return {sh: d for sh, d in doc_doi_hieu_luc(dong).items() if sh in config.bo_luat()}


def _chi_dan_dung_dich(so_hieu: str, cds: list) -> list:
    """Thẩm quyền quyết định đích: luật của Quốc hội chỉ sửa bộ luật; nghị quyết HĐTP chỉ sửa nghị quyết HĐTP
    đã nạp (khối sửa nghị quyết chưa có trong hệ thống bị bỏ qua, như khối sửa luật khác)."""
    if config.co_quan(so_hieu)[1] == "dieu_luat":
        return [c for c in cds if not c.so_hieu_dich.endswith("/NQ-HĐTP")]
    da_nap = {x["so_hieu"] for x in config.doc_nguon()["nghi_quyet_hdtp"]}
    return [c for c in cds if c.so_hieu_dich in da_nap]


@lru_cache(maxsize=None)
def ngay_hieu_luc_som_nhat(so_hieu: str) -> date:
    _, _, dong, _, dan_y = _doc_van_ban(so_hieu)
    hl = _hieu_luc(so_hieu, dong, dan_y)
    return min([hl.chung] + [d for _, d in hl.rieng])


def phan_tich_van_ban(so_hieu: str) -> dict:
    """B1-B5 không đụng DB: trả mọi thứ cần ghi."""
    try:
        ten_cq, bang = config.co_quan(so_hieu)
    except ValueError as e:
        raise LoiPipelineB(str(e)) from e
    if bang not in ("dieu_luat", "huong_dan"):
        raise LoiPipelineB(f"E09_KHONG_DU_THAM_QUYEN: {so_hieu} ({ten_cq}) không được sửa bộ luật")
    cfg, path, dong, cds, dan_y = _doc_van_ban(so_hieu)
    cds = _chi_dan_dung_dich(so_hieu, cds)
    doi_hl = doi_hieu_luc_bo_luat(dong)
    llm = hang_tu_llm(so_hieu, dong) if bang == "dieu_luat" and tep_da_doc(so_hieu).is_file() else None
    tac_dong = sorted({*tac_dong_den(cds), *doi_hl, *(h["tho"].so_hieu_dich for h in llm or [])}) if doi_hl or llm else tac_dong_den(cds)
    if not tac_dong:
        raise LoiPipelineB("B00_KHONG_CO_KHOI_SUA_DOI: không tìm thấy khối sửa đổi "
                           + ("bộ luật" if bang == "dieu_luat" else "nghị quyết HĐTP đã nạp") + " nào")
    hl = _hieu_luc(so_hieu, dong, dan_y)
    hang = []
    for c in cds:
        bd, kt = hl.ngay_cho(c.vi_tri)
        r = {"tho": c, "ngay_hieu_luc": bd, "ngay_het_hieu_luc": kt, "lenh": None, "trang_thai": None,
             "loi": list(c.loi), "mau": None}
        if c.la_cha:
            r["trang_thai"] = "da_nhan_dien"
            hang.append(r)
            continue
        if RE_BIEU_MAU.match(c.cau_dan):
            r.update(trang_thai="tu_choi", ly_do=LY_DO_BIEU_MAU)
            hang.append(r)
            continue
        ngu_canh = None
        for cau in c.cau_ngu_canh:
            ngu_canh = ngu_canh_tu_cau(cau)
            if ngu_canh:
                break
        try:
            if r["loi"]:
                raise KhongNhanDien(r["loi"][0]["chi_tiet"])
            lenh, mau = phan_tich(c.cau_dan, c.noi_dung_trich, ngu_canh)
            trich = c.cau_dan + (f" “{c.noi_dung_trich}”" if c.noi_dung_trich else "")
            for l in lenh:
                l.update({"so_hieu": so_hieu, "vi_tri": c.vi_tri, "mau": mau, "trich_doan": trich,
                          "ngay_hieu_luc": bd.isoformat(), "ngay_het_hieu_luc": kt.isoformat() if kt else None})
            r.update(lenh=lenh, trang_thai="da_nhan_dien", mau=mau)
        except KhongNhanDien as e:
            r.update(trang_thai="khong_nhan_dien")
            if not r["loi"]:
                r["loi"].append({"ma": "KHONG_NHAN_DIEN", "chi_tiet": str(e)})
        except VT.LoiViTri as e:
            r.update(trang_thai="loi")
            r["loi"].append({"ma": "B02_VI_TRI_THIEU_DIEU", "chi_tiet": str(e)})
        tt = lenh_thay_the().get((so_hieu, c.vi_tri))
        if tt and tt["cau_dan"] == c.cau_dan:
            trich = c.cau_dan + (f" “{c.noi_dung_trich}”" if c.noi_dung_trich else "")
            lenh = []
            for l in tt["lenh"]:
                lenh.append({"neo": None, "cum_tu_cu": None, "cum_tu_moi": None, "ngu_canh": None, "noi_dung": None,
                             **l, "so_hieu": so_hieu, "vi_tri": c.vi_tri, "mau": "nhap_tay", "trich_doan": trich,
                             "nguoi_nhap": tt["quyet_dinh"], "can_cu": tt["can_cu"],
                             "ngay_hieu_luc": bd.isoformat(), "ngay_het_hieu_luc": kt.isoformat() if kt else None})
            r.update(lenh=lenh, trang_thai="nhap_tay", mau="nhap_tay", loi=[])
        hang.append(r)
    if llm is not None:
        for h in llm:
            h["ngay_hieu_luc"] = h["ngay_hieu_luc"] or hl.chung
        hang = _ghep_llm(hang, llm)
    ten = ten_van_ban(dong, cfg, so_hieu)
    loai = ("nq_hdtp_sua_doi" if bang == "huong_dan"
            else "luat_sua_doi" if "SỬA ĐỔI" in ten and "CỦA BỘ LUẬT" in ten else "nq_quoc_hoi" if ten.startswith("NGHỊ QUYẾT")
            else "luat_khac")
    return {
        "loai": loai, "path": path, "dong": dong, "co_quan": ten_cq, "tac_dong_den": tac_dong, "hieu_luc": hl,
        "ngay_ban_hanh": doc_ngay_ban_hanh(dong), "chuyen_tiep": doc_chuyen_tiep(dan_y, so_hieu), "hang": hang,
        "ten": ten, "bang": bang, "doi_hieu_luc": doi_hl,
    }


def _ghep_llm(hang: list[dict], llm: list[dict]) -> list[dict]:
    """Lấy kết quả của LLM; chỗ LLM không ra hoặc ra sai thì giữ của code."""
    def cung_cho(x: str, y: str) -> bool:  # "điểm a khoản 1 Điều 1" nằm trong "khoản 1 Điều 1"
        return f" {x}".endswith(f" {y}") or f" {y}".endswith(f" {x}")
    hong = ("khong_nhan_dien", "loi")
    tot = [h for h in llm if h["trang_thai"] not in hong]
    ra = tot + [h for h in hang if h["tho"].la_cha or not any(cung_cho(h["tho"].vi_tri, t["tho"].vi_tri) for t in tot)]
    ra += [h for h in llm if h["trang_thai"] in hong and not any(h["tho"].vi_tri == x["tho"].vi_tri for x in ra)]
    vi_tri = {(h["tho"].so_hieu_dich, h["tho"].vi_tri) for h in tot}
    ra = [h for h in ra if not (h["tho"].la_cha and (h["tho"].so_hieu_dich, h["tho"].vi_tri) in vi_tri)]
    ra.sort(key=lambda h: h["tho"].dong)
    for i, h in enumerate(ra, 1):
        h["tho"].thu_tu = i
    return ra


def ten_van_ban(dong: list[str], cfg: dict, so_hieu: str) -> str:
    """Tên văn bản: dòng loại văn bản (LUẬT / BỘ LUẬT / NGHỊ QUYẾT) + các dòng trích yếu sau đó."""
    for i, s in enumerate(dong[:20]):
        if s in ("LUẬT", "BỘ LUẬT", "NGHỊ QUYẾT", "PHÁP LỆNH"):
            phan = [s]
            for t in dong[i + 1:i + 7]:
                if t.startswith(("Căn cứ", "QUỐC HỘI", "Quốc hội ban hành", "HỘI ĐỒNG THẨM PHÁN", "Điều 1.", "Chương I")):
                    break
                phan.append(t)
            return " ".join(phan)
    ten_file = str(cfg.get("file", "")).split("__")[-1].replace(".docx", "").replace("*", "").strip()
    return ten_file or so_hieu


def kiem_tra_thu_tu(conn, so_hieu: str, tac_dong: list[str]) -> list[str]:
    """B0: mọi văn bản (cùng văn bản đích) có ngày hiệu lực sớm hơn phải đã da_xu_ly; văn bản đích đã nạp xong."""
    cua_toi = ngay_hieu_luc_som_nhat(so_hieu)
    nhom = nhom_cua(so_hieu)
    chan = []
    for vb in config.doc_nguon()[nhom]:
        if vb["so_hieu"] == so_hieu:
            continue
        try:
            if not set(dich_bi_sua(vb["so_hieu"])) & set(tac_dong):
                continue
            ngay = ngay_hieu_luc_som_nhat(vb["so_hieu"])
        except Exception:  # noqa: BLE001 - văn bản chưa đọc được thì không chặn
            continue
        if ngay < cua_toi:
            r = conn.execute("SELECT trang_thai_xu_ly FROM van_ban_sua_doi WHERE so_hieu=%s", (vb["so_hieu"],)).fetchone()
            if not r or r["trang_thai_xu_ly"] != "da_xu_ly":
                chan.append(f"{vb['so_hieu']} (hiệu lực {ngay}, trạng thái {r['trang_thai_xu_ly'] if r else 'chưa nạp'})")
    for bl in tac_dong:
        if nhom == "van_ban_sua_doi":
            if not conn.execute("SELECT 1 FROM bo_luat WHERE so_hieu=%s", (bl,)).fetchone():
                chan.append(f"bộ luật {bl} chưa nạp (chạy nap_bo_luat trước)")
            r = conn.execute("SELECT valid_to, lenh_ket_thuc->>'so_hieu' AS boi FROM dieu_luat WHERE so_hieu=%s"
                             " AND lenh_ket_thuc->>'loai_lenh'='thay_bo_luat' ORDER BY valid_to LIMIT 1", (bl,)).fetchone()
            if r and cua_toi < r["valid_to"]:
                chan.append(f"{bl} đã khép lại từ {r['valid_to']} (thay bằng {r['boi']}) mà văn bản này có hiệu lực trước đó: "
                            "vào trang Nâng cao bấm Dựng lại kho (hoặc chạy python -m lawdata.dung_lai --dong-y) để máy nạp lại đúng thứ tự")
            elif r:
                chan.append(f"{bl} đã hết hiệu lực từ {r['valid_to']} (thay bằng {r['boi']}), không sửa được nữa")
        else:
            r = conn.execute("SELECT trang_thai_xu_ly FROM nghi_quyet_hdtp WHERE so_hieu=%s", (bl,)).fetchone()
            if not r or r["trang_thai_xu_ly"] != "da_xu_ly":
                chan.append(f"nghị quyết {bl} chưa nạp và duyệt xong (pipeline C)")
    return chan


def ghi(kq: dict, so_hieu: str) -> dict:
    with db.ket_noi() as conn:
        chan = kiem_tra_thu_tu(conn, so_hieu, kq["tac_dong_den"])
        if chan:
            raise LoiPipelineB("B0: phải xử lý xong trước:\n  - " + "\n  - ".join(chan))
        with conn.transaction():
            r = conn.execute("SELECT trang_thai_xu_ly FROM van_ban_sua_doi WHERE so_hieu=%s", (so_hieu,)).fetchone()
            if r and r["trang_thai_xu_ly"] == "da_xu_ly":
                raise LoiPipelineB(f"{so_hieu} đã xử lý xong (da_xu_ly)")
            if not r:
                conn.execute(
                    "INSERT INTO van_ban_sua_doi (so_hieu, loai, ten, co_quan, ngay_ban_hanh, ngay_hieu_luc,"
                    " tac_dong_den, toan_van, file_goc, chuyen_tiep, trang_thai_xu_ly)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'dang_xu_ly')",
                    (so_hieu, kq["loai"], kq["ten"], kq["co_quan"], kq["ngay_ban_hanh"],
                     kq["hieu_luc"].chung, kq["tac_dong_den"], "\n".join(kq["dong"]), kq["path"].read_bytes(),
                     db.Jsonb(kq["chuyen_tiep"])))
            for h in kq["hang"]:
                c = h["tho"]
                conn.execute(
                    "INSERT INTO chi_dan (so_hieu_nguon, so_hieu_dich, vi_tri, thu_tu, cau_dan, noi_dung_trich,"
                    " ngay_hieu_luc, trang_thai, lenh, loi, la_cha, ly_do) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
                    " ON CONFLICT (so_hieu_nguon, so_hieu_dich, vi_tri) DO NOTHING",
                    (so_hieu, c.so_hieu_dich, c.vi_tri, c.thu_tu, c.cau_dan, c.noi_dung_trich, h["ngay_hieu_luc"],
                     h["trang_thai"], db.Jsonb(h["lenh"]) if h["lenh"] is not None else None,
                     db.Jsonb(h["loi"]), c.la_cha, h.get("ly_do")))
            for bl, ngay in kq["doi_hieu_luc"].items():
                doi_ngay_hieu_luc(conn, bl, ngay)
        with conn.transaction():
            tk = sinh_de_xuat(conn, so_hieu)
            from lawdata.duyet.duyet import dong_van_ban
            dong_van_ban(conn, so_hieu)   # văn bản chỉ có chỉ dẫn bị từ chối sẵn thì đóng luôn
        trang_thai = Counter(r["trang_thai"] for r in conn.execute(
            "SELECT trang_thai FROM chi_dan WHERE so_hieu_nguon=%s AND NOT la_cha", (so_hieu,)).fetchall())
    return {"de_xuat": tk, "chi_dan": dict(trang_thai)}


def doi_ngay_hieu_luc(conn, bo_luat: str, ngay: date) -> None:
    """Đổi ngày hiệu lực của cả bộ luật: mọi Điều gốc bắt đầu từ ngày mới."""
    if conn.execute("SELECT ngay_hieu_luc FROM bo_luat WHERE so_hieu=%s", (bo_luat,)).fetchone()["ngay_hieu_luc"] == ngay:
        return
    if conn.execute("SELECT 1 FROM dieu_luat WHERE so_hieu=%s AND loai<>'goc'", (bo_luat,)).fetchone():
        raise LoiPipelineB(f"{bo_luat} đã có Điều bị sửa, không đổi ngày hiệu lực được nữa: "
                           "vào trang Nâng cao bấm Dựng lại kho để nạp lại theo đúng thứ tự")
    conn.execute("UPDATE bo_luat SET ngay_hieu_luc=%s WHERE so_hieu=%s", (ngay, bo_luat))
    for r in conn.execute("SELECT hash, so_dieu, noi_dung, nguon_thay_doi FROM dieu_luat WHERE so_hieu=%s",
                          (bo_luat,)).fetchall():
        moi = tinh_hash(bo_luat, r["so_dieu"], "goc", ngay, r["noi_dung"])
        nguon = [{**l, "ngay_hieu_luc": ngay.isoformat()} for l in r["nguon_thay_doi"]]
        conn.execute("UPDATE dieu_luat SET hash=%s, valid_from=%s, trang_thai=%s, nguon_thay_doi=%s WHERE hash=%s",
                     (moi, ngay, trang_thai_tai(ngay, None, None, hom_nay()), db.Jsonb(nguon), r["hash"]))
        conn.execute("UPDATE su_kien SET hash=%s WHERE hash=%s", (moi, r["hash"]))


def in_ket_qua(kq: dict, chi_tiet: bool) -> None:
    hl = kq["hieu_luc"]
    hang = kq["hang"]
    print(f"Văn bản: {kq['ten']}")
    print(f"  Cơ quan: {kq['co_quan']}; ban hành (thông qua): {kq['ngay_ban_hanh']}; hiệu lực chung: {hl.chung}")
    for ds, d in hl.rieng:
        print(f"  Hiệu lực riêng {d}: {[VT.mo_ta(x) for x in ds]}")
    print(f"  Tác động đến: {kq['tac_dong_den']}")
    for bl, d in kq["doi_hieu_luc"].items():
        print(f"  Đổi ngày hiệu lực của {bl} thành {d}")
    print(f"  Điều khoản chuyển tiếp: {len(kq['chuyen_tiep'])} khoản")
    tong = [h for h in hang if not h["tho"].la_cha]
    tt = Counter(h["trang_thai"] for h in tong)
    mau = Counter(h["mau"] for h in tong if h["mau"])
    print(f"  Chỉ dẫn: {len(hang)} (cha: {len(hang) - len(tong)}, cần xử lý: {len(tong)}) -> {dict(tt)}")
    print(f"  Mẫu câu: {dict(mau)}")
    if tong:
        print(f"  Tỉ lệ nhận diện tự động: {tt.get('da_nhan_dien', 0)}/{len(tong)} = {100 * tt.get('da_nhan_dien', 0) / len(tong):.1f}%")
    for h in hang:
        c = h["tho"]
        if chi_tiet or h["trang_thai"] != "da_nhan_dien":
            print(f"  #{c.thu_tu:<4} [{h['trang_thai']}] {c.so_hieu_dich} {c.vi_tri}: {c.cau_dan[:120]}")
            for e in h["loi"]:
                print(f"         ! {e['ma']}: {e['chi_tiet'][:160]}")
            if chi_tiet and h["lenh"]:
                for l in h["lenh"]:
                    print(f"         -> {l['loai_lenh']} {[VT.mo_ta(x) or x for x in l['dich']]}"
                          + (f" neo={l['neo']}" if l.get('neo') else "")
                          + (f" “{l['cum_tu_cu']}”→“{l['cum_tu_moi']}”" if l.get('cum_tu_cu') else "")
                          + (f" +“{l['cum_tu_moi']}” {l['ngu_canh']}" if l['loai_lenh'] == 'bo_sung_cum_tu' else ""))


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.nap.sua_doi", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    p.add_argument("--so-hieu", required=True)
    p.add_argument("--xem-truoc", action="store_true", help="chỉ phân tích và in ra, không ghi DB")
    p.add_argument("--chi-tiet", action="store_true", help="in mọi chỉ dẫn và lệnh sinh ra")
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    try:
        kq = phan_tich_van_ban(a.so_hieu)
        in_ket_qua(kq, a.chi_tiet or a.xem_truoc)
        if a.xem_truoc:
            print("(Xem trước: chưa ghi gì vào DB.)")
            return 0
        tk = ghi(kq, a.so_hieu)
        print(f"\n[{db.ten_db()}] Đã ghi. Chỉ dẫn theo trạng thái: {tk['chi_dan']}")
        print(f"[{db.ten_db()}] Đề xuất: {tk['de_xuat']['de_xuat_moi']} mới, {tk['de_xuat']['loi']} nhóm lỗi, "
              f"{tk['de_xuat']['cho_phien_ban_truoc']} nhóm chờ phiên bản trước được duyệt.")
        print("Tiếp theo: python -m lawdata.duyet.duyet ds  (hoặc mở trang web duyệt)")
    except (LoiPipelineB, LoiTachChiDan, LoiNgayHieuLuc, KeyError, FileNotFoundError) as e:
        print(f"LỖI: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
