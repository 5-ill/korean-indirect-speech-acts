"""Recompute aggregate metrics from private, final human labels and v3 logs."""
import argparse
from collections import Counter
import json
from pathlib import Path

POS, NEG, HOLD = '간접 거절', '거절 아님', '판정 보류'
MODELS = ('gpt', 'claude')

def key(row):
    return row['year'], row['dialogue_id'], row['target']

def divide(a, b):
    return a / b if b else None

def metrics(rows, model):
    pairs = [(r['label'], r[model + '_label']) for r in rows]
    tp = pairs.count((POS, POS))
    tn = pairs.count((NEG, NEG))
    fp = sum(a == NEG and b not in (NEG, HOLD) for a, b in pairs)
    fn_explicit = sum(a == POS and b not in (POS, HOLD) for a, b in pairs)
    abstain = sum(b == HOLD for a, b in pairs)
    missed_positive = sum(a == POS and b == HOLD for a, b in pairs)
    return dict(n=len(rows), tp=tp, tn=tn, fp=fp, fn_explicit=fn_explicit, abstain=abstain,
                accuracy=divide(tp + tn, len(rows)), precision=divide(tp, tp + pairs.count((NEG, POS))),
                recall=divide(tp, tp + fn_explicit + missed_positive),
                f1=divide(2*tp, 2*tp + pairs.count((NEG, POS)) + fn_explicit + missed_positive))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('final_review', type=Path, help='Private final human-review JSON (records array)')
    parser.add_argument('run', type=Path, help='Private v3 run folder')
    parser.add_argument('output', type=Path, help='Private analysis folder shared with analyze_corpus.py')
    args = parser.parse_args()
    obj = json.loads(args.final_review.read_text(encoding='utf-8-sig'))
    rows = obj if isinstance(obj, list) else obj['records']
    if not rows or len(rows) != len({key(r) for r in rows}) or any(r['label'] not in (POS, NEG) for r in rows):
        raise ValueError('Expected unique final records with indirect-refusal or non-refusal labels')
    for model in MODELS:
        with (args.run / model / 'attempts.jsonl').open(encoding='utf-8') as stream:
            predictions = {key(r): r['prediction']['label'] for r in map(json.loads, (line for line in stream if line.strip()))}
        for row in rows:
            row[model + '_label'] = predictions[key(row)]
    def overview(subset):
        return dict(total=len(subset), labels=dict(Counter(r['label'] for r in subset)),
                    metrics={m: metrics(subset, m) for m in MODELS})
    result = dict(overview=overview(rows), by_year={str(y): overview([r for r in rows if r['year'] == y])
                                                  for y in sorted({r['year'] for r in rows})},
                  evidence_ratings={m: dict(Counter(r.get('evidence_reviews', {}).get(m + '_1', '미평가') for r in rows))
                                    for m in MODELS})
    args.output.mkdir(parents=True, exist_ok=True)
    for name, value in [('통계요약.json', result), ('400건_개별판정.json', rows)]:
        with (args.output / name).open('x', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
