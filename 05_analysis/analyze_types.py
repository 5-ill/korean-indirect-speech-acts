"""Recompute the two aggregate expression tables with local, licensed materials."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import re
import unicodedata

HERE = Path(__file__).resolve().parent
POS, NEG, DIRECT = '간접 거절', '거절 아님', '직접 거절'


def normalized(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())


def ngrams(text):
    result = set()
    for sentence in re.split(r'[.?!…]+', normalized(text).lower()):
        tokens = re.findall(r'[가-힣a-z]+|[0-9]+', sentence)
        for n in (2,3):
            result.update((n,' '.join(tokens[i:i+n])) for i in range(len(tokens)-n+1))
    return result


def matching_cues(text):
    patterns = {
        'F02': (r'잘\s+(?:모르[가-힣]*|몰라[가-힣]*)', '‘잘’이 앞선 모름 표현'),
        'F09': (r'기억(?:이|은|도)?\s*(?:잘\s+)?(?:안\s*나[가-힣]*|나지\s*않[가-힣]*)', '기억을 떠올리기 어렵다는 표면형'),
        'F11': (r'생각(?:이|은|도)?\s*(?:잘\s+)?(?:안\s*나[가-힣]*|나지\s*않[가-힣]*)', '방법·이름 등이 떠오르지 않는다는 표면형'),
        'F04': (r'좀\s+(?:힘들[가-힣]*|어렵[가-힣]*|어려[가-힣]*|부담[가-힣]*)', '완화 부사 ‘좀’과 곤란 표현의 결합'),
        'F03': (r'(?<![가-힣])(?:나중에|다음에)(?![가-힣])', '시점을 나타내는 표현'),
        'F07': (r'(?:시간|기회)(?:이|가|은)?\s*(?:되면|나면|될\s*때|날\s*때)', '시간과 기회에 관한 조건 구문'),
        'F06': (r'(?<![가-힣])(?:말고|대신에?|차라리)(?![가-힣])', '대체나 선호를 연결하는 표현'),
        'F05': (r'별로\s+(?:안[가-힣]*|좋아[가-힣]*\s*않[가-힣]*|관심[가-힣]*\s*없[가-힣]*|[가-힣]*지\s*않[가-힣]*)', '‘별로’와 부정 서술의 결합'),
        'F10': (r'(?:기는|긴)\s+한데', '부분 동의나 양보 뒤 후속 내용을 이어 주는 구문'),
        'F01': (r'(?<![가-힣])(?:것|거)\s+같[가-힣]*', '추정 표현의 표면형'),
        'F08': (r'(?<![가-힣])수(?:가|는|도)?\s+없[가-힣]*', '가능성이나 능력의 부정'),
    }
    return {key for key,(pattern,_) in patterns.items() if re.search(pattern,text)}


def read_table(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.reader(stream))


def summarize(cases):
    labels = read_table(HERE.parent/'04_kwic'/'KWIC_연구자판정_200건.csv')[1:]
    by_id = {r[0]:r for r in labels}
    if len(cases) != len(labels) or {r['id'] for r in cases} != set(by_id):
        raise ValueError('Case identifiers must match the coding table')
    totals = Counter(row[4] for row in labels)
    strategies = [r[0] for r in read_table(HERE/'간접거절_유형별분류.csv')[1:]]
    grams, families = defaultdict(set), defaultdict(set)
    dialogues = {}
    for row in cases:
        key = row['id']
        label = by_id[key]
        if str(row['year']) != label[1] or {'P':'후보','B':'경계','U':'추가'}[row['stage']] != label[2]:
            raise ValueError('Selection order changed')
        dialogues[key] = row['dialogue']
        for gram in ngrams(row['text']):
            grams[gram].add(key)
        for family in matching_cues(normalized(row['text'])):
            families[family].add(key)

    def count(ids):
        n = Counter(by_id[key][4] for key in ids)
        pos_ids = [key for key in ids if by_id[key][4] == POS]
        n_dialogues = len({dialogues[key] for key in pos_ids})
        types = Counter(by_id[key][5] for key in pos_ids)
        return [n[POS], f'{100*n[POS]/totals[POS]:.1f}', n[NEG], f'{100*n[NEG]/totals[NEG]:.1f}',
                n[DIRECT], n_dialogues, *[types[s] for s in strategies]]

    rows = [(k,count(v)) for k,v in grams.items() if len(v) >= 2]
    rows = sorted((x for x in rows if x[1][5] >= 2),
                  key=lambda x:(x[0][0], -x[1][0], -x[1][2], x[0][1]))
    numbered = [[f'G{i:03}',str(k[0]),*map(str,v)] for i,(k,v) in enumerate(rows,1)]
    counts = {k:list(map(str,count(ids))) for k,ids in families.items()}
    return numbered, counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('selected',type=Path)
    a = p.parse_args()
    cases = json.loads(a.selected.read_text(encoding='utf-8-sig'))
    grams, families = summarize(cases)
    expected = read_table(HERE/'N-gram_분석결과.csv')[1:]
    ref = {r[0]:r[2:] for r in read_table(HERE/'표현별_출현비율.csv')[1:]}
    if grams != expected or families != ref:
        raise SystemExit('Counts differ. Verify source version, candidate order and manual labels.')
    print(f'확인 완료 | N-gram {len(grams)}개 | 표현 묶음 {len(families)}개')


if __name__ == '__main__':
    main()
