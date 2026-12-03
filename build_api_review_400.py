"""Make a private v3 review manifest; no rendered transcript is written."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import random
import re
import argparse

ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'output/refusal-api-v3-turns'
SEED = 20261120

def key(r):
    return r['year'], r['dialogue_id'], r['target']

def build(run=RUN, review_total=400):
    RUN = Path(run).resolve()
    sample = json.loads((RUN / 'sample.json').read_text(encoding='utf-8'))
    expected = {(r['year'], r['dialogue_id'], n) for r in sample['selections'] for n in r['targets']}
    turn_study = bool(sample.get('unit'))
    logs = {}
    for m in ('gpt', 'claude'):
        entries = [json.loads(s) for s in (RUN / m / 'attempts.jsonl').read_text(encoding='utf-8').splitlines() if s.strip()]
        logs[m] = {key(r): r for r in entries}
        assert len(entries) == len(logs[m]) == len(expected), 'Both models must finish every sampled target'
        assert all(r['status'] == 'valid' for r in entries)
    assert set(logs['gpt']) == set(logs['claude']) == expected
    groups = {1: [], 2: [], 3: []}
    for k in sorted(expected):
        a, b = (logs[m][k]['label'] for m in ('gpt', 'claude'))
        if a == b == '간접 거절':
            groups[1].append(k)
        elif (a == '간접 거절') != (b == '간접 거절'):
            groups[2].append(k)
        elif a == b == '거절 아님':
            groups[3].append(k)
    population = groups[3]
    needed = review_total - len(groups[1]) - len(groups[2])
    if not 0 <= needed <= len(population):
        raise ValueError('Review size cannot include all indirect-refusal candidates plus the required negative sample')
    groups[3] = sorted(random.Random(SEED).sample(population, needed))
    rows = []
    for group, keys in groups.items():
        for k in keys:
            row = dict(zip(('year', 'dialogue_id', 'target'), k))
            if turn_study:
                g, c = logs['gpt'][k], logs['claude'][k]
                assert g['target_ids'] == c['target_ids'] and g['target_end'] == c['target_end']
                assert g['input_sha256'] == c['input_sha256']
                row.update(target_end=g['target_end'], target_ids=g['target_ids'], original_targets=g['original_targets'])
            row.update(group=group, review_number=len(rows)+1)
            rows.append(row)
    assert len(rows) == len({key(r) for r in rows}) == review_total
    manifest = {
        'version': 1, 'seed': SEED, 'total': review_total,
        'sampling': 'random.Random(seed).sample, without replacement; population sorted by (year, dialogue_id, target); selected rows sorted within group',
        'population_total': len(expected), 'group3_population': len(population),
        'group_counts': dict(Counter(r['group'] for r in rows)),
        'source_sha256': {m: hashlib.sha256((RUN/m/'attempts.jsonl').read_bytes()).hexdigest() for m in logs},
        'records': [{k: v for k, v in r.items() if k not in ('gpt', 'claude')} for r in rows],
    }

    with (RUN / 'review_400_manifest.json').open('x', encoding='utf-8') as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(f'Review manifest: {review_total} cases; group counts: {manifest["group_counts"]}')
    return manifest

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--review-total', type=int, default=400)
    args = parser.parse_args()
    build(args.run, args.review_total)
