"""Exploratory eojeol n-grams and target-only KWIC on the adjudicated 400 spans.

Reads only manifest-listed source files in the researcher-designated corpus root.
No API calls, source mutations, or network operations.
"""
import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01_corpus"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "02_experiment"))

from run_refusal_pilot import prepare
from run_refusal_api_turns import make_input

POS = '간접 거절'
TOKEN = re.compile(r'\[[^\]]+\]|\S+')
QUERIES = [
    ('생각', r'생각'), ('내·제 생각에는', r'(?:내|제)\s*생각에는'),
    ('근데', r'근데'), ('그런데', r'그런데'),
    ('편하다 계열(불편·간편 제외)', r'(?<!불)(?<!간)(?:편하|편해|편한|편할|편했)'), ('여유', r'여유'),
    ('모르다 계열', r'모르|몰라|몰랐|모를'), ('기억', r'기억'),
    ('경험', r'경험'), ('자율', r'자율'), ('다른', r'다른'),
    ('먼저', r'먼저'), ('나중', r'나중'), ('수 없다 계열', r'수\s*(?:없|는\s*없)'),
    ('-긴 한데', r'긴\s*한데'), ('내·제 생각은', r'(?:내|제)\s*생각은'),
]

def key(r):
    return r['year'], r['dialogue_id'], r['target']

def trim_punctuation(value):
    while value and unicodedata.category(value[0]).startswith('P'):
        value = value[1:]
    while value and unicodedata.category(value[-1]).startswith('P'):
        value = value[:-1]
    return value

def token_segments(text):
    """Transcript marks break n-grams rather than manufacturing adjacency."""
    segments, current = [], []
    for match in TOKEN.finditer(text):
        value = match.group()
        if value.startswith('[') and value.endswith(']'):
            if current:
                segments.append(current)
                current = []
            continue
        stripped = trim_punctuation(value)
        if not stripped:
            continue
        left = value.find(stripped)
        current.append(dict(token=stripped, start=match.start()+left, end=match.start()+left+len(stripped)))
    if current:
        segments.append(current)
    return segments

def span_reference(r):
    return f'{r["dialogue_id"]} / {r["target"]}~{r["target_end"]}'

def percent(a, b):
    return f'{a / b:.2%}' if b else '—'

def main(corpus, run, analysis, output):
    if output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Save private text outside this package")
    corpus = corpus.resolve()
    reference_path = analysis / '400건_개별판정.json'
    reviewed = json.loads(reference_path.read_text(encoding='utf-8'))
    sample = json.loads((run/'sample.json').read_text(encoding='utf-8'))
    logs = {}
    for model in ('gpt', 'claude'):
        logs[model] = {key(r): r for r in map(json.loads, (run/f'{model}/attempts.jsonl').read_text(encoding='utf-8').splitlines())}
    wanted = {r['dialogue_id'] for r in reviewed}
    dialogues, paths, source_hashes = {}, {}, {}
    for entry in sample['selections']:
        if entry['dialogue_id'] not in wanted:
            continue
        path = (corpus/str(entry['year'])/entry['file']).resolve()
        if not path.is_relative_to(corpus):
            raise ValueError('Source path escapes the specified corpus root')
        source = path.read_bytes()
        parsed = json.loads(source.decode('utf-8-sig'))
        matches = [d for d in parsed['document'] if d['id'] == entry['dialogue_id']]
        if len(matches) != 1:
            raise ValueError('Expected dialogue missing or duplicated')
        dialogues[entry['dialogue_id']] = matches[0]['utterance']
        paths[entry['dialogue_id']] = str(path)
        source_hashes[str(path)] = hashlib.sha256(source).hexdigest()
    assert len(dialogues) == 37 and len(reviewed) == 400
    records = []
    for r in reviewed:
        original = dialogues[r['dialogue_id']]
        input_text, context_ids, target_ids = make_input(original, r['target']-1, r['target_end'])
        expected_hash = logs['gpt'][key(r)]['input_sha256']
        assert hashlib.sha256(input_text.encode()).hexdigest() == expected_hash
        assert expected_hash == logs['claude'][key(r)]['input_sha256']
        assert target_ids == r['target_ids']
        pieces, offsets, cursor = [], [], 0
        for number in target_ids:
            line = prepare(original[number-1], number)['line']
            text = unicodedata.normalize('NFC', line.split(': ', 1)[1])
            pieces.append(text)
            offsets.append(dict(number=number, start=cursor, end=cursor+len(text)))
            cursor += len(text)+1
        body = ' '.join(pieces)
        record = dict(id='|'.join(map(str,key(r))), year=r['year'], dialogue_id=r['dialogue_id'],
                      target=r['target'], target_end=r['target_end'], review_number=r['review_number'],
                      label=r['label'], gpt_label=r['gpt_label'], claude_label=r['claude_label'],
                      source_file=paths[r['dialogue_id']], input_sha256=expected_hash,
                      core=r['label']==POS or r['gpt_label']==POS or r['claude_label']==POS,
                      text=body, utterance_offsets=offsets,
                      context_lines=[prepare(original[n-1], n)['line'] for n in context_ids],
                      target_lines=[prepare(original[n-1], n)['line'] for n in target_ids],
                      note=r.get('note',''))
        record['segments'] = token_segments(body)
        records.append(record)
    assert Counter(r['label'] for r in records) == {POS:8, '거절 아님':392}
    assert sum(r['core'] for r in records) == 15
    assert sum(len(r['utterance_offsets']) for r in records) == 2844

    gram_data = {}
    grams_by_n = {}
    for n in (2,3):
        data = {}
        for r in records:
            for segment in r['segments']:
                for i in range(len(segment)-n+1):
                    gram = tuple(t['token'] for t in segment[i:i+n])
                    bucket = data.setdefault(gram, dict(count=0, positive_count=0, negative_count=0,
                                                       spans=set(), pos_spans=set(), neg_spans=set(),
                                                       dialogues=set(), pos_dialogues=set(), neg_dialogues=set(),
                                                       occurrences=[]))
                    positive = r['label']==POS
                    bucket['count'] += 1
                    bucket['positive_count' if positive else 'negative_count'] += 1
                    bucket['spans'].add(r['id'])
                    bucket['pos_spans' if positive else 'neg_spans'].add(r['id'])
                    bucket['dialogues'].add(r['dialogue_id'])
                    bucket['pos_dialogues' if positive else 'neg_dialogues'].add(r['dialogue_id'])
                    bucket['occurrences'].append(dict(case_id=r['id'],start=segment[i]['start'],end=segment[i+n-1]['end']))
        serial = []
        for gram,b in data.items():
            item = dict(n=n,expression=' '.join(gram),total=b['count'],positive_count=b['positive_count'],
                        negative_count=b['negative_count'],span_count=len(b['spans']),dialogue_count=len(b['dialogues']),
                        positive_span_count=len(b['pos_spans']),negative_span_count=len(b['neg_spans']),
                        positive_dialogue_count=len(b['pos_dialogues']),negative_dialogue_count=len(b['neg_dialogues']),
                        positive_span_rate=len(b['pos_spans'])/8,negative_span_rate=len(b['neg_spans'])/392,
                        occurrences=b['occurrences'])
            serial.append(item)
        serial.sort(key=lambda g:(-g['total'],-g['dialogue_count'],g['expression']))
        grams_by_n[n] = serial
        for item in serial:
            gram_data[(n,item['expression'])]=item

    def make_hit(r,start,end):
        nums=[u['number'] for u in r['utterance_offsets'] if u['start']<end and start<u['end']]
        assert nums and all(r['target']<=n<=r['target_end'] for n in nums)
        return dict(case_id=r['id'],dialogue_id=r['dialogue_id'],target=r['target'],target_end=r['target_end'],
                    matched_utterances=nums,label=r['label'],gpt_label=r['gpt_label'],claude_label=r['claude_label'],
                    core=r['core'],left=r['text'][max(0,start-70):start],match=r['text'][start:end],
                    right=r['text'][end:end+70],context_lines=r['context_lines'],target_lines=r['target_lines'])

    queries=[]
    for label,pattern in QUERIES:
        regex=re.compile(pattern)
        hits=[make_hit(r,m.start(),m.end()) for r in records for m in regex.finditer(r['text'])]
        origin='용례 검토 후 보완' if label in ['-긴 한데','내·제 생각은'] else '가설 기반 후보'
        queries.append(dict(query=label,pattern=pattern,origin=origin,hits=hits))
    # Add a reproducible, non-manual list of positive-repeat n-grams to KWIC.
    positive_repeated=sorted([g for n in (2,3) for g in grams_by_n[n] if g['positive_span_count']>=2],
                             key=lambda g:(-g['positive_dialogue_count'],-g['positive_span_count'],-g['n'],-g['positive_count'],g['expression']))
    lookup={r['id']:r for r in records}
    for g in positive_repeated[:12]:
        hits=[make_hit(lookup[o['case_id']],o['start'],o['end']) for o in g['occurrences']]
        queries.append(dict(query=g['expression'],pattern=None,origin='N-gram 추출',hits=hits))
    for q in queries:
        pos={h['case_id'] for h in q['hits'] if h['label']==POS}
        neg={h['case_id'] for h in q['hits'] if h['label']!=POS}
        q['summary']=dict(total_hits=len(q['hits']),positive_spans=len(pos),negative_spans=len(neg),
                          positive_dialogues=len({h['dialogue_id'] for h in q['hits'] if h['label']==POS}),
                          negative_dialogues=len({h['dialogue_id'] for h in q['hits'] if h['label']!=POS}))
        q['hits'].sort(key=lambda h:(h['label']!=POS,not h['core'],h['dialogue_id'],h['target'],h['matched_utterances'][0]))
    lexical_counts={label:sum(len(seg) for r in records if r['label']==label for seg in r['segments']) for label in [POS,'거절 아님']}
    summary=dict(reference=str(reference_path),corpus_root=str(corpus),verified_input_hashes=400,
                 reviewed_spans=400,positive_spans=8,negative_spans=392,dialogues=37,core_spans=15,
                 positive_dialogues=len({r['dialogue_id'] for r in records if r['label']==POS}),
                 lexical_eojeol_counts=lexical_counts,
                 ngram_types={str(n):len(gs) for n,gs in grams_by_n.items()},
                 positive_repeated_ngrams=[{k:v for k,v in g.items() if k!='occurrences'} for g in positive_repeated],
                 query_summaries=[dict(query=q['query'],origin=q['origin'],**q['summary']) for q in queries],
                 source_sha256=source_hashes,
                 method='NFC; whitespace-separated eojeol with edge Unicode punctuation stripped; transcript marks are n-gram boundaries; 2/3-grams within each target span only (may cross same-speaker transcript row boundaries). No prompt/model-rationale/IDs/context in counts. KWIC searches target text only; preceding model context is attached separately. No statistical significance claims.')
    # Keep source JSON records unchanged. Evidence outputs are local, editable research artifacts.
    output.mkdir(parents=True,exist_ok=True)
    def write(name,value):
        (output/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    write('탐색_요약.json',summary)
    write('Ngram_전체결과.json',{str(n):gs for n,gs in grams_by_n.items()})
    write('KWIC_전체결과.json',queries)
    write('검증된_400개_대상본문.json',[{k:v for k,v in r.items() if k!='segments'} for r in records])
    print("Verified 400 inputs. Private results saved.")

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Research-version 2/3-gram and KWIC analysis. Outputs contain transcripts; run locally.')
    for name in ('corpus', 'run', 'analysis', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    main(args.corpus, args.run, args.analysis, args.output)
