"""Dựng bảng Điều đi kèm: "tòa áp dụng Điều u thì hay áp dụng kèm Điều v", thống kê từ bản án. Không gọi LLM.

Mỗi bản án là một tập Điều của 4 bộ luật (data/judgments.jsonl: Điều trong phần Quyết định và trong phần Nhận định).
Với cạnh u -> v:  support n(u,v) = số bản án có cả u và v;  confidence P(v|u) = n(u,v) / n(u);
                  lift = P(v|u) / P(v), với P(v) = n(v) / N.
Chỉ giữ cạnh có n(u) >= 5 và n(u,v) >= 3 trên kho 3.377 bản án; kho lớn hơn thì ngưỡng nâng cùng tỉ lệ.
Bốn bảng trong data/companion.json: chung, hinh_su, dan_su (phần Quyết định) và nhan_dinh; cạnh = [support, confidence, lift].
Dùng bảng này thế nào: xem retrieval/companion.py.
"""
from __future__ import annotations

import json

import numpy as np

from retrieval.index.chunk import DATA, doc_dieu, ma

N_U, N_UV, KHO_THAM_CHIEU = 5, 3, 3377


def _bang(cac_tap: list[list[str]], ten: list[str]) -> dict:
    """Các bản án (mỗi bản một danh sách Điều) -> {u: {v: [support, confidence, lift]}}, v xếp theo confidence giảm dần."""
    vi_tri = {m: i for i, m in enumerate(ten)}
    so_an = len(cac_tap)
    ti_le = max(1.0, so_an / KHO_THAM_CHIEU)                 # kho lớn hơn kho tham chiếu bao nhiêu lần
    X = np.zeros((so_an, len(ten)), dtype=np.float32)        # X[bản án, Điều] = 1 nếu bản án có Điều đó
    for i, tap in enumerate(cac_tap):
        X[i, [vi_tri[m] for m in tap if m in vi_tri]] = 1
    n = X.sum(0).astype(np.float64)                          # n[u] = số bản án có u
    sup = (X.T @ X).astype(np.float64)                       # sup[u, v] = số bản án có cả u và v
    np.fill_diagonal(sup, 0)
    sup[n < round(N_U * ti_le)] = 0                          # bỏ Điều u quá ít bản án
    sup[sup < round(N_UV * ti_le)] = 0                       # bỏ cạnh quá ít bản án
    conf = sup / np.maximum(n, 1)[:, None]                   # P(v|u)
    lift = conf * so_an / np.maximum(n, 1)[None, :]          # P(v|u) / P(v)
    bang = {}
    for u in np.flatnonzero(sup.any(1)):
        cac_v = sorted(np.flatnonzero(sup[u]), key=lambda v: (-conf[u, v], v))
        bang[ten[u]] = {ten[v]: [int(sup[u, v]), round(conf[u, v], 4), round(lift[u, v], 3)] for v in cac_v}
    return bang


def dung() -> dict:
    """Dựng bốn bảng từ data/judgments.jsonl, ghi data/companion.json. Trả {tên bảng: số Điều có cạnh}."""
    with (DATA / "judgments.jsonl").open(encoding="utf-8") as f:
        an = [json.loads(dong) for dong in f]
    ten = sorted({ma(d) for d in doc_dieu()})
    bang = {"chung": _bang([r["dieu"] for r in an], ten),
            "nhan_dinh": _bang([r["nhan_dinh"] for r in an], ten)}
    for loai in ("hinh_su", "dan_su"):
        bang[loai] = _bang([r["dieu"] for r in an if r["loai"] == loai], ten)
    (DATA / "companion.json").write_text(json.dumps(bang, ensure_ascii=False), encoding="utf-8")
    return {"ban_an": len(an)} | {ten_bang: len(b) for ten_bang, b in bang.items()}
