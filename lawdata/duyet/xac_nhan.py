"""Xác nhận lại các quyết định do máy tự đưa ra (người duyệt "chay_thu").

Khi nạp sẵn DB bằng `python -m lawdata.chay_thu`, mọi đề xuất được TỰ DUYỆT và lệnh nhập tay lấy từ
lawdata/duyet/nhap_tay_*.json. Nguyên tắc "mọi thay đổi phải qua người duyệt" chỉ đúng khi một người thật xem lại từng quyết định đó.

  python -m lawdata.duyet.xac_nhan ds [--nguon 12/2017/QH14]       # còn bao nhiêu quyết định chưa người xác nhận
  python -m lawdata.duyet.xac_nhan xac_nhan --id 12 [--id 13 ...]  # người duyệt đồng ý với quyết định của máy
  python -m lawdata.duyet.xac_nhan khong_dong_y --id 12 --ly-do "…" # người duyệt không đồng ý -> cần dựng lại kho
  python -m lawdata.duyet.xac_nhan xac_nhan_nhap_tay --chi-dan 57   # xác nhận lệnh nhập tay lấy từ nhap_tay_*.json

Người duyệt = tài khoản Windows (đổi bằng biến môi trường DULIEU_NGUOI_DUYET), giống trang web.
Kết quả xác nhận được ghi vào duyet_da_luu nên giữ nguyên khi dựng lại kho. "Không đồng ý" ghi quyết định từ chối
vào duyet_da_luu; lần dựng lại kho kế tiếp (`python -m lawdata.dung_lai --dong-y`) sẽ áp quyết định mới.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys

from lawdata.kho import db
from lawdata.duyet.luu_quyet_dinh import _ghi_luu, dau_vet, khoa_chi_dan

NGUOI_TU_DONG = ("chay_thu",)


class LoiXacNhan(Exception):
    pass


def nguoi_duyet() -> str:
    return os.environ.get("DULIEU_NGUOI_DUYET") or getpass.getuser()


def _kiem_tra_nguoi(nguoi: str) -> None:
    if not nguoi or nguoi in NGUOI_TU_DONG:
        raise LoiXacNhan(f"người xác nhận phải là người thật, không phải {nguoi!r}")


def ds_de_xuat(conn, nguon: str = "") -> list[dict]:
    """Đề xuất đã duyệt / từ chối bởi máy, chưa có người xác nhận."""
    sql = ("SELECT * FROM de_xuat WHERE trang_thai IN ('da_duyet','tu_choi') AND nguoi_duyet = ANY(%s)"
           + (" AND so_hieu_nguon=%s" if nguon else "") + " ORDER BY so_hieu_nguon, valid_from, id")
    return conn.execute(sql, (list(NGUOI_TU_DONG), nguon) if nguon else (list(NGUOI_TU_DONG),)).fetchall()


def ds_nhap_tay(conn) -> list[dict]:
    """Chỉ dẫn có lệnh nhập tay do máy chép từ lawdata/duyet/nhap_tay_*.json, chưa có người xác nhận."""
    return conn.execute(
        "SELECT * FROM chi_dan WHERE lenh @> '[{\"mau\": \"nhap_tay\"}]'::jsonb AND lenh->0->>'nguoi_nhap' = ANY(%s)"
        " ORDER BY so_hieu_nguon, thu_tu", (list(NGUOI_TU_DONG),)).fetchall()


def thong_ke(conn) -> dict:
    """Số quyết định máy tự đưa ra còn chờ người xác nhận, và tổng số quyết định đã có người thật."""
    r = conn.execute(
        "SELECT count(*) FILTER (WHERE nguoi_duyet = ANY(%(m)s)) AS may,"
        " count(*) FILTER (WHERE NOT nguoi_duyet = ANY(%(m)s)) AS nguoi"
        " FROM de_xuat WHERE trang_thai IN ('da_duyet','tu_choi')", {"m": list(NGUOI_TU_DONG)}).fetchone()
    return {"de_xuat_may": r["may"], "de_xuat_nguoi": r["nguoi"], "nhap_tay_may": len(ds_nhap_tay(conn)),
            "khong_dong_y": conn.execute(
                "SELECT count(*) AS n FROM de_xuat WHERE ly_do LIKE 'KHÔNG ĐỒNG Ý%'").fetchone()["n"]}


def _lay(conn, id_de_xuat: int) -> dict:
    dx = conn.execute("SELECT * FROM de_xuat WHERE id=%s FOR UPDATE", (id_de_xuat,)).fetchone()
    if dx is None:
        raise LoiXacNhan(f"không có đề xuất #{id_de_xuat}")
    if dx["trang_thai"] not in ("da_duyet", "tu_choi") or dx["nguoi_duyet"] not in NGUOI_TU_DONG:
        raise LoiXacNhan(f"đề xuất #{id_de_xuat} không phải quyết định do máy tự đưa ra")
    return dx


def _hash_tao_ra(conn, dx: dict) -> str | None:
    """Phiên bản do đề xuất đã duyệt tạo ra (bảng đích, cùng Điều, cùng ngày bắt đầu, cùng nội dung)."""
    if dx["trang_thai"] != "da_duyet" or dx["noi_dung_de_xuat"] is None:
        return None
    r = conn.execute(f"SELECT hash FROM {dx['bang_dich']} WHERE so_hieu=%s AND so_dieu=%s AND valid_from=%s AND noi_dung=%s",
                     (dx["so_hieu"], dx["so_dieu"], dx["valid_from"], dx["noi_dung_de_xuat"])).fetchone()
    return r["hash"] if r else None


def xac_nhan(conn, id_de_xuat: int, nguoi: str) -> None:
    """Người duyệt đồng ý với quyết định của máy: ghi tên người, giờ xác nhận; lưu để dựng lại không mất."""
    _kiem_tra_nguoi(nguoi)
    with conn.transaction():
        dx = _lay(conn, id_de_xuat)
        ly_do = dx["ly_do"] if dx["trang_thai"] == "tu_choi" else f"xác nhận quyết định tự duyệt của {dx['nguoi_duyet']}"
        dx = conn.execute("UPDATE de_xuat SET nguoi_duyet=%s, ngay_duyet=now(), ly_do=%s WHERE id=%s RETURNING *",
                          (nguoi, ly_do, id_de_xuat)).fetchone()
        h = _hash_tao_ra(conn, dx)
        if h:
            conn.execute(f"UPDATE {dx['bang_dich']} SET nguoi_duyet=%s, ngay_duyet=now() WHERE hash=%s", (nguoi, h))
        _ghi_luu(conn, "de_xuat", dau_vet(dx), {
            "trang_thai": dx["trang_thai"], "nguoi_duyet": nguoi, "ly_do": dx["ly_do"],
            "ngay_duyet": dx["ngay_duyet"].isoformat(), "so_hieu_nguon": dx["so_hieu_nguon"],
            "so_hieu": dx["so_hieu"], "so_dieu": dx["so_dieu"]})


def khong_dong_y(conn, id_de_xuat: int, nguoi: str, ly_do: str) -> None:
    """Người duyệt không đồng ý với quyết định của máy. Dữ liệu đã áp KHÔNG bị gỡ ngay (các phiên bản sau dựa trên nó);
    quyết định ngược lại được lưu và có hiệu lực ở lần dựng lại kho kế tiếp."""
    _kiem_tra_nguoi(nguoi)
    if not ly_do.strip():
        raise LoiXacNhan("không đồng ý bắt buộc ghi lý do")
    with conn.transaction():
        dx = _lay(conn, id_de_xuat)
        moi = "tu_choi" if dx["trang_thai"] == "da_duyet" else "da_duyet"
        conn.execute("UPDATE de_xuat SET nguoi_duyet=%s, ngay_duyet=now(), ly_do=%s WHERE id=%s",
                     (nguoi, f"KHÔNG ĐỒNG Ý (chờ dựng lại kho, sẽ {'từ chối' if moi == 'tu_choi' else 'duyệt'}): {ly_do}",
                      id_de_xuat))
        _ghi_luu(conn, "de_xuat", dau_vet(dx), {
            "trang_thai": moi, "nguoi_duyet": nguoi, "ly_do": ly_do, "ngay_duyet": None,
            "so_hieu_nguon": dx["so_hieu_nguon"], "so_hieu": dx["so_hieu"], "so_dieu": dx["so_dieu"]})


def xac_nhan_nhap_tay(conn, chi_dan_id: int, nguoi: str) -> None:
    _kiem_tra_nguoi(nguoi)
    with conn.transaction():
        cd = conn.execute("SELECT * FROM chi_dan WHERE id=%s FOR UPDATE", (chi_dan_id,)).fetchone()
        if not cd or not cd["lenh"] or cd["lenh"][0].get("nguoi_nhap") not in NGUOI_TU_DONG:
            raise LoiXacNhan(f"chỉ dẫn #{chi_dan_id} không có lệnh nhập tay do máy chép")
        lenh = [{**l, "nguoi_nhap": nguoi} if "nguoi_nhap" in l else l for l in cd["lenh"]]
        conn.execute("UPDATE chi_dan SET lenh=%s WHERE id=%s", (db.Jsonb(lenh), chi_dan_id))
        _ghi_luu(conn, "nhap_tay", khoa_chi_dan(cd), {"lenh": lenh, "nguoi": nguoi})


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.duyet.xac_nhan", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    sp = p.add_subparsers(dest="cmd", required=True)
    x = sp.add_parser("ds"); x.add_argument("--nguon", default="")
    x = sp.add_parser("xac_nhan"); x.add_argument("--id", type=int, action="append", required=True)
    x = sp.add_parser("khong_dong_y"); x.add_argument("--id", type=int, required=True); x.add_argument("--ly-do", required=True)
    x = sp.add_parser("xac_nhan_nhap_tay"); x.add_argument("--chi-dan", type=int, required=True)
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    nguoi = nguoi_duyet()
    with db.ket_noi() as conn:
        try:
            if a.cmd == "ds":
                tk = thong_ke(conn)
                print(f"[{db.ten_db()}] Đề xuất máy tự quyết, chưa người xác nhận: {tk['de_xuat_may']}"
                      f" (đã có người: {tk['de_xuat_nguoi']}); lệnh nhập tay máy chép: {tk['nhap_tay_may']};"
                      f" không đồng ý chờ dựng lại: {tk['khong_dong_y']}")
                for dx in ds_de_xuat(conn, a.nguon):
                    print(f"  #{dx['id']:>5} {dx['so_hieu_nguon']:>16} Điều {dx['so_dieu']:>5} ({dx['so_hieu']})"
                          f" {dx['hanh_dong']} từ {dx['valid_from']} -> {dx['trang_thai']}")
                for cd in ds_nhap_tay(conn):
                    print(f"  chỉ dẫn #{cd['id']} {cd['so_hieu_nguon']} {cd['vi_tri']} (lệnh nhập tay)")
            elif a.cmd == "xac_nhan":
                for i in a.id:
                    xac_nhan(conn, i, nguoi)
                print(f"Đã xác nhận {len(a.id)} đề xuất, người xác nhận {nguoi}.")
            elif a.cmd == "khong_dong_y":
                khong_dong_y(conn, a.id, nguoi, a.ly_do)
                print("Đã lưu. Dựng lại kho để áp quyết định mới: python -m lawdata.dung_lai --dong-y")
            elif a.cmd == "xac_nhan_nhap_tay":
                xac_nhan_nhap_tay(conn, a.chi_dan, nguoi)
                print(f"Đã xác nhận lệnh nhập tay của chỉ dẫn #{a.chi_dan}.")
        except LoiXacNhan as e:
            print(f"LỖI: {e}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
