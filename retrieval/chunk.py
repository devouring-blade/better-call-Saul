"""Bước 1 - cắt chunk: lấy bản hiện hành của mọi Điều từ kho luật rồi cắt thành chunk để lập chỉ mục.

Mỗi Điều (độ dài = số âm tiết của tên Điều + nội dung, không tính ký hiệu "1.", "a)"):
  - không có khoản, hoặc dài không quá TAU  -> cả Điều là 1 chunk
  - dài hơn TAU                             -> gom các khoản liên tiếp thành nhóm vừa TAU, mỗi nhóm 1 chunk
Khoản là đơn vị nhỏ nhất: mọi điểm của một khoản nằm chung một chunk; khoản tự nó dài hơn TAU thì đứng riêng.
Mỗi chunk mang tên Điều và phần mở đầu của Điều. Trường text (cho embedding) có thêm dòng ngữ cảnh
"Bộ luật > Phần > Chương > Mục"; trường text_bm25 có thêm tên bộ luật và vị trí "điều N khoản M".

Kết quả: data/dieu.json (các Điều hiện hành) và data/chunks.jsonl (mỗi dòng một chunk).
"""
from __future__ import annotations

import json
import unicodedata
from pathlib import Path

from law_builder import store

DATA = Path(__file__).resolve().parent / "data"
TAU = 300  # âm tiết
TEN_TAT = {"100/2015/QH13": "BLHS", "101/2015/QH13": "BLTTHS", "91/2015/QH13": "BLDS", "92/2015/QH13": "BLTTDS"}
TEN_BO = {"BLHS": "Bộ luật Hình sự", "BLTTHS": "Bộ luật Tố tụng hình sự", "BLDS": "Bộ luật Dân sự",
          "BLTTDS": "Bộ luật Tố tụng dân sự"}


def ma(d: dict) -> str:
    """Mã Điều dùng trong cả tầng truy xuất, ví dụ "BLHS - 173"."""
    return f"{d['bo_luat']} - {d['so_dieu']}"


def doc_dieu() -> list[dict]:
    return json.loads((DATA / "dieu.json").read_text(encoding="utf-8"))["dieu"]


def doc_chunks() -> list[dict]:
    cac_dong = (DATA / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(dong) for dong in cac_dong if dong.strip()]


def _ten_cap(s: str | None) -> str:
    """'Chương XVIII - CÁC TỘI XÂM PHẠM ...' -> 'Các tội xâm phạm ...'."""
    s = (s or "").split(" - ", 1)[-1].strip()
    return s[:1].upper() + s[1:].lower()


def doc_cay(d: dict) -> tuple[list[str], list[tuple[str, list[str]]], int]:
    """Đọc toàn văn Điều thành (các dòng mở đầu, [(số khoản, các dòng của khoản kể cả điểm)], số khoản/điểm không thấy).
    Ký hiệu '1.', 'a)' đã bỏ khỏi dòng."""
    can_thay = [(k["so"], [p["so"] for p in k.get("diem") or []]) for k in d["khoan"]]   # [(số khoản, [số điểm])]
    mo_dau, khoan = [], []
    diem_cho = []       # các điểm chưa thấy của khoản đang đọc
    da_thay = 0         # số khoản đã thấy
    for dong in d["noi_dung"].split("\n"):
        dong = dong.strip()
        if not dong:
            continue
        if da_thay < len(can_thay) and dong.startswith(f"{can_thay[da_thay][0]}."):      # dòng mở khoản kế tiếp
            so, cac_diem = can_thay[da_thay]
            diem_cho = list(cac_diem)
            khoan.append((so, [dong[len(so) + 1:].strip()]))
            da_thay += 1
        elif diem_cho and dong.startswith(f"{diem_cho[0]})"):                            # dòng mở điểm kế tiếp
            so = diem_cho.pop(0)
            khoan[-1][1].append(dong[len(so) + 1:].strip())
        elif khoan:
            khoan[-1][1].append(dong)
        else:
            mo_dau.append(dong)
    chua_thay = can_thay[da_thay:]
    khong_thay = len(chua_thay) + sum(len(cac_diem) for _, cac_diem in chua_thay) + len(diem_cho)
    return mo_dau, khoan, khong_thay


def _chunk(d: dict, mo_dau: list[str], dong: list[str], khoan: tuple[str, str] | None = None) -> dict:
    """Một chunk của Điều d. khoan = (khoản đầu, khoản cuối) khi chunk chỉ là một phần của Điều."""
    cid = f"{d['bo_luat']}_D{d['so_dieu']}"
    vi_tri = f"điều {d['so_dieu']}"
    if khoan:
        dau, cuoi = khoan
        cid += f"_K{dau}"
        vi_tri += f" khoản {dau}"
        if cuoi != dau:
            cid += f"-K{cuoi}"
            vi_tri += f" đến khoản {cuoi}"
    ten = d["tieu_de"] or ""
    ten_bo = TEN_BO[d["bo_luat"]]
    van_ban = "\n".join(x for x in (ten, "\n".join(mo_dau), "\n".join(dong)) if x)
    cac_cap = [ten_bo] + [_ten_cap(d.get(cap)) for cap in ("phan", "chuong", "muc")]
    ngu_canh = " > ".join(x for x in cac_cap if x)
    text_bm25 = unicodedata.normalize("NFC", f"{ten_bo} {vi_tri} {van_ban}").lower().replace("\n", " ")
    return {"chunk_id": cid, "bo_luat": d["bo_luat"], "so_dieu": d["so_dieu"], "ten_dieu": ten,
            "text": f"{ngu_canh}\n{van_ban}", "text_bm25": text_bm25, "so_am_tiet": len(van_ban.split())}


def _cac_dong(nhom: list[tuple[str, list[str]]]) -> list[str]:
    """Mọi dòng của một nhóm khoản."""
    return [dong for _, cac_dong in nhom for dong in cac_dong]


def cat(d: dict, tau: float = TAU) -> list[dict]:
    mo_dau, khoan, _ = doc_cay(d)

    def dai(nhom) -> int:
        """Số âm tiết của chunk nếu nó gồm tên Điều, phần mở đầu và các khoản trong nhom."""
        return len(" ".join([d["tieu_de"] or "", *mo_dau, *_cac_dong(nhom)]).split())

    if not khoan:
        return [_chunk(d, [], mo_dau)]
    if dai(khoan) <= tau:
        return [_chunk(d, mo_dau, _cac_dong(khoan))]
    cac_nhom, nhom = [], []
    for k in khoan:
        if dai(nhom + [k]) <= tau:
            nhom.append(k)
        else:                       # thêm khoản này thì quá tau: đóng nhóm đang gom, khoản này mở nhóm mới
            if nhom:
                cac_nhom.append(nhom)
            nhom = [k]
    cac_nhom.append(nhom)
    return [_chunk(d, mo_dau, _cac_dong(nhom), (nhom[0][0], nhom[-1][0])) for nhom in cac_nhom]


def tao(ngay: str | None = None) -> dict:
    """Cắt mọi Điều có hiệu lực vào ngày đó (mặc định hôm nay), ghi data/dieu.json và data/chunks.jsonl."""
    dieu = [{"bo_luat": TEN_TAT[d["so_hieu"]], **d} for d in store.cac_dieu(ngay)]
    chunks = [c for d in dieu for c in cat(d)]
    DATA.mkdir(exist_ok=True)
    noi_dung_dieu = json.dumps({"ngay": ngay, "dieu": dieu}, ensure_ascii=False, indent=1)
    (DATA / "dieu.json").write_text(noi_dung_dieu, encoding="utf-8")
    noi_dung_chunk = "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks)
    (DATA / "chunks.jsonl").write_text(noi_dung_chunk, encoding="utf-8")
    return {"dieu": len(dieu), "chunk": len(chunks),
            "dai_hon_tau": sum(c["so_am_tiet"] > TAU for c in chunks),
            "doc_loi": [ma(d) for d in dieu if doc_cay(d)[2]]}
