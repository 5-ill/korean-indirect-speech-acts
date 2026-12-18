"""Offline consistency checks. No transcripts, third-party packages or API calls."""
import csv
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
EV, KW, AN = (ROOT / s for s in ('03_evaluation','04_kwic','05_analysis'))
sys.path.insert(0, str(EV))
from recalculate_review import metrics

POS, NEG, HOLD = '간접 거절', '거절 아님', '판정 보류'


def check(ok, name):
    if not ok:
        raise ValueError('검증 실패 | ' + name)


def read(path, count):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    check(len(rows) == count and all(None not in r and None not in r.values() for r in rows), path.name)
    return rows


def ids(rows, column, prefix, width=3):
    check([r[column] for r in rows] == [f'{prefix}{i:0{width}d}' for i in range(1,len(rows)+1)], prefix)


def evaluation():
    rows = read(EV / '모델별_판정결과_400건.csv',400)
    ids(rows,'검토번호','R')
    check(Counter(r['연구자'] for r in rows) == {POS:8, NEG:392}, '최종 판정')
    check(Counter(sum(r[k]==POS for k in ('GPT','Claude')) for r in rows)=={0:386,1:12,2:2}, '검토 표집')
    summaries = read(EV / '모델별_성능평가.csv',2)
    for name, summary, target in zip(('GPT','Claude'), summaries, ((7,7,1,0,6),(2,0,4,2,2))):
        check(summary['모델'].startswith(name), name)
        data = [{'label':r['연구자'],'model_label':r[name]} for r in rows]
        check(all(r[name] in (POS,NEG,HOLD) for r in rows), name+' 판정')
        m = metrics(data,'model')
        counts = [m[k] for k in ('n','tp','fp','fn_explicit','abstain')]
        scores = [f'{100*m[k]:.2f}' for k in ('precision','recall','f1','accuracy')]
        check(list(summary.values())[1:] == [*map(str,counts),*scores], name+' 집계표')
        reasons = sum(r['연구자']==r[name]==POS and r[name+' 근거']=='적절' for r in rows)
        check((*counts[1:],reasons)==target, name+' 판정 및 근거')
        print(name, '정밀도 / 재현율 / F1 / 정확도 (%)', ' / '.join(scores))


def kwic():
    a = read(KW/'KWIC_연구자판정_200건.csv',200)
    ids(a,'용례번호','N')
    check(Counter(x['연도'] for x in a)=={'2024':135,'2025':65},'연도')
    check(Counter(x['선정 구분'] for x in a)=={'후보':86,'경계':91,'추가':23},'선정')
    check(Counter(x['연구자'] for x in a)=={POS:70,NEG:118,'직접 거절':11,HOLD:1},'판정')
    check((a[88]['연구자'],a[91]['연구자'])==(POS,NEG),'N089 / N092')
    stages = (KW/'1차검토_선정코드.tsv').read_text(encoding='utf-8-sig').splitlines()
    codes = dict(row.split('\t') for row in stages)
    check(len(stages)==len(codes)==292 and Counter(codes.values())=={'P':86,'B':91,'C':115},'1차 검토')
    table = read(AN/'간접거절_유형별분류.csv',7)
    names = [r['주전략'] for r in table]
    check(all((r['응답 주전략'] in names)==(r['연구자']==POS) for r in a),'주전략')
    for row in table:
        acts = Counter(x['선행 화행'] for x in a if x['응답 주전략']==row['주전략'])
        n = sum(acts.values())
        check(int(row['개수'])==n and row['비율(%)']==f'{n*100/70:.1f}',row['주전략'])
        check(all(int(row[k])==acts[k] for k in list(row)[3:]),'선행 화행 교차표')
    print('KWIC 200건 | 간접 거절 70건 | 주전략 7개')
    for file,prefix,total in [('N-gram_분석결과.csv','G',87),('표현별_출현비율.csv','F',11)]:
        rows = read(AN/file,total)
        ids(rows,'표현번호',prefix,3 if prefix=='G' else 2)
        if prefix=='G':
            check(Counter(r['어절 수'] for r in rows)=={'2':81,'3':6},'N-gram 길이')
        for r in rows:
            key = r['표현번호']
            for label,denom in [(POS,70),(NEG,118)]:
                n = int(r[label+'(건)'])
                check(0<=n<=denom and r[label+'(%)']==f'{100*n/denom:.1f}',key+' 비율')
            pos = int(r[POS+'(건)'])
            check(sum(int(r[s]) for s in names)==pos,key+' 유형 합계')
            minimum = 2 if prefix == 'G' else 1
            check(minimum<=int(r['간접 거절 대화 수'])<=pos and 0<=int(r['직접 거절(건)'])<=11,key+' 건수')
        print(file, total, '개 일치')


if __name__ == '__main__':
    evaluation()
    kwic()
