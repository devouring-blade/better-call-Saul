"""Bước 2: mở rộng theo cấu trúc luật.

Đồ thị dựng từ chính kho luật hiện hành (experiments/preprocessing/data/current.json), đỉnh là Điều, hai loại cạnh:
  dan_chieu  Điều A nhắc tới Điều B, cạnh hai chiều. Bắt cả "Điều 51", "các điều 282, 299 và 304", "từ Điều 664 đến
             Điều 671". Mỗi lần nhắc thuộc về văn bản được gọi tên ngay sau nó trong cùng câu: "của Bộ luật này" hoặc
             không gọi tên -> cùng bộ luật; "Bộ luật hình sự / tố tụng hình sự / dân sự / tố tụng dân sự" -> bộ luật đó
             (nối được giữa bốn bộ luật); "Luật ...", "Nghị định ..." ... -> văn bản ngoài kho, bỏ.
  ke_ben     hai Điều liền nhau trong cùng Chương (và cùng Mục nếu có).

Lan điểm: lấy N Điều điểm cao nhất làm nguồn. Láng giềng v của nguồn u nhận
    điểm(v) = max(điểm(v), β_loại · điểm(u)),   β < 1
nên láng giềng không bao giờ vượt lên trên chính Điều nguồn của nó: đồ thị chỉ kéo thêm ứng viên vào danh sách (để bước 3
xem xét), không đẩy Điều sai lên đầu.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict

from experiments.evaluate import GOC

CURRENT = GOC / "experiments" / "preprocessing" / "data" / "current.json"
CAU = re.compile(r"[.;\n]")
# một lần nhắc: "Điều 5", "các điều 5, 6 và 7", "Điều 5 đến Điều 9", "từ Điều 5 đến 9"
NHAC = re.compile(r"(?i)\bđiều\s+(\d+[a-z]?(?:\s*(?:,|và|hoặc|đến)\s*(?:điều\s+)?\d+[a-z]?)*)")
# văn bản được gọi tên; thứ tự quan trọng: "tố tụng hình sự" phải xét trước "hình sự"
VAN_BAN = [
    (re.compile(r"(?i)bộ luật này"), "nay"),
    (re.compile(r"(?i)bộ luật tố tụng hình sự"), "BLTTHS"),
    (re.compile(r"(?i)bộ luật tố tụng dân sự"), "BLTTDS"),
    (re.compile(r"(?i)bộ luật hình sự"), "BLHS"),
    (re.compile(r"(?i)bộ luật dân sự"), "BLDS"),
    (re.compile(r"\b(Luật|Nghị định|Nghị quyết|Thông tư|Pháp lệnh|Hiến pháp|Bộ luật)\b"), None),
]


def doc_dieu() -> list[dict]:
    return json.loads(CURRENT.read_text(encoding="utf-8"))["dieu"]


def ma(bo_luat: str, so: str) -> str:
    return f"{bo_luat} - {so}"


def so_nguyen(so: str) -> int:
    return int(re.match(r"\d+", so).group())


def _so_trong(cum: str) -> list[str]:
    """'282, 299 và 304' -> 3 số; '664 đến Điều 671' -> 664..671."""
    so = re.findall(r"\d+[a-z]?", cum)
    if re.search(r"(?i)đến", cum) and len(so) == 2 and so[0].isdigit() and so[1].isdigit() \
            and 0 < int(so[1]) - int(so[0]) <= 50:
        return [str(i) for i in range(int(so[0]), int(so[1]) + 1)]
    return so


def dan_chieu_trong(cau: str, bo_cua_dieu: str) -> list[tuple[str, str]]:
    """Các (bộ luật, số Điều) được nhắc trong một câu; mỗi lần nhắc thuộc văn bản gọi tên đầu tiên đứng sau nó."""
    ten = sorted((m.start(), i, m.end(), bo) for i, (mau, bo) in enumerate(VAN_BAN) for m in mau.finditer(cau))
    # bỏ các tên bị chồng (ví dụ "Bộ luật" của mẫu chung nằm trong "Bộ luật hình sự"): mẫu cụ thể đứng trước
    loc, het = [], -1
    for vt, _, cuoi, bo in ten:
        if vt >= het:
            loc.append((vt, bo))
            het = cuoi
    kq = []
    for m in NHAC.finditer(cau):
        sau = [bo for vt, bo in loc if vt >= m.end()]
        bo = sau[0] if sau else "nay"
        if bo is None:
            continue
        for so in _so_trong(m.group(1)):
            kq.append((bo_cua_dieu if bo == "nay" else bo, so))
    return kq


def dung_do_thi(ds_dieu: list[dict]) -> dict[str, dict[str, set[str]]]:
    """{loại cạnh: {Điều: tập láng giềng}}"""
    co = {ma(d["bo_luat"], d["so_dieu"]) for d in ds_dieu}
    g = {"dan_chieu": defaultdict(set), "ke_ben": defaultdict(set)}
    for d in ds_dieu:
        a = ma(d["bo_luat"], d["so_dieu"])
        for cau in CAU.split(d["noi_dung"] or ""):
            for bo, so in dan_chieu_trong(cau, d["bo_luat"]):
                b = ma(bo, so)
                if b in co and b != a:
                    g["dan_chieu"][a].add(b)
                    g["dan_chieu"][b].add(a)
    nhom = defaultdict(list)
    for d in ds_dieu:
        nhom[(d["bo_luat"], d["chuong"], d["muc"])].append(d["so_dieu"])
    for (bo, _, _), ds in nhom.items():
        ds = sorted(ds, key=so_nguyen)
        for x, y in zip(ds, ds[1:]):
            g["ke_ben"][ma(bo, x)].add(ma(bo, y))
            g["ke_ben"][ma(bo, y)].add(ma(bo, x))
    return g


def lan_diem(diem: dict[str, float], g: dict, beta: dict[str, float], so_nguon: int) -> dict[str, float]:
    nguon = sorted(diem, key=lambda k: -diem[k])[:so_nguon]
    moi = dict(diem)
    for loai, b in beta.items():
        if not b:
            continue
        for u in nguon:
            for v in g[loai].get(u, ()):
                moi[v] = max(moi.get(v, 0.0), b * diem[u])
    return moi
