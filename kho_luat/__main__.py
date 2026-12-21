"""File vận hành: chạy từng module từ dòng lệnh.

  python -m kho_luat cat             Module 1: cắt 4 bộ luật gốc thành chunk
  python -m kho_luat sua [file...]   Module 2: agent đọc văn bản sửa đổi, tạo đề xuất (gọi API, tốn tiền)
  python -m kho_luat cham            Module 4: chấm với văn bản hợp nhất
  python -m kho_luat web             Module 3: trang xem kho và duyệt đề xuất
  python -m kho_luat huong_dan       Module 5: gắn văn bản hướng dẫn vào các Điều
  python -m kho_luat xem             in đề bài agent sẽ nhận và ước tính token (không gọi API)
"""
from __future__ import annotations

import sys
from pathlib import Path

from kho_luat import agent, cham, huong_dan, kho
from kho_luat.van_ban import cat, doc_file, kiem_tra, lay_thong_tin

RAW = Path(__file__).resolve().parent.parent / "data_raw"


def lenh_cat() -> None:
    for f in sorted((RAW / "bo_luat").glob("*.docx")):
        dong = doc_file(f)
        bl, cac_dieu = lay_thong_tin(dong), cat(dong)
        bl["dieu"] = {}
        for d in cac_dieu:                                  # mỗi Điều bắt đầu bằng một chunk: bản gốc
            ban_goc = {"tu": bl["ngay_hieu_luc"], "den": None, "nguon": bl["so_hieu"], **d, "bai_bo": False}
            bl["dieu"][d["so"]] = [ban_goc]
        kho.ghi("goc", bl)

        def dem(*cap) -> int:
            """Số Phần / Chương / Mục khác nhau; Mục đếm theo cặp (chương, mục) vì số Mục lặp lại ở mỗi chương."""
            return len({tuple(d[c] for c in cap) for d in cac_dieu if d[cap[-1]]})

        so_khoan = sum(len(d["khoan"]) for d in cac_dieu)
        so_diem = sum(len(k["diem"]) for d in cac_dieu for k in d["khoan"])
        print(f"{bl['so_hieu']}  {bl['ten']}  (hiệu lực {bl['ngay_hieu_luc']})\n"
              f"   {dem('phan')} Phần, {dem('chuong')} Chương, {dem('chuong', 'muc')} Mục, "
              f"{dem('chuong', 'muc', 'tieu_muc')} Tiểu mục, {len(cac_dieu)} Điều, "
              f"{so_khoan} khoản, {so_diem} điểm; cảnh báo: {kiem_tra(cac_dieu) or 'không'}")
    kho.dung_kho()


def _file_sua_doi(ten: list[str]) -> list[Path]:
    """File đưa vào, hoặc mọi file trong data_raw/sua_doi, xếp theo ngày hiệu lực (văn bản có trước chạy trước)."""
    ds = [Path(t) for t in ten] or sorted((RAW / "sua_doi").glob("*.docx"))
    return sorted(ds, key=lambda f: lay_thong_tin(doc_file(f))["ngay_hieu_luc"] or "")


def lenh_sua(ten: list[str]) -> None:
    tong = 0.0
    for f in _file_sua_doi(ten):
        print(f.name[:70])
        vb = agent.chay(f)
        tong += vb["agent"]["usd"]
        print(f"   → {len(vb['lenh'])} lệnh, {vb['agent']['usd']} USD. {vb['agent']['ket_luan'][:300]}")
    kho.dung_kho()
    print(f"Tổng: {tong:.2f} USD")


def lenh_xem(ten: list[str]) -> None:
    tong = 0
    for f in _file_sua_doi(ten):
        dong = doc_file(f)
        de = agent.de_bai(dong)
        tong += len(de)
        print(f"{f.name[:60]:<62}{len(dong):>6} dòng, gửi agent {len(de):>8} ký tự")
        if ten:
            print(de)
    print(f"Tổng {tong} ký tự")


def lenh_cham() -> None:
    for k in cham.cham_tat_ca(RAW / "vbhn"):
        chua_co = f"  (chưa có: {', '.join(k['chua_co'])})" if k["chua_co"] else ""
        print(f"{k['bo_luat']:<15}{k['vbhn']:<26}{k['ty_le_khop']:>7.1%}  lệch {len(k['lech'])}, "
              f"thiếu {len(k['thieu'])}, thừa {len(k['thua'])}{chua_co}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    viec, tham_so = (sys.argv[1:2] or ["?"])[0], sys.argv[2:]
    if viec == "cat":
        lenh_cat()
    elif viec == "sua":
        lenh_sua(tham_so)
    elif viec == "xem":
        lenh_xem(tham_so)
    elif viec == "cham":
        lenh_cham()
    elif viec == "huong_dan":
        ds = huong_dan.nap(RAW / "huong_dan")
        duoc_gan = {(bo, so) for v in ds for bo, cac_so in v["huong_dan_cho"].items() for so in cac_so}
        khong_gan = [v["so_hieu"] for v in ds if not v["huong_dan_cho"]]
        print(f"{len(ds)} văn bản hướng dẫn, gắn vào {len(duoc_gan)} Điều; không gắn được: {khong_gan or 'không'}")
    elif viec == "web":
        import uvicorn
        uvicorn.run("kho_luat.web:app", host="127.0.0.1", port=8001)
    else:
        print(__doc__)
