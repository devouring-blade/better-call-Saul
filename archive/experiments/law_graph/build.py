"""Bảng tra "Điều đi kèm" dựng từ chính văn bản luật, không từ bản án.

Cạnh Điều A - Điều B (hai chiều), trọng số lấy max theo loại:
  dan_chieu  1.0  văn bản A viện dẫn số Điều B (dùng lại bộ bắt viện dẫn của proposed/step2_graph.py)
  thuat_ngu  0.5  văn bản A chứa thuật ngữ được định nghĩa ở B; B thuộc phần chung BLHS / BLDS, thuật ngữ là tên Điều B
                  hoặc cụm đứng trước "là" ở đầu khoản, điểm của B ("Tội phạm ít nghiêm trọng là ...")
  phan_loai  0.5  mọi Điều tội danh (BLHS phần thứ hai) - BLHS Điều 9, vì Điều 9 phân loại tội theo khung hình phạt của
                  từng tội
  nghi_quyet 0.3  một nghị quyết HĐTP hướng dẫn cả A và B
Kết quả: data/law_edges.json = {A: {B: [trọng số, [loại]]}}.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from experiments.evaluate import GOC
from experiments.proposed.step2_graph import CAU, dan_chieu_trong, doc_dieu, ma

OUT = Path(__file__).resolve().parent / "data"
WEIGHT = {"dan_chieu": 1.0, "thuat_ngu": 0.5, "phan_loai": 0.5, "nghi_quyet": 0.3}
SO_HIEU = {"100/2015/QH13": "BLHS", "101/2015/QH13": "BLTTHS", "91/2015/QH13": "BLDS", "92/2015/QH13": "BLTTDS"}
PHAN_CHUNG = {"BLHS": "phần thứ nhất", "BLDS": "phần thứ nhất"}
MAX_DF = 0.25        # thuật ngữ xuất hiện ở quá 1/4 số Điều của bộ luật thì quá chung, bỏ
MAX_NQ = 15          # nghị quyết hướng dẫn quá nhiều Điều thì không nối thành cụm
DINH_NGHIA = re.compile(r"^(?:\d+\.\s*|[a-zđ]\)\s*)?([A-ZĐÂĂÊÔƠƯÁÀẢÃẠ][^.,:;()]{3,60}?)\s+là\s")
CHUNG = ("nguyên tắc", "nhiệm vụ", "hiệu lực", "áp dụng", "cơ sở", "phạm vi", "giải thích", "đối tượng")
RAC = ("bộ luật", "không ", "trường hợp", "người nào", "tội phạm", "hình phạt")  # mở đầu cụm "... là" không phải thuật ngữ


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def terms_of(d: dict) -> set[str]:
    out = set()
    title = norm(d["tieu_de"])
    if 1 <= len(title.split()) <= 6 and not title.startswith(CHUNG):
        out.add(title)
    for line in re.split(r"\n|(?<=[.;:])\s+(?=(?:\d+\.|[a-zđ]\))\s)", d["noi_dung"] or ""):
        m = DINH_NGHIA.match(line.strip())
        if m and 2 <= len(m.group(1).split()) <= 7:
            out.add(norm(m.group(1)))
    return {t for t in out if len(t.split()) >= 2 and (t.startswith("tội phạm ") or not t.startswith(RAC))}


def build() -> tuple[dict, dict]:
    dieu = doc_dieu()
    code = {ma(d["bo_luat"], d["so_dieu"]): d for d in dieu}
    edges: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))

    def add(a: str, b: str, kind: str) -> None:
        if a != b and a in code and b in code:
            edges[a][b].add(kind)
            edges[b][a].add(kind)

    for a, d in code.items():
        for cau in CAU.split(d["noi_dung"] or ""):
            for bo, so in dan_chieu_trong(cau, d["bo_luat"]):
                add(a, ma(bo, so), "dan_chieu")

    text = {a: norm(d["noi_dung"] or "") for a, d in code.items()}
    term_hits = {}
    for b, d in code.items():
        if d["bo_luat"] not in PHAN_CHUNG or not norm(d["phan"] or "").startswith(PHAN_CHUNG[d["bo_luat"]]):
            continue
        same = [a for a in code if code[a]["bo_luat"] == d["bo_luat"]]
        for t in terms_of(d):
            hits = [a for a in same if a != b and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text[a])]
            if hits and len(hits) <= MAX_DF * len(same):
                term_hits[f"{b} | {t}"] = len(hits)
                for a in hits:
                    add(a, b, "thuat_ngu")

    for a, d in code.items():
        if d["bo_luat"] == "BLHS" and norm(d["phan"] or "").startswith("phần thứ hai"):
            add(a, "BLHS - 9", "phan_loai")

    nq_sizes = {}
    for f in sorted((GOC / "kho_luat" / "data" / "huong_dan").glob("*.json")):
        nq = json.loads(f.read_text(encoding="utf-8"))
        guided = [ma(SO_HIEU[s], so) for s, ds in (nq.get("huong_dan_cho") or {}).items() if s in SO_HIEU for so in ds]
        nq_sizes[nq["so_hieu"]] = len(guided)
        if len(guided) <= MAX_NQ:
            for i, a in enumerate(guided):
                for b in guided[i + 1:]:
                    add(a, b, "nghi_quyet")

    table = {a: {b: [max(WEIGHT[k] for k in kinds), sorted(kinds)] for b, kinds in nb.items()} for a, nb in edges.items()}
    stats = {"articles": len(code), "articles_with_edges": len(table),
             "edges_by_kind": dict(Counter(k for nb in edges.values() for kinds in nb.values() for k in kinds)),
             "terms": dict(sorted(term_hits.items())), "resolutions": nq_sizes}
    return table, stats


def main() -> None:
    table, stats = build()
    OUT.mkdir(exist_ok=True)
    (OUT / "law_edges.json").write_text(json.dumps(table, ensure_ascii=False), encoding="utf-8")
    (OUT / "law_edges_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: v for k, v in stats.items() if k not in ("terms", "resolutions")})
    for m in ("BLHS - 9", "BLHS - 12", "BLHS - 14", "BLHS - 19", "BLHS - 40", "BLDS - 116", "BLDS - 117", "BLDS - 119",
              "BLDS - 149"):
        print(m, len(table.get(m, {})), [t for t in stats["terms"] if t.startswith(m + " |")])


if __name__ == "__main__":
    main()
