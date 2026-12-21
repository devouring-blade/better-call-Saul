"""File vận hành của kho luật.

  python -m law_builder build              dựng lại toàn bộ data/ từ data/input và các lệnh sửa đã có (không gọi API):
                                         cắt 4 bộ luật gốc -> áp lệnh sửa đã duyệt -> gắn văn bản hướng dẫn -> chấm
  python -m law_builder amend [file...]    agent đọc văn bản sửa đổi, ghi lệnh sửa vào data/law_store/2_proposals (gọi API, tốn tiền)
  python -m law_builder amend --dry-run    chỉ in đề bài agent sẽ nhận, không gọi API
  python -m law_builder web                trang xem kho và duyệt lệnh sửa
"""
from __future__ import annotations

import sys
from pathlib import Path

from law_builder import guidance, store
from law_builder.amend import graph, prompt
from law_builder.check import compare
from law_builder.parse.docx_reader import doc_file
from law_builder.parse.metadata import lay_thong_tin
from law_builder.parse.splitter import cat, kiem_tra

RAW = store.DAU_VAO


def cat_bo_luat() -> None:
    """Bước 1: cắt 4 bộ luật gốc trong data/input/codes thành Điều, khoản, điểm; ghi data/law_store/1_original."""
    for f in sorted((RAW / "codes").glob("*.docx")):
        dong = doc_file(f)
        bl, cac_dieu = lay_thong_tin(dong), cat(dong)
        bl["dieu"] = {}
        for d in cac_dieu:                                  # mỗi Điều bắt đầu bằng một chunk: bản gốc
            ban_goc = {"tu": bl["ngay_hieu_luc"], "den": None, "nguon": bl["so_hieu"], **d, "bai_bo": False}
            bl["dieu"][d["so"]] = [ban_goc]
        store.ghi(store.GOC, bl)

        def dem(*cap) -> int:
            """Số Phần / Chương / Mục khác nhau; Mục đếm theo cặp (chương, mục) vì số Mục lặp lại ở mỗi chương."""
            return len({tuple(d[c] for c in cap) for d in cac_dieu if d[cap[-1]]})

        so_khoan = sum(len(d["khoan"]) for d in cac_dieu)
        so_diem = sum(len(k["diem"]) for d in cac_dieu for k in d["khoan"])
        print(f"{bl['so_hieu']}  {bl['ten']}  (hiệu lực {bl['ngay_hieu_luc']})\n"
              f"   {dem('phan')} Phần, {dem('chuong')} Chương, {dem('chuong', 'muc')} Mục, "
              f"{dem('chuong', 'muc', 'tieu_muc')} Tiểu mục, {len(cac_dieu)} Điều, "
              f"{so_khoan} khoản, {so_diem} điểm; cảnh báo: {kiem_tra(cac_dieu) or 'không'}")


def build() -> None:
    print("1. Cắt bộ luật gốc")
    cat_bo_luat()

    print("2. Áp các lệnh sửa đã duyệt, dựng kho")
    store.dung_kho()
    for bo in store.tat_ca(store.KHO):
        da_sua = sum(len(cac_ban) > 1 for cac_ban in bo["dieu"].values())
        print(f"{bo['so_hieu']}  {len(bo['dieu'])} Điều, {da_sua} Điều đã sửa, lỗi áp: {len(bo['loi_ap'])}")

    print("3. Gắn văn bản hướng dẫn")
    ds = guidance.nap(RAW / "guidance")
    duoc_gan = {(bo, so) for v in ds for bo, cac_so in v["huong_dan_cho"].items() for so in cac_so}
    khong_gan = [v["so_hieu"] for v in ds if not v["huong_dan_cho"]]
    print(f"{len(ds)} văn bản hướng dẫn, gắn vào {len(duoc_gan)} Điều; không gắn được: {khong_gan or 'không'}")

    print("4. Chấm với văn bản hợp nhất")
    for k in compare.cham_tat_ca(RAW / "consolidated"):
        chua_co = f"  (chưa có: {', '.join(k['chua_co'])})" if k["chua_co"] else ""
        print(f"{k['bo_luat']:<15}{k['vbhn']:<26}{k['ty_le_khop']:>7.1%}  lệch {len(k['lech'])}, "
              f"thiếu {len(k['thieu'])}, thừa {len(k['thua'])}{chua_co}")


def _file_sua_doi(ten: list[str]) -> list[Path]:
    """File đưa vào, hoặc mọi file trong data/input/amendments, xếp theo ngày hiệu lực (văn bản có trước chạy trước)."""
    ds = [Path(t) for t in ten] or sorted((RAW / "amendments").glob("*.docx"))
    return sorted(ds, key=lambda f: lay_thong_tin(doc_file(f))["ngay_hieu_luc"] or "")


def amend(ten: list[str], chay_thu: bool) -> None:
    if chay_thu:                                            # chỉ xem agent sẽ nhận gì
        tong = 0
        for f in _file_sua_doi(ten):
            dong = doc_file(f)
            de = prompt.de_bai(dong)
            tong += len(de)
            print(f"{f.name[:60]:<62}{len(dong):>6} dòng, gửi agent {len(de):>8} ký tự")
            if ten:
                print(de)
        print(f"Tổng {tong} ký tự")
        return
    tong = 0.0
    for f in _file_sua_doi(ten):
        print(f.name[:70])
        vb = graph.chay(f)
        tong += vb["agent"]["usd"]
        print(f"   → {len(vb['lenh'])} lệnh, {vb['agent']['usd']} USD. {vb['agent']['ket_luan'][:300]}")
    store.dung_kho()
    print(f"Tổng: {tong:.2f} USD")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    viec, tham_so = (sys.argv[1:2] or ["?"])[0], sys.argv[2:]
    if viec == "build":
        build()
    elif viec == "amend":
        amend([t for t in tham_so if t != "--dry-run"], chay_thu="--dry-run" in tham_so)
    elif viec == "web":
        import uvicorn
        uvicorn.run("law_builder.web:app", host="127.0.0.1", port=8001)
    else:
        print(__doc__)
