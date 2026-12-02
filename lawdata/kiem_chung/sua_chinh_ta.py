"""Sửa lỗi TRỰC TIẾP trong file .docx của data_raw (ngày 20/11/2026) và tra lại những gì đã sửa.

  python -m lawdata.kiem_chung.sua_chinh_ta            # chạy thử: chỉ báo mỗi chỗ tìm thấy bao nhiêu lần
  python -m lawdata.kiem_chung.sua_chinh_ta --ghi      # sao lưu file gốc vào data_raw/_sao_luu_truoc_sua_chinh_ta rồi sửa
  python -m lawdata.kiem_chung.sua_chinh_ta --xem      # in nguyên đoạn văn TRƯỚC (bản sao lưu) và SAU (file hiện tại) của mọi chỗ đã sửa

Mỗi mục: (file, Điều chứa lỗi hoặc None, chữ sai, chữ đúng, số lần phải gặp). Gặp khác số lần -> không sửa file đó.
Sửa ở mức đoạn văn (paragraph) của Word, giữ định dạng của đoạn chữ đầu tiên chứa lỗi.
Trang web /benchmark?xem=da_sua dùng da_sua() để hiện các chỗ đã sửa cho người quản trị xem.
"""
from __future__ import annotations

import re
import shutil
import sys
import unicodedata
import zipfile
from pathlib import Path

import docx
import yaml

GOC = Path(__file__).resolve().parents[2]
SAO_LUU = GOC / "data_raw" / "_sao_luu_truoc_sua_chinh_ta"
BLHS = "data_raw/01_Bo_luat_goc/Bộ-luật-100-2015-QH13.docx"
BLTTHS = "data_raw/01_Bo_luat_goc/Bộ-luật-101-2015-QH13.docx"
BLTTDS = "data_raw/01_Bo_luat_goc/Bộ-luật-92-2015-QH13.docx"
L12 = "data_raw/02_Van_ban_tac_dong/01_Truc_tiep_4_bo_luat/luat/12-2017-QH14__Luật Sửa đổi, bổ sung một số điều của Bộ luật Hình sự số 100-2015-QH13 số 12-2017-QH1.docx"
TTDS = "data_raw/04_van_ban_hop_nhat/to_tung_dan_su/"
TTHS = "data_raw/04_van_ban_hop_nhat/to_tung_hinh_su/"
VB_TTDS = [TTDS + f for f in ("Văn-bản-hợp-nhất-24-VBHN-VPQH__2022.docx", "Văn-bản-hợp-nhất-24-VBHN-VPQH.docx",
                              "Văn-bản-hợp-nhất-11-VBHN-VPQH.docx", "Văn-bản-hợp-nhất-12-VBHN-VPQH.docx",
                              "Văn-bản-hợp-nhất-99-VBHN-VPQH.docx")]
VB_TTHS_CU = [TTHS + f for f in ("Văn-bản-hợp-nhất-05-VBHN-VPQH.docx", "Văn-bản-hợp-nhất-10-VBHN-VPQH.docx",
                                 "Văn-bản-hợp-nhất-46-VBHN-VPQH.docx", "Văn-bản-hợp-nhất-17-VBHN-VPQH.docx",
                                 "Văn-bản-hợp-nhất-172-2026-VBHN-LQ-VPQH.docx")]
FILE_BO_LUAT = {"100/2015/QH13": BLHS, "101/2015/QH13": BLTTHS, "92/2015/QH13": BLTTDS, "12/2017/QH14": L12,
                "01/VBHN-VPQH": "data_raw/04_van_ban_hop_nhat/hinh_su/Văn-bản-hợp-nhất-01-VBHN-VPQH.docx",
                "21/VBHN-VPQH": TTDS + "Văn-bản-hợp-nhất-21-VBHN-VPQH.docx"}


VB_TTHS_MOI = [TTHS + f for f in ("Văn-bản-hợp-nhất-17-VBHN-VPQH.docx", "Văn-bản-hợp-nhất-104-VBHN-VPQH.docx",
                                  "Văn-bản-hợp-nhất-172-2026-VBHN-LQ-VPQH.docx")]


def danh_sach() -> list[tuple]:
    ds = []
    # 1) 30 lỗi chép trong bộ luật gốc và Luật 12/2017 (danh sách kèm căn cứ: lawdata/kiem_chung/da_sua_chinh_ta.yaml)
    with open(Path(__file__).resolve().parent / "da_sua_chinh_ta.yaml", encoding="utf-8") as f:
        for x in yaml.safe_load(f) or []:
            ds.append((FILE_BO_LUAT[x["so_hieu"]], x.get("dieu"), x["sai"], x["dung"], x.get("so_lan", 1)))
    # 2) Lỗi gõ trong văn bản hợp nhất
    v99, v24c = VB_TTDS[4], VB_TTDS[0]
    ds += [
        (v99, "22", "bản á n", "bản án", 1),
        (v99, "67", "k hoản", "khoản", 1),
        (v99, "70", "lợ i ích", "lợi ích", 1),
        (v99, "125", "vi ệc", "việc", 1),
        (v99, "164", "v à", "và", 1),
        (v99, "177", "nơi c ư trú", "nơi cư trú", 1),
        (v99, "220", "ng hĩa vụ", "nghĩa vụ", 1),
        (v99, "224", "phiên t òa", "phiên tòa", 1),
        (v99, "1", "xã hội - - nghề nghiệp", "xã hội - nghề nghiệp", 1),
        (v24c, "78", "sức khỏa", "sức khoẻ", 1),
    ]
    for f in VB_TTDS:
        ds.append((f, "217", "yêu cần độc lập", "yêu cầu độc lập", 1))
        ds.append((f, "132", "biện pháp khẩn tạm thời", "biện pháp khẩn cấp tạm thời", 1))
    for f in VB_TTHS_CU:
        ds.append((f, "125", "biện pháp ngặn chặn", "biện pháp ngăn chặn", 1))
    # 3) Văn bản hợp nhất THIẾU CHỮ so với luật sửa đổi đã gộp
    for f in VB_TTHS_MOI:
        ds.append((f, "119", "có thẩm quyền chuẩn trước khi", "có thẩm quyền phê chuẩn trước khi", 1))
        ds.append((f, "197", "thông báo ngay cho bằng văn bản",
                   "thông báo ngay cho Viện kiểm sát có thẩm quyền bằng văn bản", 1))
    ds.append((v99, "177", "tổ dân phố Công an xã", "tổ dân phố hoặc Công an xã", 1))
    return ds


def sua_chi_theo_vbhn() -> list[dict]:
    """Các chỗ sửa bộ luật / luật sửa đổi có căn cứ duy nhất là VBHN (chi_theo_vbhn: true trong da_sua_chinh_ta.yaml)."""
    with open(Path(__file__).resolve().parent / "da_sua_chinh_ta.yaml", encoding="utf-8") as f:
        return [{"so_hieu": x["so_hieu"], "dieu": str(x["dieu"]) if x.get("dieu") else None, "sai": x["sai"],
                 "dung": x["dung"], "so_lan": x.get("so_lan", 1)}
                for x in yaml.safe_load(f) or [] if x.get("chi_theo_vbhn")]


def _loai_file(f: str) -> str:
    return "Văn bản hợp nhất" if "04_van_ban_hop_nhat" in f else ("Luật sửa đổi" if "02_Van_ban_tac_dong" in f else "Bộ luật gốc")


def da_sua() -> list[dict]:
    """Mọi chỗ đã sửa: nguyên đoạn văn trước khi sửa (bản sao lưu) và sau khi sửa (file hiện tại)."""
    out, mo = [], {}

    def doan(p: Path, dieu: str | None) -> list[str] | None:
        """Chữ các đoạn văn của file (đọc mỗi file một lần), lọc theo Điều."""
        if p not in mo:
            if not p.exists():
                mo[p] = None
            else:
                hien, ds = None, []
                for t in _chu_cac_doan(p):
                    t = NFC(t)
                    m = RE_DIEU.match(t)
                    hien = m.group(1) if m else hien
                    ds.append((hien, t))
                mo[p] = ds
        return None if mo[p] is None else [t for d, t in mo[p] if dieu is None or d == dieu]
    for (f, dieu, sai, dung, can) in danh_sach():
        dc, dm = doan(SAO_LUU / Path(f).relative_to("data_raw"), dieu), doan(GOC / f, dieu)
        rx = _mau(NFC(sai))
        truoc = sau = ""
        if dc is not None and dm is not None:
            for i, t in enumerate(dc):
                if rx.search(t):
                    truoc = t.strip()
                    sau = dm[i].strip() if i < len(dm) else ""
                    break
        out.append({"file": Path(f).name, "loai_file": _loai_file(f), "dieu": dieu or "", "sai": sai, "dung": dung,
                    "truoc": truoc, "sau": sau, "da_sua": bool(truoc) and dung in sau})
    return out


NFC = lambda s: unicodedata.normalize("NFC", s)
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _chu_cac_doan(p: Path) -> list[str]:
    """Chữ của các đoạn văn cấp thân văn bản (như docx.Document.paragraphs) nhưng đọc XML thẳng — nhanh hơn nhiều."""
    from lxml import etree
    with zipfile.ZipFile(p) as z:
        than = etree.fromstring(z.read("word/document.xml")).find(_W + "body")
    out = []
    for x in than.iterchildren(_W + "p"):
        out.append("".join(e.text or "" if e.tag == _W + "t" else ("\t" if e.tag == _W + "tab" else "\n")
                           for e in x.iter(_W + "t", _W + "tab", _W + "br", _W + "cr")))
    return out
RE_DIEU = re.compile(r"^\s*Điều\s+(\d+[a-zđ]?)\s*(?:\[\d+\])?\s*\.")


def _mau(sai: str) -> re.Pattern:
    # khoảng trắng trong mẫu khớp mọi kiểu khoảng trắng; cho phép ký hiệu chú thích [n] chen giữa
    phan = [re.escape(t) for t in sai.split(" ")]
    return re.compile(r"(?:\s|\[\d+\])+".join(phan))


def _doan_trong_dieu(d: docx.Document, dieu: str | None):
    hien = None
    for p in d.paragraphs:
        m = RE_DIEU.match(NFC(p.text))
        if m:
            hien = m.group(1)
        if dieu is None or hien == dieu:
            yield p


def _thay_trong_doan(p, rx: re.Pattern, dung: str) -> int:
    for r in p.runs:
        r.text = NFC(r.text)
    text = "".join(r.text for r in p.runs)
    ms = list(rx.finditer(text))
    for m in reversed(ms):
        a, b, pos = m.start(), m.end(), 0
        dau = True
        for r in p.runs:
            ra, rb = pos, pos + len(r.text)
            pos = rb
            if rb <= a or ra >= b:
                continue
            s, e = max(a, ra) - ra, min(b, rb) - ra
            r.text = r.text[:s] + (dung if dau else "") + r.text[e:]
            dau = False
    return len(ms)


def chay(ghi: bool) -> int:
    theo_file: dict[str, list] = {}
    for x in danh_sach():
        theo_file.setdefault(x[0], []).append(x)
    loi = 0
    for f, muc in theo_file.items():
        path = GOC / f
        d = docx.Document(str(path))
        ok = True
        for (_, dieu, sai, dung, can) in muc:
            rx = _mau(NFC(sai))
            n = sum(len(rx.findall(NFC(p.text))) for p in _doan_trong_dieu(d, dieu))
            trang = "OK " if n == can else "SAI"
            print(f"  [{trang}] {Path(f).name[:45]:45} Điều {dieu or '-':>4}: {sai!r} -> {dung!r}  gặp {n}/{can}")
            if n != can:
                ok = False
        if not ok:
            loi += 1
            continue
        if ghi:
            dich = SAO_LUU / Path(f).relative_to("data_raw")
            dich.parent.mkdir(parents=True, exist_ok=True)
            if not dich.exists():
                shutil.copy2(path, dich)
            for (_, dieu, sai, dung, can) in muc:
                rx = _mau(NFC(sai))
                n = sum(_thay_trong_doan(p, rx, dung) for p in _doan_trong_dieu(d, dieu))
                assert n == can, (f, sai, n)
            d.save(str(path))
    print(f"\n{len(theo_file)} file, {sum(len(v) for v in theo_file.values())} mục; file có mục không khớp: {loi}"
          + ("" if ghi else "  (chạy thử, chưa ghi)"))
    return 1 if loi else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if "--xem" in sys.argv:
        for x in da_sua():
            print(f"== {x['loai_file']} {x['file']} Điều {x['dieu'] or '-'}: {x['sai']!r} -> {x['dung']!r}  {'ĐÃ SỬA' if x['da_sua'] else 'CHƯA SỬA'}")
            print("   TRƯỚC:", x["truoc"])
            print("   SAU:  ", x["sau"])
        raise SystemExit(0)
    raise SystemExit(chay("--ghi" in sys.argv))
