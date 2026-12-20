"""Kho luật theo thời gian: lưu file JSON và áp lệnh sửa đổi vào Điều.

  data/goc/<bộ luật>.json      bộ luật gốc đã cắt (Module 1), không bao giờ sửa
  data/de_xuat/<văn bản>.json  lệnh sửa do agent đề xuất + trạng thái duyệt từng Điều
  data/kho/<bộ luật>.json      kho chính thức = gốc + các đề xuất ĐÃ DUYỆT (dựng lại bằng dung_kho)
  data/huong_dan/<văn bản>.json văn bản hướng dẫn và các Điều nó hướng dẫn (huong_dan.py)

Chunk = một phiên bản của một Điều: tu, den, nguon + tieu_de, noi_dung, khoan[...]. Sửa luật không ghi đè:
chunk cũ được đóng ngày (den), chunk mới thêm vào sau nó.

Lệnh sửa (agent chỉ sinh ra 5 loại này):
  thay         thay cả Điều / một khoản / một điểm bằng các dòng chép từ văn bản sửa đổi (Điều chưa có = thêm Điều mới)
  chen         chèn các dòng vào cuối Điều / cuối khoản / ngay sau một điểm
  bai_bo       bỏ cả Điều / một khoản / một điểm
  thay_cum_tu  thay (hoặc bỏ) một cụm từ trong Điều / khoản / điểm, hoặc trong tên Điều
  doi_ngay     đổi ngày bắt đầu có hiệu lực của cả bộ luật
"""
from __future__ import annotations

import json
import re
from datetime import date
from functools import reduce
from pathlib import Path

from kho_luat.van_ban import RE_DIEM, RE_DIEU, RE_KHOAN, cat

THU_MUC = Path(__file__).resolve().parent / "data"
CHO, DUYET, TU_CHOI = "cho", "duyet", "tu_choi"


class LoiLenh(Exception):
    """Lệnh không áp được (không thấy khoản, không thấy cụm từ...). Báo lại cho agent để nó sửa."""


# ---------------------------------------------------------------------------------------------- đọc / ghi file

def ghi(loai: str, du_lieu: dict) -> None:
    f = THU_MUC / loai / (du_lieu["so_hieu"].replace("/", "-") + ".json")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(du_lieu, ensure_ascii=False, indent=1), encoding="utf-8")


def doc(loai: str, so_hieu: str) -> dict | None:
    f = THU_MUC / loai / (so_hieu.replace("/", "-") + ".json")
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def tat_ca(loai: str) -> list[dict]:
    """Mọi file của một loại; văn bản sửa đổi xếp theo ngày hiệu lực."""
    ds = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((THU_MUC / loai).glob("*.json"))]
    return sorted(ds, key=lambda v: v.get("ngay_hieu_luc") or "")


# ---------------------------------------------------------------------------------------------- áp một lệnh

def thu_tu(so: str) -> tuple[int, str]:
    """Khóa xếp số Điều: 217 < 217a < 218."""
    return int(re.match(r"\d+", so).group()), so


def _khoang(dong: list[str], khoan: str | None, diem: str | None) -> tuple[int, int]:
    """Vị trí [đầu, cuối) của khoản / điểm trong các dòng của Điều. Không nêu khoản, điểm thì là cả Điều."""
    a, b = 0, len(dong)
    for mau, so, ten in ((RE_KHOAN, khoan, "khoản"), (RE_DIEM, diem, "điểm")):
        if so is None:
            continue
        moc = [i for i in range(a, b) if mau.match(dong[i])]      # mọi dòng mở khoản (điểm) trong khoảng đang xét
        dau = next((i for i in moc if mau.match(dong[i]).group(1) == so), None)
        if dau is None:
            raise LoiLenh(f"không thấy {ten} {so}")
        cuoi = next((i for i in moc if i > dau), None)
        if cuoi is None and mau is RE_DIEM and not dong[dau].endswith(":"):
            cuoi = dau + 1      # điểm cuối của khoản: chỉ một dòng, đoạn văn sau nó thuộc về khoản
        a, b = dau, b if cuoi is None else cuoi
    return a, b


def ap_lenh(d: dict | None, lenh: dict) -> dict:
    """Điều đang có (None nếu chưa có) + một lệnh -> Điều mới. Điều ở dạng {tieu_de, dong, bai_bo}."""
    loai, khoan, diem = lenh["lenh"], lenh.get("khoan"), lenh.get("diem")
    moi = lenh.get("moi")
    if d is None or d["bai_bo"]:
        if loai != "thay" or khoan or not RE_DIEU.match(moi[0]):
            raise LoiLenh("Điều này chưa có (hoặc đã bãi bỏ): chỉ thêm được bằng lệnh thay cả Điều, dòng đầu là 'Điều ...'")
        d = {"tieu_de": "", "dong": [], "bai_bo": False}
    d = {**d, "dong": list(d["dong"])}
    a, b = _khoang(d["dong"], khoan, diem)
    if loai == "thay":
        if not khoan and not diem and (m := RE_DIEU.match(moi[0])):     # dòng đầu là "Điều 173. Tên điều"
            d["tieu_de"], moi = m.group(2), moi[1:]
        d["dong"][a:b] = moi
    elif loai == "chen":
        d["dong"][b:b] = moi
    elif loai == "bai_bo":
        if khoan or diem:
            del d["dong"][a:b]
        else:
            d.update(bai_bo=True, dong=[])
    elif loai == "thay_cum_tu":
        cu, hoa = lenh["cu"], lambda s: s[:1].upper() + s[1:]
        mau = re.compile("|".join(map(re.escape, {cu, hoa(cu)})))       # cả khi cụm từ đứng đầu câu (viết hoa)
        doi = lambda s: mau.sub(lambda m: moi if m.group() == cu else hoa(moi), s).strip()
        ten = lenh.get("ten_dieu") or (not khoan and not diem)          # nêu cả Điều thì sửa cả tên Điều
        than = [] if lenh.get("ten_dieu") else d["dong"][a:b]
        if not mau.search("\n".join(than + [d["tieu_de"]] * ten)):
            raise LoiLenh(f"không thấy cụm từ «{cu}»")
        if than:
            d["dong"][a:b] = [doi(s) for s in than]
        if ten:
            d["tieu_de"] = doi(d["tieu_de"])
    else:
        raise LoiLenh(f"không có lệnh {loai}")
    return d


# ---------------------------------------------------------------------------------------------- dựng lịch sử Điều

def _mo(chunk: dict | None) -> dict | None:
    return chunk and {"tieu_de": chunk["tieu_de"], "dong": chunk["noi_dung"].split("\n") if chunk["noi_dung"] else [],
                      "bai_bo": bool(chunk.get("bai_bo"))}


def _dong(so: str, d: dict, cu: dict | None, vb: dict) -> dict:
    """Điều sau khi sửa -> chunk mới: cắt lại khoản, điểm bằng bộ cắt của Module 1."""
    moi = cat([f"Điều {so}. {d['tieu_de']}", *d["dong"]])[0]
    vi_tri = {k: (cu or {}).get(k) for k in ("phan", "chuong", "muc", "tieu_muc")}
    return {"tu": vb["ngay_hieu_luc"], "den": None, "nguon": vb["so_hieu"], **moi, **vi_tri, "bai_bo": d["bai_bo"]}


def trang_thai(vb: dict, bo_luat: str, dieu: str) -> str:
    return vb.get("duyet", {}).get(f"{bo_luat} {dieu}", CHO)


def dung(goc: dict, cac_vb: list[dict], nhan=(DUYET,), chi_gom: set[str] | None = None) -> tuple[dict, list[str]]:
    """Bộ luật gốc + các văn bản sửa đổi -> ({số Điều: [chunk theo thời gian]}, [lỗi áp]).

    nhan: chỉ áp đề xuất có trạng thái này (kho chính thức: đã duyệt; chấm agent: cả đang chờ).
    chi_gom: chỉ áp những văn bản này (chấm với một văn bản hợp nhất).
    """
    bo = goc["so_hieu"]
    cac_vb = [v for v in sorted(cac_vb, key=lambda v: v["ngay_hieu_luc"]) if chi_gom is None or v["so_hieu"] in chi_gom]
    cua = {v["so_hieu"]: [x for x in v["lenh"] if x["bo_luat"] == bo and trang_thai(v, bo, x["dieu"]) in nhan]
           for v in cac_vb}
    bat_dau = ([goc["ngay_hieu_luc"]] + [x["ngay"] for ds in cua.values() for x in ds if x["lenh"] == "doi_ngay"])[-1]
    dieu = {so: [{**c[0], "tu": bat_dau}] for so, c in goc["dieu"].items()}
    loi = []
    for vb in cac_vb:
        theo_dieu: dict[str, list[dict]] = {}
        for x in cua[vb["so_hieu"]]:
            if x["lenh"] != "doi_ngay":
                theo_dieu.setdefault(x["dieu"], []).append(x)
        for so, cac_lenh in theo_dieu.items():
            cu = dieu[so][-1] if so in dieu else None
            try:
                moi = reduce(ap_lenh, cac_lenh, _mo(cu))
            except LoiLenh as e:
                loi.append(f"{vb['so_hieu']} → Điều {so}: {e}")
                continue
            ke = cu or dieu.get(str(thu_tu(so)[0]), [None])[-1]      # Điều mới 217a: nằm cùng chương với Điều 217
            if cu:
                cu["den"] = vb["ngay_hieu_luc"]
            dieu.setdefault(so, []).append(_dong(so, moi, ke, vb))
    return dict(sorted(dieu.items(), key=lambda kv: thu_tu(kv[0]))), loi


def dung_kho() -> None:
    """Dựng lại kho chính thức từ gốc + mọi đề xuất đã duyệt."""
    cac_vb = tat_ca("de_xuat")
    for goc in tat_ca("goc"):
        dieu, loi = dung(goc, cac_vb)
        dieu = {so: [c for c in cac_ban if c["tu"] != c["den"]] for so, cac_ban in dieu.items()}   # bỏ chunk 0 ngày
        ghi("kho", {**goc, "dieu": dieu, "loi_ap": loi})


def tai_ngay(dieu: dict[str, list[dict]], ngay: str) -> dict[str, dict]:
    """{số Điều: chunk} đang có hiệu lực vào ngày 'YYYY-MM-DD'."""
    return {so: c for so, cac_ban in dieu.items() for c in cac_ban
            if c["tu"] <= ngay and (c["den"] is None or ngay < c["den"]) and not c.get("bai_bo")}


# ---------------------------------------------------------------------------------------------- tra cứu (tầng truy xuất, agent trả lời)

def lich_su(bo_luat: str, so_dieu: str) -> list[dict]:
    """Mọi chunk của một Điều theo thời gian."""
    return (doc("kho", bo_luat) or {"dieu": {}})["dieu"].get(so_dieu, [])


def lay_dieu(bo_luat: str, so_dieu: str, ngay: str | None = None) -> dict | None:
    """Chunk của Điều có hiệu lực vào ngày đó, bỏ trống = hôm nay (None: chưa có, đã bãi bỏ)."""
    c = tai_ngay({so_dieu: lich_su(bo_luat, so_dieu)}, ngay or date.today().isoformat()).get(so_dieu)
    return c and {"so_hieu": bo_luat, "so_dieu": so_dieu, **c}


def cac_dieu(ngay: str | None = None) -> list[dict]:
    """Mọi Điều của mọi bộ luật đang có hiệu lực vào ngày đó (để lập chỉ mục truy xuất)."""
    ngay = ngay or date.today().isoformat()
    return [{"so_hieu": k["so_hieu"], "so_dieu": so, **c} for k in tat_ca("kho") for so, c in tai_ngay(k["dieu"], ngay).items()]


def huong_dan(bo_luat: str, so_dieu: str, ngay: str | None = None) -> list[dict]:
    """Văn bản hướng dẫn Điều đó, đã có hiệu lực vào ngày đó."""
    ngay = ngay or date.today().isoformat()
    return [{"so_hieu": v["so_hieu"], "ten": v["ten"], "ngay_hieu_luc": v["ngay_hieu_luc"]} for v in tat_ca("huong_dan")
            if so_dieu in v["huong_dan_cho"].get(bo_luat, []) and (v["ngay_hieu_luc"] or "") <= ngay]
