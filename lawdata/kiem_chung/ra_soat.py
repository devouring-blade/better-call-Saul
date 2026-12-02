"""Benchmark VBHN: đọc kết quả đối chiếu (van_ban_hop_nhat.ket_qua, do pipeline E ghi) và sổ kết luận.

  python -m lawdata.kiem_chung.ra_soat            # mỗi VBHN một dòng + mọi Điều chưa khớp; Điều chưa kết luận ghi "CHƯA XEM"
  python -m lawdata.kiem_chung.ra_soat --chua     # chỉ in Điều chưa có kết luận (thoát mã 1 nếu còn)

Kết luận lưu ở lawdata/kiem_chung/doi_chieu_da_xem.yaml; pipeline E đọc file đó để đếm "lệch chưa giải thích".
Trang web: /benchmark.
"""
from __future__ import annotations

import re
import sys

import yaml

from lawdata.nen import config, db
from lawdata.kiem_chung.doi_chieu_vbhn import FILE_DA_XEM, LECH, doc_da_xem

TEN_BO_LUAT = {"100/2015/QH13": "Bộ luật Hình sự", "101/2015/QH13": "Bộ luật Tố tụng hình sự",
               "92/2015/QH13": "Bộ luật Tố tụng dân sự", "91/2015/QH13": "Bộ luật Dân sự"}
KET_LUAN = {
    "vbhn_go_sai": "Văn bản hợp nhất gõ sai / thiếu chữ — dữ liệu hệ thống đúng",
    "vbhn_trinh_bay": "Chỉ khác cách trình bày của văn bản hợp nhất (ký hiệu, ghi chú) — nội dung giống",
    "chinh_ta": "Chỉ khác chính tả, không đổi nghĩa",
    "can_chuyen_gia": "Câu chữ của luật hiểu được hai cách — cần chuyên gia xác nhận",
    "he_thong_sai": "HỆ THỐNG SAI — phải sửa code hoặc dữ liệu",
}
KHOP = ("khop", "khop_bien_tap", "khop_bai_bo")
KHAC = LECH + ("khong_tuong_ung", "thieu_o_tang_1", "thua_o_tang_1")
GIAI_THICH_KIEU = {
    "lech_ban_goc": "Dòng khác của kho là chữ của bộ luật gốc chưa từng bị sửa",
    "lech_van_ban_sua_doi": "Dòng khác của kho chép nguyên văn từ luật sửa đổi; VBHN ghi khác",
    "lech": "Không truy được nguồn của chỗ khác — cần xem",
    "khong_tuong_ung": "VBHN gộp luật không theo thứ tự hiệu lực, kho không có phiên bản đúng tập luật đó",
    "thieu_o_tang_1": "VBHN có Điều này, kho không có",
    "thua_o_tang_1": "Kho có Điều này, VBHN không có",
    "khop_bien_tap": "Chỉ khác viết hoa, chỗ đặt dấu thanh, i/y, dấu câu cuối dòng",
}


def _khoa(dieu: str):
    return int(re.match(r"\d+", dieu).group()), dieu


def _doc_db(conn) -> dict:
    return {r["so_hieu"]: r for r in conn.execute(
        "SELECT so_hieu, ngay_ky, ds_hop_nhat, moc_hop_nhat, ket_qua, ngay_doi_chieu FROM van_ban_hop_nhat").fetchall()}


def tong_hop(conn) -> list[dict]:
    """Mỗi VBHN khai báo trong nguon.yaml một dòng: ngày ký, các luật đã gộp, số Điều theo từng kết quả, tỉ lệ."""
    da_xem, co = doc_da_xem(), _doc_db(conn)
    out = []
    for v in config.doc_nguon()["van_ban_hop_nhat"]:
        r = co.get(v["so_hieu"]) or {}
        hang = r.get("ket_qua") or []
        dem = {k: sum(1 for h in hang if h["ket_qua"] == k) for k in KHOP}
        khac = [h["so_dieu"] for h in hang if h["ket_qua"] in KHAC]
        out.append({
            "so_hieu": v["so_hieu"], "bo_luat": v["bo_luat"], "ten_bo_luat": TEN_BO_LUAT.get(v["bo_luat"], v["bo_luat"]),
            "ngay_ky": r.get("ngay_ky"), "gop": [x["so_hieu"] for x in (r.get("ds_hop_nhat") or [])],
            "ngay_doi_chieu": r.get("ngay_doi_chieu"), "da_chay": bool(hang), "tong": len(hang), **dem,
            "khop_noi_dung": sum(dem.values()), "khac": khac,
            "nho_sua_vbhn": [h["so_dieu"] for h in hang if h.get("nho_sua_theo_vbhn")],
            "khop_doc_lap": sum(dem.values()) - sum(1 for h in hang if h.get("nho_sua_theo_vbhn")),
            "chua_xem": [h["so_dieu"] for h in hang if h["ket_qua"] in LECH and (v["bo_luat"], h["so_dieu"]) not in da_xem],
        })
    return out


def chi_tiet(conn, so_hieu: str) -> dict | None:
    """Một VBHN: thông tin + các Điều chưa khớp (kèm nguyên văn hai bên, kết luận) + các Điều chỉ khác cách viết."""
    v = next((x for x in tong_hop(conn) if x["so_hieu"] == so_hieu), None)
    if not v:
        return None
    da_xem = doc_da_xem()
    hang = (_doc_db(conn).get(so_hieu) or {}).get("ket_qua") or []
    for h in hang:
        x = da_xem.get((v["bo_luat"], h["so_dieu"]))
        h["ket_luan"], h["ghi_chu"] = (x["ket_luan"], x["ghi_chu"]) if x else ("", "")
        h["giai_thich"] = GIAI_THICH_KIEU.get(h["ket_qua"], "")
    v["ds_khac"] = [h for h in hang if h["ket_qua"] in KHAC]
    v["ds_bien_tap"] = [h for h in hang if h["ket_qua"] == "khop_bien_tap"]
    return v


def cac_cho_khong_khop(conn) -> list[dict]:
    """Mỗi (bộ luật, Điều) chưa khớp ở ít nhất một VBHN, kèm kết luận hiện có."""
    da_xem, gom = doc_da_xem(), {}
    for v in tong_hop(conn):
        for d in v["khac"]:
            g = gom.setdefault((v["bo_luat"], d), {"bo_luat": v["bo_luat"], "ten_bo_luat": v["ten_bo_luat"],
                                                   "dieu": d, "vbhn": []})
            g["vbhn"].append(v["so_hieu"])
    for k, g in gom.items():
        x = da_xem.get(k)
        g["ket_luan"], g["ghi_chu"] = (x["ket_luan"], x["ghi_chu"]) if x else ("", "")
    return sorted(gom.values(), key=lambda g: (g["bo_luat"], _khoa(g["dieu"])))


def ghi_ket_luan(bo_luat: str, dieu: str, ket_luan: str, ghi_chu: str) -> None:
    """Thêm / thay kết luận của một Điều trong doi_chieu_da_xem.yaml (giữ nguyên phần chú thích đầu file).
    ket_luan rỗng = xóa kết luận."""
    if ket_luan and ket_luan not in KET_LUAN:
        raise ValueError(f"kết luận không hợp lệ: {ket_luan!r}")
    van_ban = FILE_DA_XEM.read_text(encoding="utf-8") if FILE_DA_XEM.exists() else ""
    dau = [l for l in van_ban.split("\n") if l.startswith("#") or not l.strip()]
    while dau and not dau[-1].strip():
        dau.pop()
    muc = [x for x in (yaml.safe_load(van_ban) or []) if not (x["bo_luat"] == bo_luat and str(x["dieu"]) == str(dieu))]
    if ket_luan:
        muc.append({"bo_luat": bo_luat, "dieu": str(dieu), "ket_luan": ket_luan, "ghi_chu": ghi_chu.strip()})
    muc.sort(key=lambda x: (x["bo_luat"], _khoa(str(x["dieu"]))))
    dong = [yaml.safe_dump([x], allow_unicode=True, default_flow_style=None, width=10000, sort_keys=False).strip()
            for x in muc]
    FILE_DA_XEM.write_text("\n".join(dau) + "\n\n" + "\n".join(dong) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:] if argv is None else argv
    with db.ket_noi() as conn:
        th, ds = tong_hop(conn), cac_cho_khong_khop(conn)
    if "--chua" not in argv:
        for v in th:
            tl = f"{v['khop_noi_dung']}/{v['tong']} = {v['khop_noi_dung'] / v['tong']:.2%}" if v["tong"] else "chưa đối chiếu"
            print(f"{v['so_hieu']:22s} {v['ten_bo_luat']:24s} {tl:22s} khác: {', '.join(v['khac']) or '—'}")
        print()
    chua = [g for g in ds if not g["ket_luan"] and any(
        d in v["chua_xem"] for v in th if v["bo_luat"] == g["bo_luat"] for d in [g["dieu"]])]
    for g in ds:
        if "--chua" in argv and g not in chua:
            continue
        nhan = "CHƯA XEM" if g in chua else KET_LUAN.get(g["ket_luan"], "không tương ứng (không cần kết luận)")
        print(f"{g['ten_bo_luat']} Điều {g['dieu']} — VBHN {', '.join(g['vbhn'])}: {nhan}"
              + (f" ({g['ghi_chu']})" if g["ghi_chu"] else ""))
    print(f"\nTổng {len(ds)} Điều chưa khớp; chưa xem: {len(chua)}")
    return 1 if chua else 0


if __name__ == "__main__":
    raise SystemExit(main())
