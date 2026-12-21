"""Build and evaluate the judgment holdout benchmark."""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import random
import re
from collections import defaultdict

import numpy as np

from experiments.BM25.bm25_unigram import tach_am_tiet
from experiments.evaluate import GOC, doc_chunks, ma_dieu
from experiments.fusion_all import signals
from experiments.judgment_corpus import cooc, local_cooc
from experiments.query_decompose import llm_call as decompose_api, signals as decompose
from experiments.query_rewrite import llm_call as rewrite_api
from experiments.rerank_g1 import llm_call as rerank_api

OUTPUT = GOC / 'benchmark_ban_an'
HOLDOUT = cooc.OUT / 'holdout_ids.json'
QUOTAS = {'hinh_su': 300, 'dan_su': 200}
# cooc excludes procedural insertions wholesale. Here remove just the routine
# cost and court-jurisdiction citations from the gold labels.
EXCLUDED_LABELS = {f'BLTTHS - {n}' for n in (136, 268, 269, 270, 271, 272, 273, 275, 344)} | {
    f'BLTTDS - {n}' for n in (*range(26, 42), 43, *range(143, 151), 276)
}
CITATION = re.compile(r'\b(?:điều\s+\d+|BLHS|BLTTHS|BLDS|BLTTDS|bộ luật)\b', re.I)


def select():
    groups = defaultdict(list)
    for case in cooc.doc_ban_an()[0]:
        if len(case['tap']) >= 2 and 300 <= len(tach_am_tiet(case['noi_dung'] or '')) <= 1500:
            groups[case['loai']].append(case['id'])
    rng = random.Random(0)
    selected = {kind: rng.sample(sorted(groups[kind]), count) for kind, count in QUOTAS.items()}
    selection = [case_id for ids in selected.values() for case_id in ids]
    assert len(selection) == len(set(selection)) == sum(QUOTAS.values())
    HOLDOUT.write_text(json.dumps(selected, indent=2) + '\n', encoding='utf-8')
    OUTPUT.mkdir(exist_ok=True)
    print(f'Eligible judgments: { {kind: len(groups[kind]) for kind in QUOTAS} }')
    return selected


def merge():
    selected = json.loads(HOLDOUT.read_text(encoding='utf-8'))
    ids = [case_id for kind in QUOTAS for case_id in selected[kind]]
    wanted = set(ids)
    cases = {r['id']: r for r in cooc.doc_ban_an()[0] if r['id'] in wanted}
    common, _ = cooc.doc_nhan_di_kem()
    companion_articles = {article for _, article in common}
    rows = []
    for n, start in enumerate(range(0, len(ids), 50), 1):
        with (OUTPUT / f'lo_{n}.csv').open(encoding='utf-8-sig', newline='') as file:
            batch = list(csv.DictReader(file))
        expected = ids[start:start + 50]
        if sorted(r['id'] for r in batch) != sorted(expected):
            raise ValueError(f'Wrong or duplicate IDs in batch {n}')
        by_id = {r['id']: r for r in batch}
        for case_id in expected:
            row = by_id[case_id]
            question = ' '.join(row['cau_hoi'].split())
            case = cases[case_id]
            if row['loai'] != case['loai'] or not 60 <= len(tach_am_tiet(question)) <= 150 or CITATION.search(question):
                raise ValueError(f'Invalid question or category for {case_id}')
            labels = case['tap'] - EXCLUDED_LABELS
            specific_codes = {m.split(' - ')[0] for m in labels - companion_articles}
            companions = {m for m in labels & companion_articles if m.split(' - ')[0] in specific_codes}
            rows.append({'id': case_id, 'loai': case['loai'], 'cau_hoi': question,
                         'nhan': '; '.join(sorted(labels)), 'dieu_di_kem': '; '.join(sorted(companions))})
    with (OUTPUT / 'cau_hoi.csv').open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def module_constants(api, names):
    script = api.DATA.parent / '__main__.py'
    constants = {}
    for node in ast.parse(script.read_text(encoding='utf-8')).body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            bindings = zip(target.elts, node.value.elts) if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple) else [(target, node.value)]
            for name, value in bindings:
                if isinstance(name, ast.Name) and name.id in names:
                    constants[name.id] = ast.literal_eval(value)
    return constants


def call_with_budget(api, name, jobs, max_tokens, budget):
    probe = dict(list(jobs.items())[:20])
    if not api.chay_nhieu(name, probe, max_tokens):
        raise RuntimeError(f'{name}: no API results in the pilot')
    estimate = api.du_kien(name, len(jobs))
    print(f'{name}: estimate {estimate:.4f} USD, limit {budget:.2f} USD', flush=True)
    if estimate > budget:
        raise SystemExit(f'{name}: cost estimate exceeds the configured budget')
    results = api.chay_nhieu(name, jobs, max_tokens)
    missing = {key: value for key, value in jobs.items() if key not in results}
    if missing:
        results.update(api.chay_nhieu(name, missing, max_tokens))
    return results


def retrieve(questions):
    original_ids = {}
    versioned = []
    for q in questions:
        text_hash = hashlib.sha256(q['cau_hoi'].encode()).hexdigest()[:16]
        cache_id = f"{q['id']}@{text_hash}"
        original_ids[cache_id] = q['id']
        versioned.append(q | {'id': cache_id})
    questions = versioned
    rewrite = module_constants(rewrite_api, {'HE_THONG_1', 'TRAN'})
    rewritten = call_with_budget(rewrite_api, 'viet_lai', {q['id']: (rewrite['HE_THONG_1'], q['cau_hoi']) for q in questions},
                                 600, rewrite['TRAN']['viet_lai'])
    decompose_budget = module_constants(decompose_api, {'TRAN'})['TRAN']
    decomposed = call_with_budget(decompose_api, decompose.TEN, decompose.viec(questions), decompose.TOI_DA, decompose_budget)
    config = module_constants(rerank_api, {'HE_THONG', 'TRAN', 'TOI_DA', 'SO_TU', 'TEN_BO'})
    fitted = json.loads((rerank_api.DATA / 'summary.json').read_text(encoding='utf-8'))
    bonuses = fitted['sau_rerank']['chinh_lai_theo_mrr']

    features = {'tach_y': decompose.tin_hieu(questions, 'max', 0), 'kn_hyb': signals.kn_hyb(questions),
                'kn_bm': signals.kn_bm(questions), 'hyde_bm': signals.hyde_bm(questions), 'ten_bm': signals.ten_bm(questions)}
    scores = signals.nen(questions).astype(np.float64)
    for name, weight in fitted['trong_so_ung_vien'].items():
        scores += weight * features[name]
    articles = signals.dieu()
    article_text = {}
    for chunk in doc_chunks():
        article_text.setdefault(ma_dieu(chunk), [chunk['ten_dieu'], chunk['cau_dan'] or '']).append(chunk['noi_dung'])
    issues = decompose.van_de(questions)
    prompts, orders, candidates = {}, {}, {}
    for q, score in zip(questions, scores):
        key = q['id']
        indices = np.argpartition(-score, 50)[:50]
        indices = indices[np.lexsort((indices, -score[indices]))]
        ranked = [articles[j] for j in indices]
        raw = score[indices]
        candidates[key] = list(zip(ranked, ((raw - raw.min()) / (np.ptp(raw) or 1)).tolist()))
        shown = ranked[:20]
        random.Random(f'{original_ids[key]}|G1').shuffle(shown)
        lines = []
        for n, article in enumerate(shown, 1):
            code = config['TEN_BO'][article.split(' - ')[0]]
            text = ' '.join(' '.join(article_text[article]).split()[:config['SO_TU']])
            lines.append(f'[{n}] {code} - {text}')
        hints = '\n'.join(f'- {t}' + (f' ({b})' if b else '') for t, b in issues[key]) or '- (không có)'
        prompt = f"Câu hỏi: {q['cau_hoi']}\n\nCác vấn đề pháp lý đã tách:\n{hints}\n\nCác Điều luật:\n" + '\n'.join(lines)
        prompts[f'{key}#G1'], orders[key] = (config['HE_THONG'], prompt), shown

    reranked = call_with_budget(rerank_api, 'g1', prompts, config['TOI_DA'], config['TRAN'])
    for key, ordered in candidates.items():
        levels = {}
        result = reranked.get(f'{key}#G1')
        chosen = result.get('chon') if isinstance(result, dict) else None
        for row in chosen if isinstance(chosen, list) else []:
            if not isinstance(row, dict):
                continue
            n, level, reason = row.get('so'), row.get('muc'), row.get('tinh_tiet')
            if type(n) is int and 1 <= n <= len(orders[key]) and type(level) is int and level in (1, 2) and isinstance(reason, str) and reason.strip():
                article = orders[key][n - 1]
                levels[article] = max(levels.get(article, 0), level)
        combined = [(m, s + bonuses.get(f'b{levels.get(m)}', 0)) for m, s in ordered]
        candidates[key] = sorted(combined, key=lambda pair: -pair[1])
    missing = {'viết lại': len(questions) - len(rewritten), 'tách vấn đề': len(questions) - len(decomposed),
               'xếp lại G1': len(questions) - len(reranked)}
    return {original_ids[key]: rank for key, rank in candidates.items()}, missing


def evaluate():
    with (OUTPUT / 'cau_hoi.csv').open(encoding='utf-8-sig', newline='') as file:
        questions = list(csv.DictReader(file))
    exclusions = {case_id for ids in json.loads(HOLDOUT.read_text(encoding='utf-8')).values() for case_id in ids}
    assert len(questions) == len(exclusions) and {q['id'] for q in questions} == exclusions
    pairs = [(q['id'], m) for q in questions for m in q['dieu_di_kem'].split('; ') if m]
    for q in questions:
        q['nhan'] = [m for m in q['nhan'].split('; ') if m]
    candidates, missing = retrieve(questions)
    index = local_cooc.JudgmentIndex(exclusions)
    tables = tuple(cooc.Bang([case[layer] for case in index.cases]).to_table() for layer in local_cooc.LAYERS)
    previous = json.loads((cooc.OUT / 'local_metrics.json').read_text(encoding='utf-8'))
    method = previous['best_method']
    options = previous['systems'][method]['best_on_full_companion_set']
    k, beta = options['k'], options['beta']
    scores = index.score([q['cau_hoi'] for q in questions]) if beta else [None] * len(questions)
    rankings = {name: {} for name in ('Máy tìm', 'Toàn cục', 'Cục bộ')}
    for q, score in zip(questions, scores):
        key = q['id']
        anchors = [m for m, _ in candidates[key][:10]]
        rankings['Máy tìm'][key] = [m for m, _ in candidates[key]]
        rankings['Toàn cục'][key] = local_cooc.ranking(candidates[key], global_tables=tables)
        if beta:
            nearby, _ = index.neighbors(score, anchors, k, method)
            rankings['Cục bộ'][key] = local_cooc.ranking(candidates[key], index.tables(nearby, anchors), beta, tables)
        else:
            rankings['Cục bộ'][key] = rankings['Toàn cục'][key]
    scored = [q for q in questions if q['nhan']]
    lines = ['# Benchmark từ bản án', '', f'Đã viết {len(questions)} câu. Chấm {len(scored)} câu còn nhãn và {len(pairs)} nhãn Điều đi kèm.',
             'Câu hỏi được viết bởi các agent trong phiên theo từng đợt, tối đa 3 agent đồng thời. Phiên không có Sonnet.',
             f'Đã loại {len(exclusions)} bản án holdout khỏi hai bảng tra. Cấu hình cục bộ {method}, k={k}, β={beta}.',
             'Dùng nhóm Điều chung quan sát được trong benchmark gốc khi cùng câu có Điều riêng thuộc cùng bộ luật.',
             'Số câu thiếu phản hồi API theo bước gồm ' + ', '.join(f'{name} {count}' for name, count in missing.items()) + '.', '',
             '| Hệ | MRR | P@1 | R@20 | R@20 Điều đi kèm |', '|---|---:|---:|---:|---:|']
    companion_recall = {}
    for name, ranking in rankings.items():
        metrics = local_cooc.overall(scored, ranking)
        if pairs:
            companion_recall[name] = cooc.recall_nhan(ranking.get, pairs)['R@20']
        recall = companion_recall.get(name, 'chưa đo')
        lines.append(f"| {name} | {metrics['MRR']:.4f} | {metrics['P@1']:.4f} | {metrics['R@20']:.4f} | {recall} |")
    if companion_recall:
        delta = companion_recall['Cục bộ'] - companion_recall['Toàn cục']
        lines.extend(['', f'Chênh R@20 Điều đi kèm của bảng cục bộ so với toàn cục là {delta:+.4f}.'])
    (OUTPUT / 'bao_cao.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=('select', 'merge', 'evaluate'))
    {'select': select, 'merge': merge, 'evaluate': evaluate}[parser.parse_args().stage]()


if __name__ == '__main__':
    main()
