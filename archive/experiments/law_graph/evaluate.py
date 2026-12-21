"""Đo bảng tra từ văn bản luật ghép thêm vào bảng tra bản án toàn cục (cấu hình chot).

f(v) = s'(v) + a · g(v) / max g, với g cộng thêm lớp luật: mu · s'(u) · w_luật(u, v).
149 câu (188 nhãn Điều đi kèm): mu chọn trên một nửa, đo trên nửa kia (cùng cách chia của local_cooc). 1.114 câu: MRR,
P@1, R@k. 500 câu từ bản án: bảng bản án bỏ 500 bản án holdout; ứng viên chỉ đọc cache LLM, không gọi API.
Kết quả ghi data/law_metrics.json.
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
import sys
from pathlib import Path

import numpy as np

from experiments.evaluate import doc_cau_hoi
from experiments.judgment_corpus import apply, cooc, local_cooc
from experiments.law_graph.build import WEIGHT

DATA = Path(__file__).resolve().parent / "data"
MUS = (0.1, 0.25, 0.5, 1, 2, 4)
HOLDOUT_VARIANTS = {"all": ("dan_chieu", "thuat_ngu", "phan_loai", "nghi_quyet"),
                    "without_dan_chieu": ("thuat_ngu", "phan_loai", "nghi_quyet"),
                    "thuat_ngu_phan_loai": ("thuat_ngu", "phan_loai")}
KINDS = ("dan_chieu", "thuat_ngu", "phan_loai", "nghi_quyet")


def law_table(kinds=KINDS) -> dict:
    raw = json.loads((DATA / "law_edges.json").read_text(encoding="utf-8"))
    out = {}
    for u, nb in raw.items():
        for v, (_, ks) in nb.items():
            ks = [k for k in ks if k in kinds]
            if ks:
                out.setdefault(u, {})[v] = [1, max(WEIGHT[k] for k in ks), 1]
    return out


def rank(candidates, table=None, mu=0, global_tables=None):
    return [r["ma"] for r in apply.ap_dung(candidates, k=50, law_table=table, mu=mu, global_tables=global_tables)]


def targets(common, base, new):
    return {m: {"labels": sum(a == m for _, a in common),
                "gained": [i for i, a in common if a == m and m in new[i][:20] and m not in base[i][:20]],
                "lost": [i for i, a in common if a == m and m in base[i][:20] and m not in new[i][:20]]}
            for m in cooc.MUC_TIEU}


def benchmark_149() -> dict:
    candidates = json.loads((cooc.OUT / "baseline_rank.json").read_text(encoding="utf-8"))
    questions = {q["id"]: q for q in doc_cau_hoi("thuc_te", set(cooc.ten))}
    common, _ = cooc.doc_nhan_di_kem()
    ids = sorted({i for i, _ in common})
    random.Random(0).shuffle(ids)
    halves = [ids[:len(ids) // 2], ids[len(ids) // 2:]]
    pairs = [[p for p in common if p[0] in h] for h in halves]

    baseline = {i: [m for m, _ in r] for i, r in candidates.items()}
    glob = {i: rank(r) for i, r in candidates.items()}
    res = {"questions": len(questions), "companion_questions": len(ids), "companion_labels": len(common), "systems": {}}
    for name, ranks in (("baseline", baseline), ("global", glob)):
        res["systems"][name] = {"companion": cooc.recall_nhan(ranks.get, common),
                                "overall": local_cooc.overall(questions.values(), ranks)}

    variants = {"all": KINDS} | {f"only_{k}": (k,) for k in KINDS} | {f"without_{k}": tuple(x for x in KINDS if x != k)
                                                                      for k in KINDS}
    for name, kinds in variants.items():
        table = law_table(kinds)
        grid = {mu: {i: rank(candidates[i], table, mu) for i in candidates} for mu in MUS}
        on_half = {mu: [cooc.recall_nhan(grid[mu].get, p) for p in pairs] for mu in MUS}
        chosen = [max(MUS, key=lambda mu: (on_half[mu][h]["R@20"], on_half[mu][h]["R@50"], -mu)) for h in (0, 1)]
        cross = {i: grid[chosen[1 - h]][i] for h, half in enumerate(halves) for i in half}
        summary = [cooc.cham_cau(cross[i], q["nhan"]) if i in cross else
                   np.mean([cooc.cham_cau(grid[mu][i], q["nhan"]) for mu in chosen], axis=0)
                   for i, q in questions.items()]
        best = max(MUS, key=lambda mu: (cooc.recall_nhan(grid[mu].get, common)["R@20"], -mu))
        res["systems"][f"global+law_{name}"] = {
            "companion": cooc.recall_nhan(cross.get, common),
            "overall": dict(zip(cooc.TEN_COT, np.round(np.mean(summary, axis=0), 4).tolist())),
            "mu_chosen_on_half": chosen, "mu_best_full": best,
            "grid": {mu: {"companion_full": cooc.recall_nhan(grid[mu].get, common),
                          "overall_full": local_cooc.overall(questions.values(), grid[mu])} for mu in MUS},
        }
        if name == "all":
            res["targets"] = targets(common, glob, cross)
            res["targets_full_best_mu"] = targets(common, glob, grid[best])
    return res


def _cache_only(api):
    def run(name, jobs, *_args, **_kw):
        f = api.DATA / f"{name}.json"
        done = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        keys = {k: f"{k}|{hashlib.sha1(''.join(v).encode()).hexdigest()[:12]}" for k, v in jobs.items()}
        return {k: done[keys[k]] for k in jobs if keys[k] in done}
    return run


def benchmark_holdout(mu: float) -> dict:
    from experiments.judgment_corpus import holdout
    for api in (holdout.rewrite_api, holdout.decompose_api, holdout.rerank_api):
        api.chay_nhieu = _cache_only(api)  # không gọi API: câu chưa có trong cache coi như thiếu
    for mod in list(sys.modules.values()):
        if getattr(mod, "__name__", "").endswith("llm_call") and hasattr(mod, "chay_nhieu"):
            mod.chay_nhieu = _cache_only(mod)
    holdout.call_with_budget = lambda api, name, jobs, *_: api.chay_nhieu(name, jobs, 0)

    with (holdout.OUTPUT / "cau_hoi.csv").open(encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f))
    exclusions = {c for ids in json.loads(holdout.HOLDOUT.read_text(encoding="utf-8")).values() for c in ids}
    pairs = [(q["id"], m) for q in questions for m in q["dieu_di_kem"].split("; ") if m]
    for q in questions:
        q["nhan"] = [m for m in q["nhan"].split("; ") if m]
    candidates, missing = holdout.retrieve(questions)
    cases = local_cooc.JudgmentIndex(exclusions).cases
    tables = tuple(cooc.Bang([c[layer] for c in cases]).to_table() for layer in local_cooc.LAYERS)
    ranks = {"baseline": {k: [m for m, _ in r] for k, r in candidates.items()},
             "global": {k: rank(r, global_tables=tables) for k, r in candidates.items()}}
    for name, kinds in HOLDOUT_VARIANTS.items():
        table = law_table(kinds)
        for m in MUS:
            ranks[f"global+law_{name}_mu{m}"] = {k: rank(r, table, m, tables) for k, r in candidates.items()}
    scored = [q for q in questions if q["nhan"]]
    return {"questions": len(questions), "scored": len(scored), "companion_labels": len(pairs), "missing_llm": missing,
            "mu_from_149": mu,
            "systems": {n: local_cooc.overall(scored, r) | {"companion_R@20": cooc.recall_nhan(r.get, pairs)["R@20"],
                                                           "companion_R@50": cooc.recall_nhan(r.get, pairs)["R@50"]}
                        for n, r in ranks.items()}}


def main() -> None:
    res = {"benchmark_149": benchmark_149()}
    sysm = res["benchmark_149"]["systems"]
    for n, s in sysm.items():
        print(f"{n:32} R@20 kèm {s['companion']['R@20']:.4f} R@50 {s['companion']['R@50']:.4f} ngoài50 "
              f"{s['companion']['so_ngoai_top50']:3}  | MRR {s['overall']['MRR']:.4f} P@1 {s['overall']['P@1']:.4f} "
              f"R@20 {s['overall']['R@20']:.4f}", s.get("mu_chosen_on_half", ""), flush=True)
    mu = sysm["global+law_all"]["mu_best_full"]
    res["holdout_500"] = benchmark_holdout(mu)
    for n, s in res["holdout_500"]["systems"].items():
        print(f"holdout {n:24} MRR {s['MRR']:.4f} P@1 {s['P@1']:.4f} R@20 {s['R@20']:.4f} kèm R@20 {s['companion_R@20']:.4f}")
    print("thiếu cache LLM:", res["holdout_500"]["missing_llm"])
    (DATA / "law_metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
