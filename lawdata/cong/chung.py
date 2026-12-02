"""Phần dùng chung của mọi cổng nạp: bảng các cổng, kiểm tra trước khi nạp, lệnh nạp chung, danh sách theo thứ tự.

  python -m lawdata.cong <cổng> --so-hieu <số hiệu> [--xem-truoc] [--db thu]
  python -m lawdata.cong <cổng> --tat-ca [--xem-truoc]          # bo_luat, huong_dan, vbhn: mọi văn bản của nhóm
  python -m lawdata.cong ds                                     # văn bản sửa đổi theo thứ tự phải nạp, kèm trạng thái

Cổng: bo_luat | sua_doi | huong_dan | vbhn. Người nạp tự chọn đúng cổng; cổng chỉ kiểm tra văn bản có trong đúng nhóm
của nguon.yaml và lấy được chữ, rồi giao cho file của cổng đó (bo_luat.py, sua_doi.py, huong_dan.py, vbhn.py).
Trang web gọi cùng hàm nap() này, nên bấm nút và chạy lệnh cho cùng kết quả.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass

from lawdata.nen import config, db
from lawdata.doc.doc_file import LoiDocFile, doc_dong

SO_CHU_TOI_THIEU = 200  # file có ít chữ hơn thế này coi như không lấy được chữ (ảnh quét, file rỗng)


@dataclass(frozen=True)
class Cong:
    ten: str
    nhom: tuple[str, ...]   # nhóm trong nguon.yaml mà cổng nhận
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
    """Nhóm nguon.yaml chứa văn bản; văn bản không thuộc cổng này -> lỗi (nạp nhầm cổng hoặc chưa khai báo)."""
    for nhom in cong.nhom:
        if any(v["so_hieu"] == so_hieu for v in config.doc_nguon().get(nhom) or []):
            return nhom
    raise LoiCong(f"{so_hieu} không có trong nhóm {' / '.join(cong.nhom)} của nguon.yaml: khai báo trước, "
                  f"hoặc văn bản này thuộc cổng khác")


def kiem_tra_co_chu(nhom: str, so_hieu: str) -> None:
    """Văn bản phải lấy được chữ: đọc được file và có ít nhất SO_CHU_TOI_THIEU ký tự."""
    path = config.duong_dan(config.tim(nhom, so_hieu)["file"])
    try:
        dong = doc_dong(path)
    except LoiDocFile as e:
        raise LoiCong(str(e)) from e
    if sum(len(s) for s in dong) < SO_CHU_TOI_THIEU:
        raise LoiCong(f"E00_KHONG_CO_CHU: {path.name} không lấy được chữ (ảnh quét hoặc file rỗng)")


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
    tham = (["--tat-ca"] if tat_ca else ["--so-hieu", so_hieu]) + list(them)
    if xem_truoc and ten_cong != "vbhn":
        tham.append("--xem-truoc")
    if ten_cong == "bo_luat":
        from lawdata.cong import bo_luat as m
    elif ten_cong == "sua_doi":
        from lawdata.cong import sua_doi as m
    elif ten_cong == "vbhn":
        from lawdata.cong import vbhn as m
    elif tat_ca or ds[0][0] == "nghi_quyet_hdtp":
        from lawdata.cong import huong_dan as m
        if tat_ca:  # --tat-ca: nghị quyết mới; nghị quyết sửa nghị quyết nạp từng cái theo thứ tự
            tham = ["--tat-ca"] + (["--xem-truoc"] if xem_truoc else [])
    else:  # nghị quyết sửa nghị quyết đã nạp: cùng các bước với luật sửa đổi, bảng đích huong_dan
        from lawdata.cong import sua_doi as m
    return m.main(tham)


# ---------------- danh sách theo thứ tự ----------------
def danh_sach(nhom: str = "van_ban_sua_doi") -> list[dict]:
    """Văn bản sửa đổi theo thứ tự xử lý (ngày hiệu lực sớm nhất). nhom = van_ban_sua_doi (luật sửa bộ luật)
    hoặc nghi_quyet_hdtp_sua_doi (nghị quyết HĐTP sửa nghị quyết HĐTP)."""
    from lawdata.cong.sua_doi import ngay_hieu_luc_som_nhat
    out = []
    for vb in config.doc_nguon().get(nhom) or []:
        try:
            ngay = ngay_hieu_luc_som_nhat(vb["so_hieu"])
            loi = None
        except Exception as e:  # noqa: BLE001
            ngay, loi = None, str(e)[:120]
        out.append({**vb, "ngay": ngay, "loi_doc": loi})
    out.sort(key=lambda x: (x["ngay"] is None, x["ngay"] or 0, x["so_hieu"]))
    return out


def in_danh_sach() -> int:
    with db.ket_noi() as conn:
        if not conn.execute("SELECT to_regclass('van_ban_sua_doi') AS t").fetchone()["t"]:
            print(f"[{db.ten_db()}] Chưa có bảng. Chạy trước: python -m lawdata.nen.quan_tri tao_bang")
            return 1
        tt = {r["so_hieu"]: r["trang_thai_xu_ly"] for r in conn.execute(
            "SELECT so_hieu, trang_thai_xu_ly FROM van_ban_sua_doi").fetchall()}
        bl = {r["so_hieu"] for r in conn.execute("SELECT so_hieu FROM bo_luat").fetchall()}
    print(f"[{db.ten_db()}] Bộ luật đã nạp: {sorted(bl) or 'chưa có'}")
    print(f"{'#':>2}  {'Số hiệu':15s} {'Hiệu lực':10s}  {'Bộ luật đích':32s} Trạng thái")
    for i, x in enumerate(danh_sach(), 1):
        print(f"{i:>2}  {x['so_hieu']:15s} {str(x['ngay'] or '?'):10s}  {', '.join(x.get('bo_luat', [])):32s} "
              f"{tt.get(x['so_hieu'], 'chưa nạp')}{'  LỖI ĐỌC: ' + x['loi_doc'] if x['loi_doc'] else ''}")
    return 0


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.cong", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    p.add_argument("cong", choices=[*CONG, "ds"], help="cổng nạp, hoặc ds để liệt kê thứ tự")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--so-hieu", default="")
    g.add_argument("--tat-ca", action="store_true")
    p.add_argument("--xem-truoc", action="store_true", help="chỉ đọc và in, không ghi DB")
    a, them = p.parse_known_args(argv)  # tham số riêng của cổng (vd --chi-tiet, --so-mau) chuyển thẳng cho cổng
    db.ap_tham_so_db(a)
    if a.cong == "ds":
        return in_danh_sach()
    try:
        return nap(a.cong, a.so_hieu, a.tat_ca, a.xem_truoc, them)
    except LoiCong as e:
        print(f"LỖI: {e}")
        return 1
