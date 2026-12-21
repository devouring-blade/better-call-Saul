"""Dòng lệnh tầng 1. Mỗi bước một lệnh, đưa file hoặc cả thư mục:

  python -m data_processing goc        <file|thư mục>   bước 1: nạp bộ luật gốc
  python -m data_processing sua_doi    <file|thư mục>   bước 2: nạp văn bản sửa đổi, áp vào bản gốc  [--khong-llm]
  python -m data_processing huong_dan  <file|thư mục>   bước 3: nạp văn bản hướng dẫn, gắn vào Điều
  python -m data_processing doi_chieu  <file|thư mục>   bước 4: chấm bước 2 bằng văn bản hợp nhất    [--chi-tiet]
  python -m data_processing tat_ca                      chạy đủ 4 bước với data_raw/
  (thêm --xem-truoc để chỉ xem, không lưu)

  python -m data_processing ds                          các văn bản trong kho
  python -m data_processing dieu <số hiệu> <số Điều> [--ngay YYYY-MM-DD]   bản Điều có hiệu lực ngày đó + lịch sử + hướng dẫn
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from experiments.data_processing import tra_cuu
from experiments.data_processing import kho
from experiments.data_processing.van_ban import cac_file

DATA = Path(__file__).resolve().parents[1] / "data_raw"


def _thong_tin(vb: dict) -> None:
    print(f"\n== {vb['file']}")
    for nhan, k in [("Số hiệu", "so_hieu"), ("Tên", "ten"), ("Ngày ban hành", "ngay_ban_hanh"),
                    ("Ngày hiệu lực (chung)", "ngay_hieu_luc")]:
        print(f"  {nhan:22}: {vb.get(k) or '— không đọc được'}")
    if vb.get("thay_the"):
        print(f"  {'Thay thế':22}: {', '.join(vb['thay_the'])}")


def _canh_bao(vb: dict) -> None:
    for c in vb.get("canh_bao", []):
        print(f"  ! {c}")


def in_goc(vb: dict) -> None:
    _thong_tin(vb)
    d = vb["dieu"]
    print(f"  {'Cắt được':22}: {len(d)} Điều, {sum(len(x['khoan']) for x in d)} khoản, "
          f"{sum(len(k['diem']) for x in d for k in x['khoan'])} điểm" + (f" (Điều {d[0]['so']} → {d[-1]['so']})" if d else ""))
    _canh_bao(vb)


def in_sua_doi(vb: dict) -> None:
    _thong_tin(vb)
    llm = sum(1 for x in vb["lenh"] if x.get("llm"))
    print(f"  {'Sửa văn bản':22}: {', '.join(vb['sua']) or 'không thấy văn bản nào trong phạm vi'}")
    print(f"  {'Lệnh đọc được':22}: {len(vb['lenh'])}" + (f" (LLM đọc {llm})" if llm else ""))
    for x in vb["khong_hieu"]:
        print(f"  ✘ không hiểu {x['vi_tri']}: {x['cau'][:140]}\n      {x['loi'][:200]}")
    for x in vb.get("loi_ap", []):
        print(f"  ✘ áp lỗi Điều {x['so_dieu']}: {x['loi'][:160]}\n      {x['cau_dan'][:140]}")
    for k, v in vb.get("doi_hieu_luc", {}).items():
        print(f"  Đổi ngày hiệu lực {k} thành {v}")
    _canh_bao(vb)


def in_huong_dan(vb: dict) -> None:
    _thong_tin(vb)
    for bl, ds in vb["huong_dan_cho"].items():
        print(f"  {'Hướng dẫn ' + bl:22}: Điều {', '.join(ds)}")
    _canh_bao(vb)


def in_doi_chieu(kq: dict, chi_tiet: bool = False) -> None:
    print(f"\n== {kq.get('vbhn')} ({kq.get('file')}) — bộ luật {kq.get('bo_luat')}")
    if "tong" in kq:
        print(f"  Đã gộp: {', '.join(kq['luat_gop'])}")
        print(f"  Khớp {len(kq['khop'])}/{kq['tong']} Điều ({kq['ty_le_khop']:.1%})  ·  lệch {len(kq['lech'])}"
              f"  ·  thiếu {len(kq['thieu'])}  ·  thừa {len(kq['thua'])}  ·  lỗi áp {len(kq['loi_ap'])}")
        for k in ("lech", "thieu", "thua"):
            if kq[k]:
                print(f"  {k}: Điều {', '.join(kq[k])}")
        if chi_tiet:
            for so, c in kq["chi_tiet_lech"].items():
                print(f"  -- Điều {so} (bản kho từ {c['nguon_kho']}); '-' kho, '+' VBHN:")
                for x in c["khac"]:
                    print(f"     {x[:200]}")
    _canh_bao(kq)


BUOC = {
    "goc": ("data_processing.b1_goc.nap", in_goc),
    "sua_doi": ("data_processing.b2_sua_doi.nap", in_sua_doi),
    "huong_dan": ("data_processing.b3_huong_dan.nap", in_huong_dan),
    "doi_chieu": ("data_processing.b4_doi_chieu.nap", in_doi_chieu),
}


def chay_buoc(ten: str, duong_dan: str | Path | list, xem_truoc: bool = False, **kw) -> list[dict]:
    import importlib
    mod, in_ra = BUOC[ten]
    nap = importlib.import_module(mod).nap
    out = []
    files = cac_file(*(duong_dan if isinstance(duong_dan, list) else [duong_dan]))
    if ten == "sua_doi":   # nạp dần theo thứ tự ngày hiệu lực
        from experiments.data_processing.doc import doc_file
        from experiments.data_processing.thong_tin import lay_thong_tin
        files.sort(key=lambda f: lay_thong_tin(doc_file(f))["ngay_hieu_luc"] or "")
    for f in files:
        chi_tiet = kw.pop("chi_tiet", False) if ten == "doi_chieu" else None
        vb = nap(f, xem_truoc=xem_truoc, **kw)
        in_ra(vb, chi_tiet) if ten == "doi_chieu" else in_ra(vb)
        if ten == "doi_chieu":
            kw["chi_tiet"] = chi_tiet
        out.append(vb)
    return out


def tat_ca(xem_truoc: bool = False) -> None:
    print("##### BƯỚC 1: bộ luật gốc")
    chay_buoc("goc", DATA / "bo_luat", xem_truoc)
    print("\n##### BƯỚC 2: văn bản sửa đổi bộ luật")
    chay_buoc("sua_doi", DATA / "sua_doi", xem_truoc)
    print("\n##### BƯỚC 3: văn bản hướng dẫn")
    chay_buoc("huong_dan", DATA / "huong_dan", xem_truoc)
    print("\n##### BƯỚC 4: đối chiếu văn bản hợp nhất")
    kq = chay_buoc("doi_chieu", sorted(p for p in (DATA / "vbhn").iterdir() if p.is_dir()), xem_truoc)
    print("\n##### TỔNG KẾT ĐỐI CHIẾU")
    for k in kq:
        if "tong" in k:
            print(f"  {k['vbhn']:26} {k['bo_luat']:14} khớp {len(k['khop'])}/{k['tong']} ({k['ty_le_khop']:.1%})")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m data_processing")
    sub = p.add_subparsers(dest="lenh", required=True)
    for ten in BUOC:
        s = sub.add_parser(ten)
        s.add_argument("duong_dan")
        s.add_argument("--xem-truoc", action="store_true")
        if ten == "sua_doi":
            s.add_argument("--khong-llm", action="store_true")
        if ten == "doi_chieu":
            s.add_argument("--chi-tiet", action="store_true")
    sub.add_parser("tat_ca").add_argument("--xem-truoc", action="store_true")
    sub.add_parser("ds")
    d = sub.add_parser("dieu")
    d.add_argument("so_hieu")
    d.add_argument("so_dieu")
    d.add_argument("--ngay")
    a = p.parse_args(argv)

    if a.lenh in BUOC:
        kw = {"dung_llm": not a.khong_llm} if a.lenh == "sua_doi" else {"chi_tiet": a.chi_tiet} if a.lenh == "doi_chieu" else {}
        chay_buoc(a.lenh, a.duong_dan, a.xem_truoc, **kw)
    elif a.lenh == "tat_ca":
        tat_ca(a.xem_truoc)
    elif a.lenh == "ds":
        for b, nhan in (("b1_goc", "Bộ luật gốc"), ("b2_sua_doi", "Văn bản sửa đổi"), ("b3_huong_dan", "Văn bản hướng dẫn")):
            print(f"\n{nhan}:")
            for vb in kho.tat_ca(b):
                het = kho.het_hieu_luc_tu(vb["so_hieu"])
                print(f"  {vb['so_hieu']:18} {vb['ngay_hieu_luc'] or '?':10} → {het or 'nay':10}  {(vb['ten'] or '')[:90]}")
        print("\nĐối chiếu VBHN:")
        for k in kho.tat_ca("b4_doi_chieu"):
            if "tong" in k:
                print(f"  {k['vbhn']:26} {k['bo_luat']:14} khớp {len(k['khop'])}/{k['tong']} ({k['ty_le_khop']:.1%})")
    else:
        ls = tra_cuu.lich_su(a.so_hieu, a.so_dieu)
        if not ls:
            print("Không thấy Điều này trong kho.")
            return 1
        print("Lịch sử:")
        for b in ls:
            print(f"  {b['tu']} → {b['den'] or 'nay':10}  theo {b['nguon']}" + ("  (bãi bỏ)" if b["bai_bo"] else ""))
        d = tra_cuu.lay_dieu(a.so_hieu, a.so_dieu, a.ngay)
        print(f"\nBản có hiệu lực ngày {a.ngay or 'hôm nay'}:")
        print(f"{d['chuong'] or ''}\nĐiều {d['so_dieu']}. {d['tieu_de']}\n{d['noi_dung']}" if d else "  (không có: chưa có hiệu lực / đã hết / bị bãi bỏ)")
        hd = tra_cuu.huong_dan(a.so_hieu, a.so_dieu, a.ngay)
        if hd:
            print("\nVăn bản hướng dẫn:")
            for x in hd:
                print(f"  {x['so_hieu']:18} từ {x['ngay_hieu_luc']}  {x['ten'][:100]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
