"""So kho bản án cũ (3.439 dòng judgments.jsonl) với kho mới: bảng tra toàn cục, cục bộ A, cục bộ B.

149 câu: dựng lại bảng toàn cục (tham số chot giữ nguyên) rồi chạy local_cooc.evaluate (chọn k, β đo chéo hai nửa).
500 câu holdout: bảng bỏ 500 bản án holdout; A, B dùng k, β tốt nhất trên 149 câu của từng kho; ứng viên chỉ đọc cache
LLM, không gọi API. Kết quả cũ của 149 câu nằm ở data/kho_3439/local_metrics.json. Ghi data/corpus_compare.json.
"""
from __future__ import annotations

import csv
import json

from experiments.judgment_corpus import cooc, holdout, local_cooc
from experiments.law_graph.evaluate import _cache_only

OLD = cooc.OUT / "kho_3439"
OLD_LINES = 3439


def holdout_eval(cases_all: list[dict], options: dict) -> dict:
    with (holdout.OUTPUT / "cau_hoi.csv").open(encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f))
    exclusions = {c for ids in json.loads(holdout.HOLDOUT.read_text(encoding="utf-8")).values() for c in ids}
    pairs = [(q["id"], m) for q in questions for m in q["dieu_di_kem"].split("; ") if m]
    for q in questions:
        q["nhan"] = [m for m in q["nhan"].split("; ") if m]
    candidates, missing = holdout.retrieve(questions)
    index = local_cooc.JudgmentIndex(exclusions, cases=cases_all)
    tables = tuple(cooc.Bang([c[layer] for c in index.cases]).to_table() for layer in local_cooc.LAYERS)
    scores = index.score([q["cau_hoi"] for q in questions])
    ranks = {"baseline": {}, "global": {}, "A": {}, "B": {}}
    for q, score in zip(questions, scores):
        key, anchors = q["id"], [m for m, _ in candidates[q["id"]][:10]]
        ranks["baseline"][key] = [m for m, _ in candidates[key]]
        ranks["global"][key] = local_cooc.ranking(candidates[key], global_tables=tables)
        for method in ("A", "B"):
            k, beta = options[method]["k"], options[method]["beta"]
            nearby, _ = index.neighbors(score, anchors, k, method)
            ranks[method][key] = local_cooc.ranking(candidates[key], index.tables(nearby, anchors), beta, tables)
    scored = [q for q in questions if q["nhan"]]
    return {"judgments_in_index": len(index.cases), "missing_llm": missing, "options": options,
            "systems": {n: local_cooc.overall(scored, r) | {f"companion_{m}": cooc.recall_nhan(r.get, pairs)[m]
                                                           for m in ("R@10", "R@20", "R@50")}
                        for n, r in ranks.items()}}


def main() -> None:
    for api in (holdout.rewrite_api, holdout.decompose_api, holdout.rerank_api):
        api.chay_nhieu = _cache_only(api)
    holdout.call_with_budget = lambda api, name, jobs, *_: api.chay_nhieu(name, jobs, 0)

    corpus, _ = cooc.doc_ban_an()
    old_ids = {json.loads(l)["id"] for i, l in enumerate((cooc.OUT / "judgments.jsonl").open(encoding="utf-8"))
               if i < OLD_LINES}
    old_corpus = [r for r in corpus if r["id"] in old_ids]
    print(f"kho cũ {len(old_corpus)}, kho mới {len(corpus)}", flush=True)

    cooc.xay_bang()
    local_cooc.evaluate(local_cooc.JudgmentIndex())
    new149 = json.loads((cooc.OUT / "local_metrics.json").read_text(encoding="utf-8"))
    old149 = json.loads((OLD / "local_metrics.json").read_text(encoding="utf-8"))

    def best(m):
        return {x: m["systems"][x]["best_on_full_companion_set"] for x in ("A", "B")}

    result = {"corpus": {"old": len(old_corpus), "new": len(corpus)}, "benchmark_149": {}, "holdout_500": {}}
    for name, m in (("old", old149), ("new", new149)):
        result["benchmark_149"][name] = {s: {"companion": v["companion"], "overall": v["overall"],
                                             **({"chosen_on_half": v["chosen_on_half"]} if "chosen_on_half" in v else {})}
                                         for s, v in m["systems"].items()}
    result["holdout_500"]["old"] = holdout_eval(old_corpus, best(old149))
    result["holdout_500"]["new"] = holdout_eval(corpus, best(new149))
    (cooc.OUT / "corpus_compare.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    for bench in ("benchmark_149", "holdout_500"):
        for name in ("old", "new"):
            systems = result[bench][name] if bench == "benchmark_149" else result[bench][name]["systems"]
            for s, v in systems.items():
                r20 = v["companion"]["R@20"] if bench == "benchmark_149" else v["companion_R@20"]
                print(f"{bench:13} {name:3} {s:8} R@20 kèm {r20:.4f}")


if __name__ == "__main__":
    main()
