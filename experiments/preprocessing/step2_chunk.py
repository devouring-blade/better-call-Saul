"""Tầng 2, bước 2: cắt các Điều hiện hành thành chunk theo Waterfall Chunking, phương án B (đơn vị mặc định là Điều).

Đầu vào: data/current.json (bước 1). Đầu ra: data/chunks.jsonl, mỗi dòng một chunk.

Với mỗi Điều (độ dài = số âm tiết của tên Điều + câu dẫn + nội dung, không tính "Điều N.", "1.", "a)"):
  1. Không có khoản                    -> cả Điều là 1 chunk         (dieu_khong_khoan)
  2. Có khoản và dài <= TAU             -> cả Điều là 1 chunk         (dieu_tron)
  3. Dài hơn TAU: gom các khoản liên tiếp (mỗi khoản cùng mọi điểm của nó) thành nhóm vừa TAU (nhom_khoan);
     thêm khoản tiếp mà vượt TAU thì khép nhóm ở khoản trước đó, mở nhóm mới.
Khoản là đơn vị nhỏ nhất: mọi điểm của một khoản luôn nằm chung một chunk; khoản tự nó dài hơn TAU thì đứng riêng.
Mỗi chunk mang tên Điều và phần mở đầu của Điều. Mỗi câu của Điều nằm trong đúng một chunk.

Ngữ cảnh: dòng "Bộ luật > Phần > Chương > Mục" (bỏ số thứ tự, đưa về chữ thường) đặt đầu trường text cho embedding.
Trường text_bm25 chỉ thêm tên bộ luật. Ngữ cảnh không tính vào TAU, nên không làm đổi ranh giới cắt.

Đọc lại khoản, điểm từ toàn văn Điều theo số khoản / chữ điểm của tầng 1, để không mất đoạn văn đứng sau điểm cuối
(đoạn đó được tính là một phần của điểm cuối). Dòng "Tiểu mục N. ..." lẫn vào cuối Điều thì bỏ.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
TAU = 300  # âm tiết
TIEU_MUC = re.compile(r"^Tiểu mục \d+\.")
TEN_BO = {"BLHS": "Bộ luật Hình sự", "BLDS": "Bộ luật Dân sự",
          "BLTTHS": "Bộ luật Tố tụng hình sự", "BLTTDS": "Bộ luật Tố tụng dân sự"}


def _ten_cap(s: str | None) -> str:
    """'Chương XVIII - CÁC TỘI XÂM PHẠM ...' -> 'Các tội xâm phạm ...'."""
    if not s:
        return ""
    s = s.split(" - ", 1)[-1].strip()
    return s[:1].upper() + s[1:].lower()


def ngu_canh(d: dict) -> str:
    cap = [TEN_BO.get(d["bo_luat"], d["bo_luat"])] + [_ten_cap(d.get(f)) for f in ("phan", "chuong", "muc")]
    return " > ".join(x for x in cap if x)


def so_am_tiet(*doan: str) -> int:
    return sum(len(d.split()) for d in doan)


# ---------- đọc cây Điều từ toàn văn ----------

def doc_cay(d: dict) -> dict:
    """{'mo_dau': [dòng], 'khoan': [{'so', 'cau_dan': [dòng], 'diem': [{'so', 'dong': [dòng]}]}]}.
    Ký hiệu '1.', 'a)' đã bỏ khỏi dòng."""
    dong = [l.strip() for l in d["noi_dung"].split("\n") if l.strip() and not TIEU_MUC.match(l.strip())]
    can_khoan = [(k["so"], [p["so"] for p in k.get("diem") or []]) for k in d["khoan"]]
    cay = {"mo_dau": [], "khoan": []}
    dang = cay["mo_dau"]          # danh sách đang nhận dòng tiếp
    i_khoan, can_diem = 0, []
    for l in dong:
        if i_khoan < len(can_khoan) and l.startswith(f"{can_khoan[i_khoan][0]}."):
            so, can_diem = can_khoan[i_khoan]
            can_diem = list(can_diem)
            k = {"so": so, "cau_dan": [l[len(so) + 1:].strip()], "diem": []}
            cay["khoan"].append(k)
            dang, i_khoan = k["cau_dan"], i_khoan + 1
        elif can_diem and l.startswith(f"{can_diem[0]})"):
            so_diem = can_diem.pop(0)
            p = {"so": so_diem, "dong": [l[len(so_diem) + 1:].strip()]}
            cay["khoan"][-1]["diem"].append(p)
            dang = p["dong"]
        else:
            dang.append(l)
    thieu = len(can_khoan) - i_khoan + sum(len(p) for _, p in can_khoan[i_khoan:]) + len(can_diem)
    cay["loi"] = thieu  # số khoản / điểm của tầng 1 không tìm thấy trong toàn văn
    return cay


# ---------- cắt ----------

def _chunk(d: dict, loai: str, cau_dan: list[str], noi_dung: list[str], khoan: tuple[str, str] | None = None) -> dict:
    cid = f"{d['bo_luat']}_D{d['so_dieu']}"
    vi_tri = f"điều {d['so_dieu']}"
    if khoan:
        dau, cuoi = khoan
        cid += f"_K{dau}" + (f"-K{cuoi}" if cuoi != dau else "")
        vi_tri += f" khoản {dau}" + (f" đến khoản {cuoi}" if cuoi != dau else "")
        khoan = dau + (f"-{cuoi}" if cuoi != dau else "")
    ten = d["tieu_de"] or ""
    cd, nd = "\n".join(cau_dan), "\n".join(noi_dung)
    van_ban = "\n".join(x for x in (ten, cd, nd) if x)
    nc = ngu_canh(d)
    ten_bo = TEN_BO.get(d["bo_luat"], d["bo_luat"])
    return {
        "chunk_id": cid, "loai_chunk": loai,
        "bo_luat": d["bo_luat"], "so_hieu": d["so_hieu"], "so_dieu": d["so_dieu"], "tu": d["tu"], "nguon": d["nguon"],
        "khoan": khoan, "ngu_canh": nc, "ten_dieu": ten, "cau_dan": cd, "noi_dung": nd,
        "text": f"{nc}\n{van_ban}",                              # cho embedding: ngữ cảnh + tên Điều + câu dẫn + nội dung
        "text_bm25": unicodedata.normalize("NFC", f"{ten_bo} {vi_tri} {van_ban}").lower().replace("\n", " "),
        "so_am_tiet": so_am_tiet(van_ban),                       # không tính ngữ cảnh
    }


def cat(d: dict) -> tuple[list[dict], int]:
    cay = doc_cay(d)
    ten = d["tieu_de"] or ""
    mo_dau = cay["mo_dau"]
    if not cay["khoan"]:
        return [_chunk(d, "dieu_khong_khoan", [], mo_dau)], cay["loi"]

    toan_bo = [l for k in cay["khoan"] for l in k["cau_dan"] + [x for p in k["diem"] for x in p["dong"]]]
    if so_am_tiet(ten, *mo_dau, *toan_bo) <= TAU:
        return [_chunk(d, "dieu_tron", mo_dau, toan_bo)], cay["loi"]

    dong_k = lambda k: k["cau_dan"] + [x for p in k["diem"] for x in p["dong"]]
    ket, gom = [], []   # gom: các khoản trọn đang gom
    for k in cay["khoan"] + [None]:
        if k is not None and so_am_tiet(ten, *mo_dau, *(x for q in gom + [k] for x in dong_k(q))) <= TAU:
            gom.append(k)
            continue
        if gom:
            ket.append(_chunk(d, "nhom_khoan", mo_dau, [x for q in gom for x in dong_k(q)],
                              (gom[0]["so"], gom[-1]["so"])))
            gom = []
        if k is not None:
            gom = [k]   # mở nhóm mới; khoản tự nó dài hơn TAU thì đứng riêng, không tách điểm
    return ket, cay["loi"]


# ---------- kiểm tra ----------

def kiem_tra(dieu: list[dict], chunks: list[dict]) -> dict:
    """1. Đọc cây đủ chữ: số chữ của toàn văn (đã bỏ dòng Tiểu mục) = số chữ của cây + số ký hiệu '1.', 'a)' đã bỏ.
    2. Phủ kín: ghép phần mở đầu (một lần) và nội dung các chunk theo thứ tự = cây.
    3. Định danh duy nhất. 4. Chunk dài hơn TAU (chỉ được là đơn vị không chia nhỏ hơn được)."""
    gon = lambda dong: " ".join(" ".join(dong).split())
    theo_dieu: dict[str, list[dict]] = {}
    for c in chunks:
        theo_dieu.setdefault(f"{c['bo_luat']}_D{c['so_dieu']}", []).append(c)
    doc_thieu, khong_khop = [], []
    for d in dieu:
        ma = f"{d['bo_luat']}_D{d['so_dieu']}"
        cay = doc_cay(d)
        cay_dong = cay["mo_dau"] + [x for k in cay["khoan"] for x in k["cau_dan"] + [y for p in k["diem"] for y in p["dong"]]]
        so_ky_hieu = len(cay["khoan"]) + sum(len(k["diem"]) for k in cay["khoan"])
        toan_van = [l for l in d["noi_dung"].split("\n") if not TIEU_MUC.match(l.strip())]
        if cay["loi"] or len(gon(toan_van).split()) != len(gon(cay_dong).split()) + so_ky_hieu:
            doc_thieu.append(ma)
        ghep = []
        for i, c in enumerate(theo_dieu[ma]):
            cd = c["cau_dan"].split("\n") if c["cau_dan"] else []
            nd = c["noi_dung"].split("\n") if c["noi_dung"] else []
            ghep += (cd if i == 0 else []) + nd
        if gon(ghep) != gon(cay_dong):
            khong_khop.append(ma)
    ids = [c["chunk_id"] for c in chunks]
    return {
        "chunk": len(chunks), "trung_id": len(ids) - len(set(ids)),
        "dieu_doc_cay_loi": doc_thieu, "dieu_khong_khop_toan_van": khong_khop,
        "dai_hon_tau": [(c["chunk_id"], c["loai_chunk"], c["so_am_tiet"]) for c in chunks if c["so_am_tiet"] > TAU],
    }


def tao() -> tuple[list[dict], dict]:
    dieu = json.loads((DATA / "current.json").read_text(encoding="utf-8"))["dieu"]
    chunks = [c for d in dieu for c in cat(d)[0]]
    (DATA / "chunks.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in chunks), encoding="utf-8")
    kq = kiem_tra(dieu, chunks) | {"dieu": len(dieu)}
    return chunks, kq


if __name__ == "__main__":
    from collections import Counter
    chunks, kq = tao()
    print(f"{kq['dieu']} Điều -> {kq['chunk']} chunk (TAU = {TAU} âm tiết)")
    print("loại:", dict(Counter(c["loai_chunk"] for c in chunks)))
    print("trùng định danh:", kq["trung_id"])
    print("Điều đọc cây lỗi:", len(kq["dieu_doc_cay_loi"]), kq["dieu_doc_cay_loi"][:10])
    print("Điều ghép chunk không khớp toàn văn:", len(kq["dieu_khong_khop_toan_van"]), kq["dieu_khong_khop_toan_van"][:10])
    print("chunk dài hơn TAU (không chia nhỏ hơn được):", len(kq["dai_hon_tau"]), kq["dai_hon_tau"][:10])
