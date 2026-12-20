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

from kho_luat import kho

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
    return [json.loads(l) for l in (DATA / "chunks.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def _ten_cap(s: str | None) -> str:
    """'Chương XVIII - CÁC TỘI XÂM PHẠM ...' -> 'Các tội xâm phạm ...'."""
    s = (s or "").split(" - ", 1)[-1].strip()
    return s[:1].upper() + s[1:].lower()


def doc_cay(d: dict) -> tuple[list[str], list[tuple[str, list[str]]], int]:
    """Đọc toàn văn Điều thành (các dòng mở đầu, [(số khoản, các dòng của khoản kể cả điểm)], số khoản/điểm không thấy).
    Ký hiệu '1.', 'a)' đã bỏ khỏi dòng."""
    can = [(k["so"], [p["so"] for p in k.get("diem") or []]) for k in d["khoan"]]
    mo_dau, khoan, can_diem, i = [], [], [], 0
    for l in (x.strip() for x in d["noi_dung"].split("\n")):
        if not l:
            continue
        if i < len(can) and l.startswith(f"{can[i][0]}."):
            so, can_diem = can[i][0], list(can[i][1])
            khoan.append((so, [l[len(so) + 1:].strip()]))
            i += 1
        elif can_diem and l.startswith(f"{can_diem[0]})"):
            khoan[-1][1].append(l[len(can_diem.pop(0)) + 1:].strip())
        else:
            (khoan[-1][1] if khoan else mo_dau).append(l)
    return mo_dau, khoan, len(can) - i + sum(len(p) for _, p in can[i:]) + len(can_diem)


def _chunk(d: dict, mo_dau: list[str], dong: list[str], khoan: tuple[str, str] | None = None) -> dict:
    cid, vi_tri = f"{d['bo_luat']}_D{d['so_dieu']}", f"điều {d['so_dieu']}"
    if khoan:
        dau, cuoi = khoan
        cid += f"_K{dau}" + (f"-K{cuoi}" if cuoi != dau else "")
        vi_tri += f" khoản {dau}" + (f" đến khoản {cuoi}" if cuoi != dau else "")
    ten, ten_bo = d["tieu_de"] or "", TEN_BO[d["bo_luat"]]
    van_ban = "\n".join(x for x in (ten, "\n".join(mo_dau), "\n".join(dong)) if x)
    ngu_canh = " > ".join(x for x in [ten_bo] + [_ten_cap(d.get(f)) for f in ("phan", "chuong", "muc")] if x)
    return {"chunk_id": cid, "bo_luat": d["bo_luat"], "so_dieu": d["so_dieu"], "ten_dieu": ten,
            "text": f"{ngu_canh}\n{van_ban}",
            "text_bm25": unicodedata.normalize("NFC", f"{ten_bo} {vi_tri} {van_ban}").lower().replace("\n", " "),
            "so_am_tiet": len(van_ban.split())}


def cat(d: dict) -> list[dict]:
    mo_dau, khoan, _ = doc_cay(d)
    dai = lambda nhom: len(" ".join([d["tieu_de"] or "", *mo_dau, *(x for _, dong in nhom for x in dong)]).split())
    if not khoan or dai(khoan) <= TAU:
        return [_chunk(d, [] if not khoan else mo_dau, mo_dau if not khoan else [x for _, dong in khoan for x in dong])]
    ket, gom = [], []
    for k in khoan + [None]:
        if k and dai(gom + [k]) <= TAU:
            gom.append(k)
            continue
        if gom:
            ket.append(_chunk(d, mo_dau, [x for _, dong in gom for x in dong], (gom[0][0], gom[-1][0])))
        gom = [k]
    return ket


def tao(ngay: str | None = None) -> dict:
    """Cắt mọi Điều có hiệu lực vào ngày đó (mặc định hôm nay), ghi data/dieu.json và data/chunks.jsonl."""
    dieu = [{"bo_luat": TEN_TAT[d["so_hieu"]], **d} for d in kho.cac_dieu(ngay)]
    chunks = [c for d in dieu for c in cat(d)]
    DATA.mkdir(exist_ok=True)
    (DATA / "dieu.json").write_text(json.dumps({"ngay": ngay, "dieu": dieu}, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "chunks.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks), encoding="utf-8")
    return {"dieu": len(dieu), "chunk": len(chunks), "dai_hon_tau": sum(c["so_am_tiet"] > TAU for c in chunks),
            "doc_loi": [ma(d) for d in dieu if doc_cay(d)[2]]}
