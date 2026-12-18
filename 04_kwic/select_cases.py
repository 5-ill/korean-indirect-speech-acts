"""Apply the first-pass review to local KWIC hits. Never publish the output."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
import re
from search import matches


def rank(row):
    act = row['ps'][0] in {'동행·공동 행동','물건·행동 요청','조언·제안','제안·권유'}
    cue = row['rs'][0] in {'시점 변경','사양 관용 표현','연기와 조건','제약과 이유','곤란 표현'}
    tie = f"{row['dialogue']}:{row['target'][0]}".encode()
    return -row['score'] - 4*act - 3*cue, hashlib.sha256(tie).digest()


def normalize(turn):
    return re.sub('[^0-9a-z가-힣]+', '', turn[3].lower())


def position(row):
    return row['dialogue'], row['target'][0]


def select(hits, reviews, size=200):
    excluded = {position(hits[k]) for k,v in reviews.items() if v == 'C'}
    keys = [k for label in ('P','B') for k,v in reviews.items() if v == label]
    keys.extend(sorted((k for k in hits if k not in reviews), key=lambda k:rank(hits[k])))
    rows, seen, texts, dialogs = [], set(), set(), set()
    for k in keys:
        row = hits[k]
        pos = position(row)
        dup = normalize(row['previous']), normalize(row['target'])
        if pos in excluded or pos in seen or dup in texts:
            continue
        if k not in reviews and row['dialogue'] in dialogs:
            continue
        if row['previous'][1] != row['target'][0] or row['previous'][2] == row['target'][2]:
            raise ValueError('Expected consecutive turns by different speakers')
        rows.append(dict(id=f'N{len(rows)+1:03}', stage=reviews.get(k,'U'),
                         dialogue=row['dialogue'], year=row['year'], key=k,
                         previous=row['previous'][3], text=row['target'][3]))
        seen.add(pos)
        texts.add(dup)
        dialogs.add(pos[0])
        if len(rows) == size:
            return rows
    raise ValueError('Insufficient candidates for requested sample')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('search_folder','review_tsv','output'):
        p.add_argument(name,type=Path)
    args = p.parse_args()
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        p.error('Output must be a new private file outside the repository')
    hits = matches(args.search_folder)
    reviews = {}
    for line in args.review_tsv.read_text(encoding='utf-8-sig').splitlines():
        key, label, *_ = line.split('\t')
        if key in reviews or key not in hits or label not in ('P','B','C'):
            p.error('Check candidate IDs and first-pass labels')
        reviews[key] = label
    selected = select(hits, reviews)
    with args.output.open('x',encoding='utf-8') as f:
        json.dump(selected, f, ensure_ascii=False)
    print('Selected:', len(selected), dict(Counter(x['stage'] for x in selected)))


if __name__ == '__main__':
    main()
