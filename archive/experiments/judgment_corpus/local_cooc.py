"""Retrieve similar judgments and build per-query article associations."""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from experiments.BM25.combm25 import ComBM25
from experiments.evaluate import doc_cau_hoi
from experiments.fusion_all.signals import ALPHA, LAM, MODEL, _bm25
from experiments.judgment_corpus import apply, cooc
from experiments.level4_embedding.embedding import ma_hoa
from experiments.level5_hybrid.hybrid import ket_hop

DATA = Path(__file__).parent / 'data'
LAYERS = ('tap', 'tap_nhan_dinh')
NEIGHBOR_COUNTS = (30, 50, 100, 200)
BETAS = (0, .25, .5, .75, 1)


class JudgmentIndex:
    """Index only case narratives. Citations are used for filtering and tables."""

    def __init__(self, excluded_ids=(), *, cases=None):
        excluded = set(excluded_ids)
        source = cooc.doc_ban_an()[0] if cases is None else cases
        self.cases = [r for r in source if r['id'] not in excluded]
        if not self.cases:
            raise ValueError('No judgments in the index')
        known_articles = set(cooc.ten)
        self.background = tuple(Counter(m for r in self.cases for m in r[layer] & known_articles) for layer in LAYERS)
        self.postings = defaultdict(list)
        for i, case in enumerate(self.cases):
            for article in case['tap']:
                self.postings[article].append(i)
        self.indexed = np.array([i for i, r in enumerate(self.cases) if (r['noi_dung'] or '').strip()])
        if not len(self.indexed):
            raise ValueError('No case narratives in the index')
        self.texts = [self.cases[i]['noi_dung'] for i in self.indexed]
        self.bm25 = None
        self.vectors = None

    def embed(self):
        if self.vectors is None:
            self.vectors = np.concatenate([
                ma_hoa(MODEL, self.texts[i:i + 128], 'judgments') for i in range(0, len(self.texts), 128)
            ])

    def score(self, questions: list[str]) -> np.ndarray:
        """Return raw BM25 and cosine rows for hybrid scoring within a candidate pool."""
        scores = np.full((len(questions), 2, len(self.cases)), -np.inf)
        if not questions:
            return scores
        self.embed()
        query_vectors = ma_hoa(MODEL, questions, 'thuc_te')
        if self.bm25 is None:
            self.bm25 = ComBM25(self.texts, lam=LAM)
        scores[:, 0, self.indexed] = _bm25(self.bm25, questions)
        scores[:, 1, self.indexed] = query_vectors @ self.vectors.T
        return scores

    def neighbors(self, scores: np.ndarray, anchors: list[str], k: int, method: str) -> tuple[list[dict], int]:
        if method == 'A':
            indices = self.indexed
            eligible, priority = len(indices), set()
        elif method == 'B':
            candidates = {i for article in anchors[:10] for i in self.postings.get(article, ())}
            priority = {i for article in anchors[:3] for i in self.postings.get(article, ())}
            eligible = len(candidates)
            indices = [i for i in candidates if np.isfinite(scores[0, i])]
        else:
            raise ValueError(f'Unknown experiments method: {method}')
        if not len(indices):
            return [], eligible
        bm25, cosine = scores[:, indices]
        hybrid = ket_hop(bm25, cosine, ALPHA)
        ranked = sorted(zip(indices, hybrid), key=lambda row: (row[0] not in priority, -row[1], row[0]))
        return [self.cases[i] for i, _ in ranked[:k]], eligible

    def tables(self, cases: list[dict], anchors: list[str] | None = None) -> tuple[dict, dict]:
        """Return decision and reasoning tables with support >= 2 and corpus-relative lift."""
        tables = []
        for layer, background in zip(LAYERS, self.background):
            keys = set(anchors) if anchors is not None else background.keys()
            support = defaultdict(Counter)
            counts = Counter()
            for case in cases:
                articles = case[layer] & background.keys()
                for anchor in keys & articles:
                    counts[anchor] += 1
                    support[anchor].update(articles - {anchor})
            tables.append({u: {v: [n, n / counts[u], n / counts[u] * len(self.cases) / background[v]]
                               for v, n in sorted(targets.items()) if n >= 2}
                           for u, targets in sorted(support.items())})
        return tuple(tables)

    def search(self, question: str, anchors: list[str], k: int, method: str):
        """Return similar cases and the matching association tables."""
        cases, _ = self.neighbors(self.score([question])[0], anchors, k, method)
        return cases, self.tables(cases, anchors)


def ranking(candidates, local_tables=None, beta=0, global_tables=None):
    return [row['ma'] for row in apply.ap_dung(candidates, k=50, local_tables=local_tables,
                                               beta=beta, global_tables=global_tables)]


def overall(questions, rankings):
    scores = [cooc.cham_cau(rankings[q['id']], q['nhan']) for q in questions]
    return dict(zip(cooc.TEN_COT, np.round(np.mean(scores, axis=0), 4).tolist()))


def compare_corpus_halves():
    """Measure pure A on the full corpus and three independent half samples."""
    candidates = json.loads((DATA / 'baseline_rank.json').read_text(encoding='utf-8'))
    pairs = list(cooc.doc_nhan_di_kem()[0])
    question_ids = {i for i, _ in pairs}
    questions = [q for q in doc_cau_hoi('thuc_te', set(cooc.ten)) if q['id'] in question_ids]
    counts = (30, 100)
    corpus, _ = cooc.doc_ban_an()

    def measure(cases):
        index = JudgmentIndex(cases=cases)
        ranks = {k: {} for k in counts}
        scores = index.score([q['cau_hoi'] for q in questions])
        for q, row in zip(questions, scores):
            key = q['id']
            anchors = [article for article, _ in candidates[key][:10]]
            nearby, _ = index.neighbors(row, anchors, max(counts), 'A')
            for k in counts:
                ranks[k][key] = ranking(candidates[key], index.tables(nearby[:k], anchors), beta=1)
        hits = {k: sum(article in ranks[k][key][:20] for key, article in pairs) for k in counts}
        return {'judgments': len(cases), 'narratives': len(index.texts), 'hits': hits,
                'recall': {k: n / len(pairs) for k, n in hits.items()}}

    full = measure(corpus)
    print(f'Full corpus: {full}', flush=True)
    halves = []
    for seed in (0, 1, 2):
        positions = sorted(random.Random(seed).sample(range(len(corpus)), len(corpus) // 2))
        half = {'seed': seed} | measure([corpus[i] for i in positions])
        halves.append(half)
        print(f'Half corpus: {half}', flush=True)
    mean = {k: sum(run['hits'][k] for run in halves) / (len(halves) * len(pairs)) for k in counts}
    delta = {k: full['recall'][k] - mean[k] for k in counts}
    result = {'questions': len(questions), 'labels': len(pairs), 'full': full, 'halves': halves,
              'half_mean': mean, 'delta': delta, 'passes': any(value >= .01 for value in delta.values())}
    (DATA / 'corpus_size_check.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def evaluate(index):
    candidates = json.loads((DATA / 'baseline_rank.json').read_text(encoding='utf-8'))
    questions = {q['id']: q for q in doc_cau_hoi('thuc_te', set(cooc.ten))}
    assert questions.keys() == candidates.keys()
    common, _ = cooc.doc_nhan_di_kem()
    ids = sorted({i for i, _ in common})
    random.Random(0).shuffle(ids)
    halves = [ids[:len(ids) // 2], ids[len(ids) // 2:]]
    pairs = [[pair for pair in common if pair[0] in half] for half in halves]
    baseline = {i: [m for m, _ in r] for i, r in candidates.items()}
    global_rank = {i: ranking(r) for i, r in candidates.items()}
    configs = [(k, beta) for beta in BETAS for k in NEIGHBOR_COUNTS]

    results = {'judgments': len(index.cases), 'indexed_narratives': len(index.texts),
               'questions': len(questions), 'companion_questions': len(ids), 'companion_labels': len(common),
               'fold_sizes': [len(half) for half in halves],
               'retrieval_parameters': {'model': MODEL, 'lambda': LAM, 'alpha': ALPHA},
               'global_parameters': apply.tham_so(), 'systems': {}, 'targets': {}, 'suspended_sentence': {}}
    for name, ranks in (('baseline', baseline), ('global', global_rank)):
        results['systems'][name] = {'companion': cooc.recall_nhan(ranks.get, common),
                                    'overall': overall(questions.values(), ranks)}

    anchors = {i: baseline[i][:10] for i in questions}
    rows = dict(zip(questions, index.score([q['cau_hoi'] for q in questions.values()])))
    for method in ('A', 'B'):
        grid = {config: {} for config in configs}
        eligible = []
        for i in ids:
            cases, count = index.neighbors(rows[i], anchors[i], max(NEIGHBOR_COUNTS), method)
            eligible.append(count)
            for k in NEIGHBOR_COUNTS:
                tables = index.tables(cases[:k], anchors[i])
                for beta in BETAS:
                    grid[k, beta][i] = ranking(candidates[i], tables, beta) if beta else global_rank[i]

        metrics = {config: [cooc.recall_nhan(ranks.get, half) for half in pairs] for config, ranks in grid.items()}
        chosen = [max(configs, key=lambda c: (metrics[c][h]['R@20'], metrics[c][h]['R@50'])) for h in (0, 1)]
        for k, beta in chosen:
            ranks = grid[k, beta]
            for i in questions.keys() - ranks.keys():
                if beta:
                    cases, _ = index.neighbors(rows[i], anchors[i], k, method)
                    ranks[i] = ranking(candidates[i], index.tables(cases, anchors[i]), beta)
                else:
                    ranks[i] = global_rank[i]

        cross = {i: grid[chosen[1 - h]][i] for h, half in enumerate(halves) for i in half}
        summary = [cooc.cham_cau(cross[i], q['nhan']) if i in cross else
                   np.mean([cooc.cham_cau(grid[c][i], q['nhan']) for c in chosen], axis=0)
                   for i, q in questions.items()]
        best = max(configs, key=lambda c: tuple(cooc.recall_nhan(grid[c].get, common)[m] for m in ('R@20', 'R@50')))
        results['systems'][method] = {
            'companion': cooc.recall_nhan(cross.get, common),
            'overall': dict(zip(cooc.TEN_COT, np.round(np.mean(summary, axis=0), 4).tolist())),
            'eligible_mean': round(float(np.mean(eligible)), 2),
            'chosen_on_half': [{'k': k, 'beta': beta} for k, beta in chosen],
            'best_on_full_companion_set': dict(zip(('k', 'beta'), best)),
            'grid': [{'k': k, 'beta': beta, 'halves': metrics[k, beta],
                      'full': cooc.recall_nhan(grid[k, beta].get, common)} for k, beta in configs],
        }
        results['targets'][method] = {m: {
            'labels': sum(article == m for _, article in common),
            'gained': [i for i, article in common if article == m and m in cross[i][:20] and m not in global_rank[i][:20]],
            'lost': [i for i, article in common if article == m and m in global_rank[i][:20] and m not in cross[i][:20]],
        } for m in cooc.MUC_TIEU}

    best_method = max(('A', 'B'), key=lambda m: tuple(results['systems'][m]['companion'][key] for key in ('R@20', 'R@50')))
    results['best_method'] = best_method
    k = results['systems'][best_method]['best_on_full_companion_set']['k']
    example_ids = sorted((i for i in questions if i.startswith('VM-') and 'BLHS - 65' in anchors[i]),
                         key=lambda i: (anchors[i].index('BLHS - 65'), i))[:3]
    results['suspended_sentence'] = {'global': suspended_sentence_rate(index.cases), 'examples': {}}
    for i in example_ids:
        results['suspended_sentence']['examples'][i] = {
            m: suspended_sentence_rate(index.neighbors(rows[i], anchors[i], k, m)[0]) for m in ('A', 'B')}
    (DATA / 'local_metrics.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    write_report(results)


def suspended_sentence_rate(cases):
    suspended = sum('BLHS - 65' in r['tap'] for r in cases)
    disturbance = sum('BLHS - 318' in r['tap'] for r in cases)
    joint = sum({'BLHS - 65', 'BLHS - 318'} <= r['tap'] for r in cases)
    return {'joint': joint, 'article_65': suspended, 'article_318': disturbance,
            'rate': joint / suspended if suspended else None,
            'reverse_rate': joint / disturbance if disturbance else None}


def write_report(results):
    systems = results['systems']
    global_recall = systems['global']['companion']['R@20']
    lines = ['# Bảng tra cục bộ', '',
             f"Kho dùng {results['judgments']} bản án, {results['indexed_narratives']} bản có nội dung. "
             f"Tập đo có {results['questions']} câu, trong đó {results['companion_questions']} câu có "
             f"{results['companion_labels']} nhãn Điều đi kèm.",
             f"Hai nửa đo chéo có {results['fold_sizes'][0]} và {results['fold_sizes'][1]} câu. "
             "Bảng toàn cục dùng cấu hình `chot` đang lưu với β=0. "
             "Điểm BM25 và cosine được chuẩn hóa trên tập ứng viên của từng cách.", '',
             '| Hệ | R@20 Điều đi kèm | Chênh so với toàn cục | MRR | P@1 |',
             '|---|---:|---:|---:|---:|']
    for name, system in systems.items():
        recall = system['companion']['R@20']
        overall = system['overall']
        lines.append(f"| {name} | {recall:.4f} | {recall - global_recall:+.4f} | {overall['MRR']:.4f} | {overall['P@1']:.4f} |")
    lines.append('')
    for name in ('A', 'B'):
        system = systems[name]
        selected = ', '.join(f"k={c['k']}, β={c['beta']:g}" for c in system['chosen_on_half'])
        best = system['best_on_full_companion_set']
        lines.append(f"- {name} chọn lần lượt {selected} trên hai nửa. Dò toàn tập chọn k={best['k']}, β={best['beta']:g}.")
    lines.append(f"- B còn trung bình {systems['B']['eligible_mean']:.2f} bản án sau lọc neo.")
    name = results['best_method']
    gain = systems[name]['companion']['R@20'] - global_recall
    decision = 'Đủ điều kiện tải thêm để đo tiếp.' if gain > 0 else 'Chưa có cải thiện để tải thêm.'
    lines.extend([f'- Phương án tốt nhất theo đo chéo là {name}. {decision}', '',
                  '| Điều mục tiêu | Số nhãn | A thêm / rơi | B thêm / rơi |', '|---|---:|---|---|'])
    for article in cooc.MUC_TIEU:
        a, b = (results['targets'][method][article] for method in ('A', 'B'))
        lines.append(f"| {article} | {a['labels']} | {' '.join(a['gained']) or '0'} / {' '.join(a['lost']) or '0'} | "
                     f"{' '.join(b['gained']) or '0'} / {' '.join(b['lost']) or '0'} |")
    suspended = results['suspended_sentence']
    lines.extend(['', 'Tỷ lệ Điều 318 trong các bản án có Điều 65.'])
    rates = [('Toàn cục', suspended['global'])] + [(f'{i} {m}', v) for i, pair in suspended['examples'].items() for m, v in pair.items()]
    for label, rate in rates:
        value = f"{rate['rate']:.1%}" if rate['rate'] is not None else 'chưa đo'
        lines.append(f"- {label} có {rate['joint']}/{rate['article_65']} ({value}).")
    reverse = suspended['global']['reverse_rate']
    if reverse is not None:
        lines.append(f"- Chiều ngược lại trên toàn kho, tỷ lệ Điều 65 trong các bản án có Điều 318 là {reverse:.1%}.")
    (DATA / 'local_report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--embed-only', action='store_true')
    mode.add_argument('--compare-halves', action='store_true')
    args = parser.parse_args()
    if args.compare_halves:
        compare_corpus_halves()
        return
    index = JudgmentIndex()
    print(f'{len(index.cases)} judgments, {len(index.texts)} indexed narratives', flush=True)
    index.embed()
    if not args.embed_only:
        evaluate(index)


if __name__ == '__main__':
    main()
