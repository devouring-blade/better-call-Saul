"""Phần dùng chung của mọi cổng nạp: bảng các cổng, kiểm tra trước khi nạp, lệnh nạp chung, danh sách theo thứ tự.

  python -m lawdata.nap <cổng> --file <đường dẫn file> [--xem-truoc] [--db thu]      # đưa văn bản mới vào
  python -m lawdata.nap <cổng> --so-hieu <số hiệu> [--xem-truoc]                    # văn bản đã nằm trong cổng
  python -m lawdata.nap <cổng> --tat-ca [--xem-truoc]          # bo_luat, huong_dan, vbhn: mọi văn bản của nhóm
  python -m lawdata.nap ds                                     # văn bản sửa đổi theo thứ tự phải nạp, kèm trạng thái

Cổng: bo_luat | sua_doi | huong_dan | vbhn. Người nạp chọn cổng và đưa file vào. Cổng tự đọc số hiệu, kiểm tra văn bản
đúng loại và lấy được chữ, cất file vào thư mục của cổng (lawdata/kho/config.py), rồi giao cho file của cổng đó
(bo_luat.py, sua_doi.py, huong_dan.py; vbhn: lawdata/kiem_chung/doi_chieu_vbhn.py). Không phải khai báo gì trước.
Trang web gọi cùng hàm nap() này, nên bấm nút và chạy lệnh cho cùng kết quả.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from lawdata.kho import config, db
from lawdata.doc.doc_file import LoiDocFile, doc_dong
from lawdata.doc.hieu_luc import doc_doi_hieu_luc
from lawdata.doc.ten_bo_luat import ten_bo_luat
from lawdata.doc.tach_chi_dan import LoiTachChiDan, tac_dong_den, tach

SO_CHU_TOI_THIEU = 200  # file có ít chữ hơn thế này coi như không lấy được chữ (ảnh quét, file rỗng)


@dataclass(frozen=True)
class Cong:
    ten: str
    nhom: tuple[str, ...]   # nhóm văn bản mà cổng nhận (config.THU_MUC)
    mo_ta: str
    tat_ca: bool            # có nhận --tat-ca không


CONG = {
    "bo_luat": Cong("bo_luat", ("bo_luat",), "Bộ luật gốc: tạo phiên bản gốc của từng Điều", True),
    "sua_doi": Cong("sua_doi", ("van_ban_sua_doi",), "Luật sửa đổi, luật khác sửa kèm bộ luật: đề xuất phiên bản mới", False),
    "huong_dan": Cong("huong_dan", ("nghi_quyet_hdtp", "nghi_quyet_hdtp_sua_doi"),
                      "Nghị quyết HĐTP: hướng dẫn mới, hoặc sửa nghị quyết đã nạp", True),
    "vbhn": Cong("vbhn", ("van_ban_hop_nhat",), "Văn bản hợp nhất: chấm kho, không đổi Điều luật", True),
}


class LoiCong(Exception):
    pass


def nhom_cua(cong: Cong, so_hieu: str) -> str:
    """Nhóm chứa văn bản; văn bản không thuộc cổng này -> lỗi (nạp nhầm cổng hoặc chưa đưa file vào)."""
    for nhom in cong.nhom:
        if any(v["so_hieu"] == so_hieu for v in config.doc_nguon().get(nhom) or []):
            return nhom
    raise LoiCong(f"{so_hieu} không có trong cổng {cong.ten}: đưa file vào trước (--file), "
                  f"hoặc văn bản này thuộc cổng khác")


def kiem_tra_co_chu(nhom: str, so_hieu: str) -> None:
    """Văn bản phải lấy được chữ: đọc được file và có ít nhất SO_CHU_TOI_THIEU ký tự."""
    _doc_co_chu(config.duong_dan(config.tim(nhom, so_hieu)["file"]))


def _doc_co_chu(path: Path) -> list[str]:
    try:
        dong = doc_dong(path)
    except LoiDocFile as e:
        raise LoiCong(str(e)) from e
    if sum(len(s) for s in dong) < SO_CHU_TOI_THIEU:
        raise LoiCong(f"E00_KHONG_CO_CHU: {path.name} không lấy được chữ (ảnh quét hoặc file rỗng)")
    return dong


# ---------------- nhận file ----------------
RE_SO_LUAT = re.compile(r"[Ss]ố\s*:?\s*(\d+/\d{4}/QH\d+)")
RE_SO_NQ = re.compile(r"[Ss]ố\s*:?\s*(\d+/\d{4}/NQ-HĐTP)")
RE_SO_VBHN = re.compile(r"[Ss]ố\s*:?\s*(\d+(?:/\d{4})?/VBHN(?:-LQ)?-VPQH)")


def _tim_so(rx: re.Pattern, dong: list[str]) -> str | None:
    return next((m.group(1) for m in map(rx.search, dong) if m), None)


def doc_so_hieu(ten_cong: str, dong: list[str], ten_file: str) -> str | None:
    """Số hiệu đọc từ nội dung: phần đầu văn bản; riêng VBHN số thường nằm ở cuối (phần xác thực) nên đọc cả văn bản.
    Hai VBHN trùng số thì phân biệt bằng chú thích trong tên file (24-VBHN-VPQH__2022.docx = "24/VBHN-VPQH (2022)")."""
    if ten_cong == "vbhn":
        so = _tim_so(RE_SO_VBHN, dong)
        if not so:
            return None
        so = so.replace("-LQ", "")
        ten = config.so_hieu_tu_ten(ten_file) or ""
        return ten if ten.startswith(so + " (") else so
    return _tim_so(RE_SO_NQ if ten_cong == "huong_dan" else RE_SO_LUAT, dong[:15])


def nhan_file(ten_cong: str, path: str | Path, so_hieu: str = "", ten_file: str = "") -> str:
    """Nhận một file vào cổng: tự đọc số hiệu, kiểm tra đúng loại, cất vào thư mục của cổng. Trả số hiệu."""
    path = Path(path)
    ten_file = Path(ten_file or path.name).name
    if not path.is_file():
        raise LoiCong(f"không thấy file {path}")
    if Path(ten_file).suffix.lower() not in config.DUOI:
        raise LoiCong(f"chỉ nhận {', '.join(config.DUOI)}; file .doc / .pdf thì mở bằng Word rồi lưu thành .docx")
    dong = _doc_co_chu(path)
    dau = dong[:15]
    nhom = CONG[ten_cong].nhom[0]
    thu_muc = config.THU_MUC[nhom]
    if ten_cong != "vbhn" and any("VĂN BẢN HỢP NHẤT" in s.upper() for s in dau):
        raise LoiCong("đây là văn bản hợp nhất: đưa vào cổng vbhn")
    so_hieu = so_hieu or doc_so_hieu(ten_cong, dong, ten_file)
    if not so_hieu:
        raise LoiCong(f"không đọc được số hiệu hợp với cổng {ten_cong}: kiểm tra lại cổng, hoặc ghi rõ --so-hieu")
    ten_moi = so_hieu.replace("/", "-").replace(" (", "__").replace(")", "")   # "24/VBHN-VPQH (2022)" -> 24-VBHN-VPQH__2022
    if config.so_hieu_tu_ten(ten_moi + ".docx") != so_hieu or not HOP_CONG[ten_cong].fullmatch(so_hieu):
        raise LoiCong(f"số hiệu {so_hieu} không hợp với cổng {ten_cong}")
    for n, ds in config.doc_nguon().items():
        cu = next((v for v in ds if v["so_hieu"] == so_hieu), None)
        if cu and n not in CONG[ten_cong].nhom:
            raise LoiCong(f"{so_hieu} đã thuộc cổng khác ({cu['file']})")
        if cu and config.duong_dan(cu["file"]).read_bytes() != path.read_bytes():
            raise LoiCong(f"{so_hieu} đã có trong cổng với nội dung khác ({cu['file']}); muốn thay thì xóa file cũ trước"
                          + (", trùng số thì ghi --so-hieu kèm chú thích, vd '11/VBHN-VPQH (BLTTDS)'" if ten_cong == "vbhn" else ""))
        if cu:
            return so_hieu
    if ten_cong == "bo_luat" and so_hieu not in config.BO_LUAT:
        ten = ten_bo_luat(dong)
        if not ten:
            raise LoiCong(f"{so_hieu} không phải Bộ luật Hình sự, Tố tụng hình sự, Dân sự hay Tố tụng dân sự")
        from lawdata.nap.bo_luat import LoiPipelineA, bo_luat_bi_thay, doc_ngay_hieu_luc
        try:
            doc_ngay_hieu_luc(dong)
            if not bo_luat_bi_thay(so_hieu, ten, dong):
                raise LoiCong(f"{so_hieu} không thay bộ luật nào trong kho")
        except LoiPipelineA as e:
            raise LoiCong(str(e)) from e
        ten_moi += f"__{ten}"
    if ten_cong == "sua_doi":
        try:
            dich = [x for x in [*tac_dong_den(tach(dong)[0]), *doc_doi_hieu_luc(dong)] if x in config.bo_luat()]
        except LoiTachChiDan as e:
            raise LoiCong(str(e)) from e
        if not dich:
            from lawdata.nap import llm_doc
            dich = llm_doc.cau_hinh() and not ten_bo_luat(dong) and llm_doc.RE_BO_LUAT.search(" ".join(dong))   # câu lạ: để LLM đọc
        if not dich:
            raise LoiCong(f"B00_KHONG_CO_KHOI_SUA_DOI: {so_hieu} không sửa bộ luật nào trong 4 bộ luật")
    if ten_cong == "huong_dan" and la_nghi_quyet_sua(dong):
        thu_muc = config.THU_MUC["nghi_quyet_hdtp_sua_doi"]
    if ten_cong == "vbhn":
        bo_luat = next((x for s in dong[:40] for x in re.findall(r"\d+/\d{4}/QH\d+", s) if x in config.bo_luat()), None)
        if not bo_luat:
            raise LoiCong("không thấy văn bản này hợp nhất bộ luật nào trong 4 bộ luật")
        thu_muc = thu_muc / bo_luat.replace("/", "-")
    thu_muc.mkdir(parents=True, exist_ok=True)
    (thu_muc / (ten_moi + Path(ten_file).suffix.lower())).write_bytes(path.read_bytes())
    return so_hieu


HOP_CONG = {"bo_luat": re.compile(r".+/QH\d+"), "sua_doi": re.compile(r".+/QH\d+"),
            "huong_dan": re.compile(r".+/NQ-HĐTP"), "vbhn": re.compile(r".+/VBHN-VPQH(?: \(\w+\))?")}


def la_nghi_quyet_sua(dong: list[str]) -> bool:
    """Trích yếu (phần trước Căn cứ / Điều 1) có "sửa đổi, bổ sung" -> nghị quyết sửa nghị quyết."""
    for s in dong[:15]:
        if re.match(r"(?i)căn cứ|điều 1\b", s):
            return False
        if re.search(r"(?i)sửa đổi, bổ sung", s):
            return True
    return False


def cho_llm_doc(nhom: str, so_hieu: str) -> None:
    """Văn bản mới thì LLM đọc trước. Không gọi được LLM thì chỉ code khuôn câu đọc."""
    from lawdata.nap import llm_doc
    if nhom not in ("bo_luat", "van_ban_sua_doi", "nghi_quyet_hdtp") or not llm_doc.cau_hinh():
        return
    from lawdata.nap.sua_doi import ngay_hieu_luc_som_nhat
    try:
        llm_doc.doc_bang_llm(so_hieu, doc_dong(config.duong_dan(config.tim(nhom, so_hieu)["file"])), nhom)
        ngay_hieu_luc_som_nhat.cache_clear()
    except (llm_doc.LoiLLM, LoiTachChiDan) as e:
        print(f"LLM không đọc được ({e}); chỉ dùng code khuôn câu")


def nap(ten_cong: str, so_hieu: str = "", tat_ca: bool = False, xem_truoc: bool = False, them: list[str] = ()) -> int:
    """Kiểm tra rồi giao văn bản cho file của cổng. Trả mã thoát của cổng (0 = xong)."""
    if ten_cong not in CONG:
        raise LoiCong(f"không có cổng {ten_cong!r}; các cổng: {', '.join(CONG)}")
    cong = CONG[ten_cong]
    if tat_ca and not cong.tat_ca:
        raise LoiCong(f"cổng {ten_cong} nạp từng văn bản theo thứ tự (--so-hieu), không nhận --tat-ca")
    if not tat_ca and not so_hieu:
        raise LoiCong("cần --so-hieu hoặc --tat-ca")
    ds = ([(n, v["so_hieu"]) for n in cong.nhom for v in config.doc_nguon().get(n) or []] if tat_ca
          else [(nhom_cua(cong, so_hieu), so_hieu)])
    for nhom, sh in ds:
        kiem_tra_co_chu(nhom, sh)
    if not tat_ca:
        cho_llm_doc(ds[0][0], so_hieu)
    tham = (["--tat-ca"] if tat_ca else ["--so-hieu", so_hieu]) + list(them)
    if xem_truoc and ten_cong != "vbhn":
        tham.append("--xem-truoc")
    if ten_cong == "bo_luat":
        from lawdata.nap import bo_luat as m
    elif ten_cong == "sua_doi":
        from lawdata.nap import sua_doi as m
    elif ten_cong == "vbhn":
        from lawdata.kiem_chung import doi_chieu_vbhn as m
    elif tat_ca or ds[0][0] == "nghi_quyet_hdtp":
        from lawdata.nap import huong_dan as m
        if tat_ca:  # --tat-ca: nghị quyết mới; nghị quyết sửa nghị quyết nạp từng cái theo thứ tự
            tham = ["--tat-ca"] + (["--xem-truoc"] if xem_truoc else [])
    else:  # nghị quyết sửa nghị quyết đã nạp: cùng các bước với luật sửa đổi, bảng đích huong_dan
        from lawdata.nap import sua_doi as m
    return m.main(tham)


# ---------------- danh sách theo thứ tự ----------------
def danh_sach(nhom: str = "van_ban_sua_doi") -> list[dict]:
    """Văn bản sửa đổi theo thứ tự xử lý (ngày hiệu lực sớm nhất), kèm văn bản bị sửa (dich). nhom = van_ban_sua_doi (luật sửa bộ luật)
    hoặc nghi_quyet_hdtp_sua_doi (nghị quyết HĐTP sửa nghị quyết HĐTP)."""
    from lawdata.nap.sua_doi import dich_bi_sua, ngay_hieu_luc_som_nhat
    out = []
    for vb in config.doc_nguon().get(nhom) or []:
        ngay, dich, loi = None, [], None
        try:
            ngay, dich = ngay_hieu_luc_som_nhat(vb["so_hieu"]), dich_bi_sua(vb["so_hieu"])
        except Exception as e:  # noqa: BLE001
            loi = str(e)[:120]
        out.append({**vb, "ngay": ngay, "dich": dich, "loi_doc": loi})
    out.sort(key=lambda x: (x["ngay"] is None, x["ngay"] or 0, x["so_hieu"]))
    return out


def in_danh_sach() -> int:
    with db.ket_noi() as conn:
        if not conn.execute("SELECT to_regclass('van_ban_sua_doi') AS t").fetchone()["t"]:
            print(f"[{db.ten_db()}] Chưa có bảng. Chạy trước: python -m lawdata.kho.quan_tri tao_bang")
            return 1
        tt = {r["so_hieu"]: r["trang_thai_xu_ly"] for r in conn.execute(
            "SELECT so_hieu, trang_thai_xu_ly FROM van_ban_sua_doi").fetchall()}
        bl = {r["so_hieu"] for r in conn.execute("SELECT so_hieu FROM bo_luat").fetchall()}
    print(f"[{db.ten_db()}] Bộ luật đã nạp: {sorted(bl) or 'chưa có'}")
    print(f"{'#':>2}  {'Số hiệu':15s} {'Hiệu lực':10s}  {'Bộ luật đích':32s} Trạng thái")
    for i, x in enumerate(danh_sach(), 1):
        print(f"{i:>2}  {x['so_hieu']:15s} {str(x['ngay'] or '?'):10s}  {', '.join(x['dich']):32s} "
              f"{tt.get(x['so_hieu'], 'chưa nạp')}{'  LỖI ĐỌC: ' + x['loi_doc'] if x['loi_doc'] else ''}")
    return 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.nap", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    p.add_argument("cong", choices=[*CONG, "ds"], help="cổng nạp, hoặc ds để liệt kê thứ tự")
    p.add_argument("--file", default="", help="đưa một file mới vào cổng")
    p.add_argument("--so-hieu", default="", help="văn bản đã nằm trong cổng; đi cùng --file: ghi rõ số hiệu khi máy không đọc được")
    p.add_argument("--tat-ca", action="store_true")
    p.add_argument("--xem-truoc", action="store_true", help="chỉ đọc và in, không ghi DB")
    a, them = p.parse_known_args(argv)  # tham số riêng của cổng (vd --chi-tiet, --so-mau) chuyển thẳng cho cổng
    db.ap_tham_so_db(a)
    if a.cong == "ds":
        return in_danh_sach()
    if a.tat_ca and (a.file or a.so_hieu):
        p.error("--tat-ca không đi cùng --file / --so-hieu")
    try:
        if a.file:
            a.so_hieu = nhan_file(a.cong, a.file, a.so_hieu)
            print(f"Cổng {a.cong} nhận {a.so_hieu}")
        return nap(a.cong, a.so_hieu, a.tat_ca, a.xem_truoc, them)
    except LoiCong as e:
        print(f"LỖI: {e}")
        return 1
