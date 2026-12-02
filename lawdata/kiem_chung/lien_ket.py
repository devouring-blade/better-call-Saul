"""Chấm liên kết hướng dẫn -> Điều luật (pipeline C). VBHN không chấm được phần này nên cần người xem.

  python -m lawdata.kiem_chung.lien_ket              # thống kê + độ chính xác trên mẫu đã xem
  python -m lawdata.kiem_chung.lien_ket --mau        # in mẫu cần xem (hoặc trang web /lien-ket)

Mỗi liên kết thuộc một trong hai nguồn:
  tu_neu    Điều hướng dẫn tự nêu Điều luật đó trong chữ của nó (bộ bắt tham chiếu)
  pham_vi   Điều hướng dẫn không nêu Điều luật nào, liên kết lấy theo phạm vi của cả nghị quyết (cảnh báo C04)

Mẫu chấm: lấy cố định theo băm (cùng dữ liệu -> cùng mẫu), mỗi nguồn CO_MAU liên kết. Người xem ghi đúng/sai vào
lawdata/kiem_chung/lien_ket_da_xem.yaml (trang /lien-ket ghi hộ). Độ chính xác = đúng / (đúng + sai) trên phần đã xem,
tính riêng từng nguồn; kèm khoảng tin cậy 95% (Wilson) vì mẫu nhỏ.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import sys
from datetime import datetime
from pathlib import Path

import yaml

from lawdata.nen import db

FILE_DA_XEM = Path(__file__).resolve().parent / "lien_ket_da_xem.yaml"
CO_MAU = 30
DAU_FILE = """# Kết luận của người xem về từng liên kết hướng dẫn -> Điều luật (lawdata/kiem_chung/lien_ket.py).
#   khoa      '<số hiệu nghị quyết>|<Điều hướng dẫn>|<bộ luật>|<Điều luật>|<khoản>|<điểm>'
#   ket_luan  dung = Điều hướng dẫn thật sự hướng dẫn Điều luật này; sai = không
#   nguoi, luc, ghi_chu
"""


def _khoa(h: dict, t: dict) -> str:
    return "|".join([h["so_hieu"], h["so_dieu"], t["so_hieu"], str(t["so_dieu"]), str(t.get("khoan") or ""),
                     str(t.get("diem") or "")])


def mo_ta_dich(t: dict) -> str:
    return (f"{'điểm ' + str(t['diem']) + ' ' if t.get('diem') else ''}{'khoản ' + str(t['khoan']) + ' ' if t.get('khoan') else ''}"
            f"Điều {t['so_dieu']} {t['so_hieu']}")


def doc_da_xem() -> dict[str, dict]:
    if not FILE_DA_XEM.exists():
        return {}
    with open(FILE_DA_XEM, encoding="utf-8") as f:
        return {x["khoa"]: x for x in yaml.safe_load(f) or []}


def ghi_ket_luan(khoa: str, ket_luan: str, nguoi: str, ghi_chu: str = "") -> None:
    if ket_luan not in ("dung", "sai", ""):
        raise ValueError("ket_luan phải là dung / sai (rỗng = xóa)")
    ds = doc_da_xem()
    if ket_luan:
        ds[khoa] = {"khoa": khoa, "ket_luan": ket_luan, "nguoi": nguoi,
                    "luc": datetime.now().strftime("%Y-%m-%d %H:%M"), "ghi_chu": ghi_chu}
    else:
        ds.pop(khoa, None)
    with open(FILE_DA_XEM, "w", encoding="utf-8", newline="\n") as f:
        f.write(DAU_FILE)
        yaml.safe_dump(sorted(ds.values(), key=lambda x: x["khoa"]), f, allow_unicode=True, sort_keys=False, width=200)


def tat_ca_lien_ket(conn) -> list[dict]:
    """Mọi liên kết (bỏ dòng trùng, đếm ở tat_ca_lien_ket.trung) của các phiên bản hướng dẫn đang mở (valid_to NULL), kèm nguồn tu_neu / pham_vi."""
    tat_ca_lien_ket.trung = 0
    pham_vi = {(r["so_hieu"], r["so_dieu"], r["valid_from"]) for r in conn.execute(
        "SELECT so_hieu, so_dieu, valid_from FROM de_xuat WHERE bang_dich='huong_dan' AND trang_thai='da_duyet'"
        " AND canh_bao @> '[{\"ma\": \"C04_LAY_THEO_PHAM_VI\"}]'::jsonb").fetchall()}
    out = []
    for h in conn.execute("SELECT hash, so_hieu, so_dieu, tieu_de, valid_from, huong_dan_cho FROM huong_dan"
                          " WHERE valid_to IS NULL ORDER BY so_hieu, so_dieu").fetchall():
        nguon = "pham_vi" if (h["so_hieu"], h["so_dieu"], h["valid_from"]) in pham_vi else "tu_neu"
        da = set()
        for t in h["huong_dan_cho"]:
            k = _khoa(h, t)
            if k in da:  # cùng một Điều/khoản/điểm được ghi hai lần trong huong_dan_cho
                tat_ca_lien_ket.trung += 1
                continue
            da.add(k)
            out.append({"khoa": k, "nguon": nguon, "huong_dan": h, "dich": t})
    return out


tat_ca_lien_ket.trung = 0


def mau(ds: list[dict], co: int = CO_MAU) -> list[dict]:
    """Mẫu cố định: trong mỗi nguồn, xếp theo sha256(khóa), lấy `co` liên kết đầu."""
    out = []
    for nguon in ("tu_neu", "pham_vi"):
        nhom = sorted((x for x in ds if x["nguon"] == nguon),
                      key=lambda x: hashlib.sha256(x["khoa"].encode("utf-8")).hexdigest())
        out += nhom[:co]
    return out


def wilson(dung: int, n: int) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    z, p = 1.96, dung / n
    t = (p + z * z / (2 * n)) / (1 + z * z / n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, t - r), min(1.0, t + r)


def cham(conn) -> dict:
    ds = tat_ca_lien_ket(conn)
    da_xem = doc_da_xem()
    m = mau(ds)
    kq = {"tong_lien_ket": len(ds), "trung": tat_ca_lien_ket.trung, "tong_dieu_hd": len({x["huong_dan"]["hash"] for x in ds}), "nguon": {}}
    for nguon in ("tu_neu", "pham_vi"):
        tat = [x for x in ds if x["nguon"] == nguon]
        xem = [da_xem[x["khoa"]] for x in tat if x["khoa"] in da_xem]
        d = sum(1 for x in xem if x["ket_luan"] == "dung")
        kq["nguon"][nguon] = {
            "lien_ket": len(tat), "dieu_hd": len({x["huong_dan"]["hash"] for x in tat}),
            "mau": sum(1 for x in m if x["nguon"] == nguon),
            "mau_da_xem": sum(1 for x in m if x["nguon"] == nguon and x["khoa"] in da_xem),
            "da_xem": len(xem), "dung": d, "sai": len(xem) - d,
            "do_chinh_xac": d / len(xem) if xem else None, "ktc95": wilson(d, len(xem)) if xem else None}
    kq["nhieu_nhat"] = conn.execute(
        "SELECT so_hieu, so_dieu, tieu_de, jsonb_array_length(huong_dan_cho) AS k FROM huong_dan"
        " WHERE valid_to IS NULL ORDER BY k DESC, so_hieu, so_dieu LIMIT 10").fetchall()
    return kq


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.kiem_chung.lien_ket", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    p.add_argument("--mau", action="store_true", help="in mẫu cần xem")
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    with db.ket_noi() as conn:
        if a.mau:
            da_xem = doc_da_xem()
            for x in mau(tat_ca_lien_ket(conn)):
                t, h = x["dich"], x["huong_dan"]
                kl = da_xem.get(x["khoa"], {}).get("ket_luan", "CHƯA XEM")
                print(f"[{x['nguon']:7}] {kl:8} Điều {h['so_dieu']} {h['so_hieu']} ({h['tieu_de'][:50]})"
                      f" -> {mo_ta_dich(t)}")
            return 0
        kq = cham(conn)
    print(f"[{db.ten_db()}] {kq['tong_lien_ket']} liên kết của {kq['tong_dieu_hd']} Điều hướng dẫn đang hiệu lực"
          f" (thêm {kq['trung']} liên kết bị ghi trùng trong huong_dan_cho)")
    for nguon, x in kq["nguon"].items():
        dc = (f"độ chính xác {x['do_chinh_xac']:.0%} (KTC 95% {x['ktc95'][0]:.0%}–{x['ktc95'][1]:.0%}) trên {x['da_xem']} liên kết đã xem"
              if x["da_xem"] else "chưa xem liên kết nào")
        print(f"  {nguon:7}: {x['lien_ket']} liên kết / {x['dieu_hd']} Điều hướng dẫn; mẫu {x['mau_da_xem']}/{x['mau']} đã xem; {dc}")
    print("  Điều hướng dẫn gắn nhiều Điều luật nhất:")
    for r in kq["nhieu_nhat"]:
        print(f"    {r['k']:>3} Điều luật <- Điều {r['so_dieu']} {r['so_hieu']} ({r['tieu_de'][:60]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
