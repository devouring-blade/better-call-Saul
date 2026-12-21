"""Kho luật theo thời gian: lưu file JSON và áp lệnh sửa đổi vào Điều.

  data/1_original/<bộ luật>.json   bộ luật gốc đã cắt, không bao giờ sửa
  data/2_proposals/<văn bản>.json  lệnh sửa do agent đề xuất + trạng thái duyệt từng Điều
  data/3_store/<bộ luật>.json      kho chính thức = gốc + các đề xuất ĐÃ DUYỆT (dựng lại bằng dung_kho)
  data/guidance/<văn bản>.json     văn bản hướng dẫn và các Điều nó hướng dẫn (guidance.py)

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
from pathlib import Path

from law_store.document import RE_DIEM, RE_DIEU, RE_KHOAN, cat

THU_MUC = Path(__file__).resolve().parent / "data"
GOC, DE_XUAT, KHO, HUONG_DAN = "1_original", "2_proposals", "3_store", "guidance"      # thư mục con, theo thứ tự chạy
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


def _viet_hoa_dau(s: str) -> str:
    return s[:1].upper() + s[1:]


def _thay_cum_tu(d: dict, lenh: dict, a: int, b: int) -> None:
    """Thay cụm từ lenh["cu"] bằng lenh["moi"] trong các dòng [a, b) của Điều d và / hoặc trong tên Điều."""
    cu, moi = lenh["cu"], lenh.get("moi")
    mau = re.compile("|".join(map(re.escape, [cu, _viet_hoa_dau(cu)])))     # cả khi cụm từ đứng đầu câu (viết hoa)

    def doi(dong: str) -> str:
        def cum_moi(m: re.Match) -> str:
            return moi if m.group() == cu else _viet_hoa_dau(moi)
        return mau.sub(cum_moi, dong).strip()

    chi_sua_ten = bool(lenh.get("ten_dieu"))
    ca_dieu = not lenh.get("khoan") and not lenh.get("diem")
    sua_ten = chi_sua_ten or ca_dieu                                        # nêu cả Điều thì sửa cả tên Điều
    than = [] if chi_sua_ten else d["dong"][a:b]
    noi_tim = than + ([d["tieu_de"]] if sua_ten else [])
    if not mau.search("\n".join(noi_tim)):
        raise LoiLenh(f"không thấy cụm từ «{cu}»")
    if than:
        d["dong"][a:b] = [doi(dong) for dong in than]
    if sua_ten:
        d["tieu_de"] = doi(d["tieu_de"])


def ap_lenh(d: dict | None, lenh: dict) -> dict:
    """Điều đang có (None nếu chưa có) + một lệnh -> Điều mới. Điều ở dạng {tieu_de, dong, bai_bo}."""
    loai, khoan, diem = lenh["lenh"], lenh.get("khoan"), lenh.get("diem")
    moi = lenh.get("moi")
    if d is None or d["bai_bo"]:
        if loai != "thay" or khoan or not RE_DIEU.match(moi[0]):
            raise LoiLenh("Điều này chưa có (hoặc đã bãi bỏ): chỉ thêm được bằng lệnh thay cả Điều, "
                          "dòng đầu là 'Điều ...'")
        d = {"tieu_de": "", "dong": [], "bai_bo": False}
    d = {**d, "dong": list(d["dong"])}                                      # bản sao, không sửa Điều đưa vào
    a, b = _khoang(d["dong"], khoan, diem)
    if loai == "thay":
        dong_dau = RE_DIEU.match(moi[0])
        if not khoan and not diem and dong_dau:                             # dòng đầu là "Điều 173. Tên điều"
            d["tieu_de"] = dong_dau.group(2)
            moi = moi[1:]
        d["dong"][a:b] = moi
    elif loai == "chen":
        d["dong"][b:b] = moi
    elif loai == "bai_bo":
        if khoan or diem:
            del d["dong"][a:b]
        else:
            d.update(bai_bo=True, dong=[])
    elif loai == "thay_cum_tu":
        _thay_cum_tu(d, lenh, a, b)
    else:
        raise LoiLenh(f"không có lệnh {loai}")
    return d


# ---------------------------------------------------------------------------------------------- dựng lịch sử Điều

def _mo(chunk: dict | None) -> dict | None:
    """Chunk trong kho -> Điều ở dạng ap_lenh dùng: {tieu_de, dong, bai_bo}."""
    if not chunk:
        return chunk
    dong = chunk["noi_dung"].split("\n") if chunk["noi_dung"] else []
    return {"tieu_de": chunk["tieu_de"], "dong": dong, "bai_bo": bool(chunk.get("bai_bo"))}


def _dong(so: str, d: dict, cu: dict | None, vb: dict) -> dict:
    """Điều sau khi sửa -> chunk mới: cắt lại khoản, điểm bằng bộ cắt của Module 1."""
    moi = cat([f"Điều {so}. {d['tieu_de']}", *d["dong"]])[0]
    vi_tri = {cap: (cu or {}).get(cap) for cap in ("phan", "chuong", "muc", "tieu_muc")}
    return {"tu": vb["ngay_hieu_luc"], "den": None, "nguon": vb["so_hieu"], **moi, **vi_tri, "bai_bo": d["bai_bo"]}


def trang_thai(vb: dict, bo_luat: str, dieu: str) -> str:
    return vb.get("duyet", {}).get(f"{bo_luat} {dieu}", CHO)


def dung(goc: dict, cac_vb: list[dict], nhan=(DUYET,), chi_gom: set[str] | None = None) -> tuple[dict, list[str]]:
    """Bộ luật gốc + các văn bản sửa đổi -> ({số Điều: [chunk theo thời gian]}, [lỗi áp]).

    nhan: chỉ áp đề xuất có trạng thái này (kho chính thức: đã duyệt; chấm agent: cả đang chờ).
    chi_gom: chỉ áp những văn bản này (chấm với một văn bản hợp nhất).
    """
    bo = goc["so_hieu"]
    cac_vb = sorted(cac_vb, key=lambda v: v["ngay_hieu_luc"])
    if chi_gom is not None:
        cac_vb = [v for v in cac_vb if v["so_hieu"] in chi_gom]

    lenh_cua = {}                                   # số hiệu văn bản -> các lệnh của nó được áp vào bộ luật này
    for vb in cac_vb:
        lenh_cua[vb["so_hieu"]] = [x for x in vb["lenh"]
                                   if x["bo_luat"] == bo and trang_thai(vb, bo, x["dieu"]) in nhan]

    bat_dau = goc["ngay_hieu_luc"]                  # ngày bắt đầu có hiệu lực: lệnh doi_ngay sau cùng, nếu có
    for cac_lenh in lenh_cua.values():
        for x in cac_lenh:
            if x["lenh"] == "doi_ngay":
                bat_dau = x["ngay"]

    dieu = {so: [{**cac_ban[0], "tu": bat_dau}] for so, cac_ban in goc["dieu"].items()}
    loi = []
    for vb in cac_vb:
        theo_dieu: dict[str, list[dict]] = {}       # số Điều -> các lệnh văn bản này sửa Điều đó
        for x in lenh_cua[vb["so_hieu"]]:
            if x["lenh"] != "doi_ngay":
                theo_dieu.setdefault(x["dieu"], []).append(x)
        for so, cac_lenh in theo_dieu.items():
            cu = dieu[so][-1] if so in dieu else None
            try:
                moi = _mo(cu)
                for x in cac_lenh:
                    moi = ap_lenh(moi, x)
            except LoiLenh as e:
                loi.append(f"{vb['so_hieu']} → Điều {so}: {e}")
                continue
            if cu:
                ke = cu
                cu["den"] = vb["ngay_hieu_luc"]     # đóng chunk cũ
            else:                                   # Điều mới 217a: nằm cùng chương với Điều 217
                ke = dieu.get(str(thu_tu(so)[0]), [None])[-1]
            dieu.setdefault(so, []).append(_dong(so, moi, ke, vb))
    return dict(sorted(dieu.items(), key=lambda muc: thu_tu(muc[0]))), loi


def dung_kho() -> None:
    """Dựng lại kho chính thức từ gốc + mọi đề xuất đã duyệt."""
    cac_vb = tat_ca(DE_XUAT)
    for goc in tat_ca(GOC):
        dieu, loi = dung(goc, cac_vb)
        for so, cac_ban in dieu.items():
            dieu[so] = [c for c in cac_ban if c["tu"] != c["den"]]          # bỏ chunk 0 ngày
        ghi(KHO, {**goc, "dieu": dieu, "loi_ap": loi})


def tai_ngay(dieu: dict[str, list[dict]], ngay: str) -> dict[str, dict]:
    """{số Điều: chunk} đang có hiệu lực vào ngày 'YYYY-MM-DD'."""
    ket = {}
    for so, cac_ban in dieu.items():
        for c in cac_ban:
            trong_khoang = c["tu"] <= ngay and (c["den"] is None or ngay < c["den"])
            if trong_khoang and not c.get("bai_bo"):
                ket[so] = c
    return ket


def hom_nay() -> str:
    return date.today().isoformat()


# ---------------------------------------------------------------------------------------------- tra cứu (tầng truy xuất, agent trả lời)

def lich_su(bo_luat: str, so_dieu: str) -> list[dict]:
    """Mọi chunk của một Điều theo thời gian."""
    bo = doc(KHO, bo_luat)
    return bo["dieu"].get(so_dieu, []) if bo else []


def lay_dieu(bo_luat: str, so_dieu: str, ngay: str | None = None) -> dict | None:
    """Chunk của Điều có hiệu lực vào ngày đó, bỏ trống = hôm nay (None: chưa có, đã bãi bỏ)."""
    c = tai_ngay({so_dieu: lich_su(bo_luat, so_dieu)}, ngay or hom_nay()).get(so_dieu)
    if not c:
        return c
    return {"so_hieu": bo_luat, "so_dieu": so_dieu, **c}


def cac_dieu(ngay: str | None = None) -> list[dict]:
    """Mọi Điều của mọi bộ luật đang có hiệu lực vào ngày đó (để lập chỉ mục truy xuất)."""
    ket = []
    for bo in tat_ca(KHO):
        for so, c in tai_ngay(bo["dieu"], ngay or hom_nay()).items():
            ket.append({"so_hieu": bo["so_hieu"], "so_dieu": so, **c})
    return ket


def huong_dan(bo_luat: str, so_dieu: str, ngay: str | None = None) -> list[dict]:
    """Văn bản hướng dẫn Điều đó, đã có hiệu lực vào ngày đó."""
    ngay = ngay or hom_nay()
    ket = []
    for vb in tat_ca(HUONG_DAN):
        co_huong_dan = so_dieu in vb["huong_dan_cho"].get(bo_luat, [])
        if co_huong_dan and (vb["ngay_hieu_luc"] or "") <= ngay:
            ket.append({"so_hieu": vb["so_hieu"], "ten": vb["ten"], "ngay_hieu_luc": vb["ngay_hieu_luc"]})
    return ket
