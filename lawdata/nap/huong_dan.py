"""Pipeline C: nạp nghị quyết Hội đồng Thẩm phán (đặc tả 6.2).

  python -m lawdata.nap.huong_dan --so-hieu 01/2021/NQ-HĐTP --xem-truoc
  python -m lawdata.nap.huong_dan --so-hieu 01/2021/NQ-HĐTP
  python -m lawdata.nap.huong_dan --tat-ca

Mỗi Điều của nghị quyết thành một đề xuất (bang_dich = huong_dan) kèm huong_dan_cho; người duyệt kiểm tra
liên kết rồi duyệt bằng `python -m lawdata.duyet.duyet` hoặc trang web.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date

from lawdata.kho import config, db
from lawdata.doc.cay_dieu import phan_tich_van_ban, tuan_tu_hoa
from lawdata.doc.doc_file import doc_dong
from lawdata.doc.tham_chieu import bat_tham_chieu
from lawdata.doc.ten_bo_luat import bang_cua_van_ban
from lawdata.nap.llm_doc import lien_ket_nghi_quyet

NGAY = r"(?P<d>\d{1,2}) tháng (?P<m>\d{1,2}) năm (?P<y>\d{4})"
HL = re.compile(rf"(?:Nghị quyết này|và)\b.*?có hiệu lực (?:thi hành )?(?:kể )?từ ngày {NGAY}")
HL_NGAY_KY = re.compile(r"Nghị quyết này có hiệu lực (?:thi hành )?(?:kể )?từ ngày (?:được )?(?:thông qua|ký|ban hành)")
RE_KET_THUC = re.compile(r"^(?:TM\.\s*HỘI ĐỒNG THẨM PHÁN|Nơi nhận:?|CHÁNH ÁN$)")


class LoiPipelineC(Exception):
    pass


def _ngay(m) -> date:
    return date(int(m.group("y")), int(m.group("m")), int(m.group("d")))


def phan_tich(so_hieu: str) -> dict:
    cfg = config.tim("nghi_quyet_hdtp", so_hieu)
    path = config.duong_dan(cfg["file"])
    dong = doc_dong(path)
    ngay_bh = None
    for s in dong[:12]:
        m = re.search(rf"ngày {NGAY}", s)
        if m:
            ngay_bh = _ngay(m)
            break
    bd = next((i for i, s in enumerate(dong) if re.match(r"^Điều\s+1\s*\.", s)), None)
    if bd is None:
        raise LoiPipelineC("không tìm thấy 'Điều 1.'")
    kt = next((i for i in range(bd, len(dong)) if RE_KET_THUC.match(dong[i])), len(dong))
    ds = phan_tich_van_ban(dong[bd:kt], bd)
    # Bỏ các 'Điều' lặp số (thường do biểu mẫu kèm theo): chỉ giữ dãy tăng liên tục từ Điều 1
    giu, mong = [], 1
    for x in ds:
        if x.dieu.so == str(mong):
            giu.append(x)
            mong += 1
    ds = giu
    ngay_hl = None
    for x in ds:
        if re.search(r"(?i)hiệu lực thi hành|điều khoản thi hành", x.dieu.tieu_de):
            m = HL.search(" ".join(tuan_tu_hoa(x.dieu).split("\n")))
            if m:
                ngay_hl = _ngay(m)
            elif HL_NGAY_KY.search(tuan_tu_hoa(x.dieu)):
                ngay_hl = ngay_bh
    llm, ngay_llm = lien_ket_nghi_quyet(so_hieu, dong)
    ngay_hl = ngay_hl or ngay_llm
    if ngay_hl is None:
        raise LoiPipelineC("C01_NGAY_HIEU_LUC: không đọc được ngày hiệu lực "
                           "(nếu văn bản nguồn ghi sai, thay file đúng rồi nạp lại)")
    if not ds:
        raise LoiPipelineC("không tách được Điều nào")
    ten_bl = bang_cua_van_ban(dong)
    pham_vi = bat_tham_chieu(ds[0].dieu.tieu_de + "\n" + tuan_tu_hoa(ds[0].dieu), ten_bl)
    if not pham_vi:
        # Một số nghị quyết không có Điều 'Phạm vi': lấy tham chiếu ở trích yếu / căn cứ trước Điều 1
        pham_vi = bat_tham_chieu("\n".join(dong[:bd]), ten_bl)
    tc_moi_dieu = [bat_tham_chieu(x.dieu.tieu_de + "\n" + tuan_tu_hoa(x.dieu), ten_bl) for x in ds]
    # LLM đã đọc Điều nào thì liên kết tới 4 bộ luật lấy theo LLM; liên kết tới luật khác giữ của code
    tc_moi_dieu = [[*llm[x.dieu.so], *(t for t in tc if t["so_hieu"] not in config.bo_luat())] if llm.get(x.dieu.so) else tc
                   for x, tc in zip(ds, tc_moi_dieu)]
    pham_vi_hop = False
    if not pham_vi:
        # Điều 1 chỉ nêu chung chung: phạm vi = hợp tham chiếu của mọi Điều (quy tắc cố định, có cảnh báo)
        for tc in tc_moi_dieu:
            for t in tc:
                if t not in pham_vi:
                    pham_vi.append(t)
        pham_vi_hop = True
    if not pham_vi:
        raise LoiPipelineC("C02_KHONG_CO_PHAM_VI: không tìm thấy tham chiếu tới Điều luật nào trong nghị quyết")
    dieu = []
    for x, tc in zip(ds, tc_moi_dieu):
        dieu.append({"so_dieu": x.dieu.so, "tieu_de": x.dieu.tieu_de, "noi_dung": tuan_tu_hoa(x.dieu),
                     "huong_dan_cho": tc or pham_vi, "tu_pham_vi": not tc})
    ten = next((dong[i + 1] for i, s in enumerate(dong[:15]) if s == "NGHỊ QUYẾT" and i + 1 < len(dong)), so_hieu)
    return {"cfg": cfg, "path": path, "dong": dong, "ngay_ban_hanh": ngay_bh, "ngay_hieu_luc": ngay_hl,
            "pham_vi": pham_vi, "pham_vi_hop": pham_vi_hop, "dieu": dieu, "ten": ten}


def ghi(kq: dict) -> int:
    sh = kq["cfg"]["so_hieu"]
    with db.ket_noi() as conn, conn.transaction():
        if conn.execute("SELECT 1 FROM nghi_quyet_hdtp WHERE so_hieu=%s", (sh,)).fetchone():
            raise LoiPipelineC(f"{sh} đã nạp")
        conn.execute(
            "INSERT INTO nghi_quyet_hdtp (so_hieu, ten, ngay_ban_hanh, ngay_hieu_luc, pham_vi, toan_van, file_goc,"
            " trang_thai_xu_ly) VALUES (%s,%s,%s,%s,%s,%s,%s,'dang_xu_ly')",
            (sh, kq["ten"], kq["ngay_ban_hanh"], kq["ngay_hieu_luc"], db.Jsonb(kq["pham_vi"]), "\n".join(kq["dong"]),
             kq["path"].read_bytes()))
        for d in kq["dieu"]:
            canh_bao = []
            for t in d["huong_dan_cho"]:
                if "/QH" in t["so_hieu"] and conn.execute("SELECT 1 FROM bo_luat WHERE so_hieu=%s", (t["so_hieu"],)).fetchone():
                    ok = conn.execute(
                        "SELECT 1 FROM dieu_luat WHERE so_hieu=%s AND so_dieu=%s AND valid_from <= %s"
                        " AND (valid_to IS NULL OR %s < valid_to)",
                        (t["so_hieu"], t["so_dieu"], kq["ngay_hieu_luc"], kq["ngay_hieu_luc"])).fetchone()
                    if not ok:
                        canh_bao.append({"ma": "C03_DICH_KHONG_TON_TAI",
                                         "chi_tiet": f"Điều {t['so_dieu']} ({t['so_hieu']}) không có phiên bản hiệu lực tại {kq['ngay_hieu_luc']}"})
            if kq["pham_vi_hop"]:
                canh_bao.append({"ma": "C05_PHAM_VI_TU_HOP",
                                 "chi_tiet": "Điều 1 không nêu Điều luật; phạm vi = hợp tham chiếu của mọi Điều"})
            if d["tu_pham_vi"]:
                canh_bao.append({"ma": "C04_LAY_THEO_PHAM_VI", "chi_tiet": "Điều này không tự nêu Điều luật; liên kết lấy theo phạm vi (Điều 1)"})
            lenh = [{"so_hieu": sh, "vi_tri": f"Điều {d['so_dieu']}", "loai_lenh": "ban_goc", "trich_doan": "",
                     "ngay_hieu_luc": kq["ngay_hieu_luc"].isoformat()}]
            conn.execute(
                "INSERT INTO de_xuat (bang_dich, so_hieu, so_dieu, hanh_dong, so_hieu_nguon, chi_dan_ids,"
                " noi_dung_de_xuat, tieu_de_de_xuat, cac_lenh, valid_from, huong_dan_cho, canh_bao)"
                " VALUES ('huong_dan',%s,%s,'tao_moi',%s,'{}',%s,%s,%s,%s,%s,%s)",
                (sh, d["so_dieu"], sh, d["noi_dung"], d["tieu_de"], db.Jsonb(lenh), kq["ngay_hieu_luc"],
                 db.Jsonb(d["huong_dan_cho"]), db.Jsonb(canh_bao)))
    return len(kq["dieu"])


def _mo_ta(t: dict) -> str:
    p = [f"điểm {t['diem']}" if t.get("diem") else "", f"khoản {t['khoan']}" if t.get("khoan") else "",
         f"Điều {t['so_dieu']}", t["so_hieu"]]
    return " ".join(x for x in p if x)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="python -m lawdata.nap.huong_dan", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    db.them_tham_so_db(p)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--so-hieu")
    g.add_argument("--tat-ca", action="store_true")
    p.add_argument("--xem-truoc", action="store_true")
    a = p.parse_args(argv)
    db.ap_tham_so_db(a)
    ds = [x["so_hieu"] for x in config.doc_nguon()["nghi_quyet_hdtp"]] if a.tat_ca else [a.so_hieu]
    ma = 0
    for sh in ds:
        try:
            kq = phan_tich(sh)
            print(f"{sh}: {kq['ten'][:90]}")
            print(f"  ban hành {kq['ngay_ban_hanh']}, hiệu lực {kq['ngay_hieu_luc']}, {len(kq['dieu'])} Điều; "
                  f"phạm vi: {', '.join(_mo_ta(t) for t in kq['pham_vi'][:6])}")
            if a.xem_truoc:
                for d in kq["dieu"]:
                    print(f"    Điều {d['so_dieu']}. {d['tieu_de'][:60]:60s} -> "
                          f"{', '.join(_mo_ta(t) for t in d['huong_dan_cho'][:4])}{' (theo phạm vi)' if d['tu_pham_vi'] else ''}")
                continue
            n = ghi(kq)
            print(f"  [{db.ten_db()}] đã ghi nghị quyết + {n} đề xuất hướng dẫn chờ duyệt")
        except (LoiPipelineC, KeyError, FileNotFoundError) as e:
            print(f"LỖI {sh}: {e}")
            ma = 1
    return ma


if __name__ == "__main__":
    raise SystemExit(main())
