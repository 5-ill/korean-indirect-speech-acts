"""Evaluate complete same-speaker spans. Default: prepare/validate only, no API calls.

Corpus access is performed only when the researcher runs this script locally.
The sampling unit is a maximal run of consecutive transcript rows with the same
speaker ID, not a linguistically adjudicated conversational turn.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01_corpus"))

from run_refusal_api_main import MODELS, build_request, call_api, decode, digest, parse_prediction, save, write_summary
from run_refusal_pilot import prepare

ROOT = Path(__file__).resolve().parent
UNIT = 'maximal_consecutive_same_speaker_span_v1'
def load_pilot_exclusions(path):
    with path.open(encoding='utf-8-sig') as stream:
        return {(r['year'], r['dialogue_id'], r['target'])
                for r in map(json.loads, (line for line in stream if line.strip()))}


def spans(raw):
    """Half-open indexes; never merge across a different speaker or dialogue."""
    start = 0
    while start < len(raw):
        speaker = raw[start].get('speaker_id')
        if not isinstance(speaker, str) or not speaker.strip():
            raise ValueError('Missing/invalid speaker ID; cannot determine span boundaries')
        end = start + 1
        while end < len(raw) and raw[end].get('speaker_id') == speaker:
            end += 1
        yield start, end, speaker
        start = end


def make_input(raw, start, end):
    context = [prepare(raw[i], i + 1) for i in range(max(0, start - 20), start)]
    target = [prepare(raw[i], i + 1) for i in range(start, end)]
    preceding = '\n'.join(u['line'] for u in context)
    body = '\n'.join(u['line'] for u in target)
    text = f'[선행 발화]\n{preceding}\n\n[판정 대상 발화 묶음: {start+1}–{end}번]\n{body}'
    return text, [u['number'] for u in context], [u['number'] for u in target]


def select_sample(corpus, original, pilot_exclusions):
    """Expand the frozen v2 sample in both directions, then deduplicate spans."""
    selections, seen_dialogues, excluded_spans = [], set(), 0
    original_counts, counts = Counter(), Counter()
    for entry in original['selections']:
        year, identifier = entry['year'], entry['dialogue_id']
        if year not in (2024, 2025) or (year, identifier) in seen_dialogues:
            raise ValueError('Invalid year or duplicate source dialogue')
        seen_dialogues.add((year, identifier))
        directory = (corpus / str(year)).resolve()
        path = (directory / entry['file']).resolve()
        if not path.is_relative_to(directory):
            raise ValueError('Source path escapes corpus year directory')
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        matches = [d for d in data['document'] if d['id'] == identifier]
        if len(matches) != 1:
            raise ValueError('Source dialogue is missing or duplicated')
        raw = matches[0]['utterance']
        anchors = entry['targets']
        if len(anchors) != len(set(anchors)) or any(type(n) is not int or not 1 <= n <= len(raw) for n in anchors):
            raise ValueError('Invalid or duplicate original target')
        original_counts[year] += len(anchors)
        turns = []
        for start, end, speaker in spans(raw):
            originals = sorted(n for n in anchors if start < n <= end)
            if not originals:
                continue
            if any((year, identifier, n) in pilot_exclusions for n in range(start+1, end+1)):
                excluded_spans += 1
                continue
            text, _, _ = make_input(raw, start, end)
            turns.append({'start': start+1, 'end': end, 'speaker_id': speaker,
                          'original_targets': originals, 'input_sha256': digest(text)})
        if turns:
            selections.append({'year': year, 'file': entry['file'], 'dialogue_id': identifier,
                               'targets': [t['start'] for t in turns], 'turns': turns})
            counts[year] += len(turns)
    if not selections:
        raise ValueError('No eligible same-speaker spans remain')
    return {'unit': UNIT, 'seed': original['seed'], 'source_targets_by_year': dict(original_counts),
            'counts_by_year': dict(counts), 'total': sum(counts.values()),
            'sampling': 'Frozen v2 utterance sample expanded to maximal same-speaker spans in both directions, deduplicated within dialogue; no additional random draw',
            'excluded_overlapping_pilot_spans': excluded_spans,
            'excluded_pilot_utterances': len(pilot_exclusions), 'selections': selections}


def load_tasks(corpus, sample):
    tasks, seen = [], set()
    for entry in sample['selections']:
        directory = (corpus / str(entry['year'])).resolve()
        path = (directory / entry['file']).resolve()
        if not path.is_relative_to(directory):
            raise ValueError('Sample source path escapes corpus year directory')
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        matches = [d for d in data['document'] if d['id'] == entry['dialogue_id']]
        if len(matches) != 1:
            raise ValueError('Sample dialogue is missing or duplicated')
        raw = matches[0]['utterance']
        boundaries = {(a+1, b): speaker for a,b,speaker in spans(raw)}
        if entry['targets'] != [t['start'] for t in entry['turns']]:
            raise ValueError('Sample target IDs differ from span metadata')
        for turn in entry['turns']:
            start, end = turn['start'], turn['end']
            identity = entry['year'], entry['dialogue_id'], start
            if identity in seen or boundaries.get((start, end)) != turn['speaker_id']:
                raise ValueError('Duplicate target or incomplete/changed same-speaker span')
            seen.add(identity)
            text, context_ids, target_ids = make_input(raw, start-1, end)
            if digest(text) != turn['input_sha256']:
                raise ValueError('Corpus content or input construction changed after sampling')
            tasks.append({'year': entry['year'], 'dialogue_id': entry['dialogue_id'],
                          'target': start, 'target_end': end, 'target_ids': target_ids,
                          'speaker_id': turn['speaker_id'], 'original_targets': turn['original_targets'], 'context_ids': context_ids,
                          'input_sha256': turn['input_sha256'], 'input': text})
    if dict(Counter(t['year'] for t in tasks)) != {int(y): n for y,n in sample['counts_by_year'].items()}:
        raise ValueError('Sample year counts do not match')
    return tasks


def configure(args):
    original_text = args.source_sample.read_text(encoding='utf-8-sig')
    original = json.loads(original_text)
    if original['seed'] != args.seed:
        raise ValueError('Seed differs from the frozen source sample')
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    prompt = args.prompt.read_text(encoding='utf-8-sig')
    if '판정 대상 발화 묶음' not in prompt:
        raise ValueError('Use the same-speaker-span prompt, not the old utterance prompt')
    pilot_exclusions = load_pilot_exclusions(args.pilot_exclusions)
    exclusions_hash = digest(json.dumps(sorted(pilot_exclusions)))
    config_path = out / 'settings.json'
    if config_path.exists():
        settings = json.loads(config_path.read_text(encoding='utf-8'))
        if (settings.get('unit'), settings['seed'], settings['models'], settings.get('source_sample_sha256')) != (UNIT, args.seed, MODELS, digest(original_text)):
            raise ValueError('Saved unit/size/seed/models differ; use a separate output directory')
        if exclusions_hash != settings.get('pilot_exclusions_sha256'):
            raise ValueError('Pilot exclusions differ from the frozen run')
        if digest(prompt) != settings['prompt_sha256'] or digest((out/'system_prompt.txt').read_text(encoding='utf-8')) != settings['prompt_sha256']:
            raise ValueError('Prompt differs from the frozen run')
        if digest((out/'sample.json').read_text(encoding='utf-8')) != settings['sample_sha256']:
            raise ValueError('Frozen sample was changed')
        if digest((out/'source_sample.json').read_text(encoding='utf-8')) != settings['source_sample_sha256']:
            raise ValueError('Frozen source sample was changed')
        sample = json.loads((out/'sample.json').read_text(encoding='utf-8'))
    else:
        if any(out.iterdir()):
            raise ValueError('New run directory must be empty')
        sample = select_sample(args.corpus, original, pilot_exclusions)
        (out/'source_sample.json').write_text(original_text, encoding='utf-8')
        save(out/'sample.json', sample)
        (out/'system_prompt.txt').write_text(prompt, encoding='utf-8')
        settings = {'unit': UNIT, 'total': sample['total'], 'seed': args.seed, 'models': MODELS,
                    'source_sample_sha256': digest(original_text), 'pilot_exclusions_sha256': exclusions_hash,
                    'context_size': 20, 'context_unit': 'original transcript utterances before target span',
                    'phases': [1], 'reasoning_effort': 'low', 'max_output_tokens': 4096,
                    'prompt_sha256': digest(prompt), 'sample_sha256': digest((out/'sample.json').read_text(encoding='utf-8')),
                    'created_utc': datetime.now(timezone.utc).isoformat(),
                    'cost_basis': 'Existing v2 runner estimates; not a live provider price or account balance check'}
        save(config_path, settings)
    return out, prompt, settings, load_tasks(args.corpus, sample)


def request_reserve(provider, prompt, text):
    # Conservative byte-based token allowance + message framing + full output limit.
    # Prices follow the existing runner; this is an estimated spend guard, not a billing guarantee.
    allowance = len((prompt + text).encode('utf-8')) + 2048
    input_rate = 2 if provider == 'gpt' else 4
    return (allowance * input_rate + 4096 * 10) / 1e6


def load_checkpoint(folder, tasks, provider=None):
    path = folder/'attempts.jsonl'
    if not path.exists():
        return []
    # Do not silently remove a truncated paid response or an invalid result.
    records = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    expected = {(t['year'],t['dialogue_id'],t['target']):t for t in tasks}
    seen = set()
    for r in records:
        k = r['year'],r['dialogue_id'],r['target']
        t = expected.get(k)
        if k in seen or t is None or r.get('input_sha256') != t['input_sha256'] or r.get('target_end') != t['target_end']:
            raise ValueError('Checkpoint target/input mismatch or duplicate')
        if r['status'] != 'valid':
            raise ValueError('Checkpoint has a non-valid paid response; inspect before resuming')
        if provider and (r.get('provider') != provider or not r.get('model','').startswith(MODELS[provider])):
            raise ValueError('Checkpoint provider/model differs from this run')
        seen.add(k)
    return records


def run_provider(provider, tasks, prompt, settings, out, cap):
    variable = 'OPENAI_API_KEY' if provider == 'gpt' else 'ANTHROPIC_API_KEY'
    key = os.environ.get(variable, '').strip()
    if not key:
        raise ValueError(f'Set {variable} before executing')
    folder = out/provider
    folder.mkdir(exist_ok=True)
    records = load_checkpoint(folder, tasks, provider)
    done = {(r['year'],r['dialogue_id'],r['target']) for r in records}
    pending = folder/'pending_request.json'
    if pending.exists():
        item = json.loads(pending.read_text(encoding='utf-8'))
        if (item['year'],item['dialogue_id'],item['target']) in done:
            pending.unlink()
        else:
            raise RuntimeError('An unconfirmed paid request remains. Reconcile provider usage before resuming; no automatic repeat.')
    spent = sum(r['estimated_cost_usd'] for r in records)
    print(f'{provider}: {len(done)}/{len(tasks)}, estimated spent USD {spent:.4f}, cap {cap:.2f}', flush=True)
    try:
        with (folder/'attempts.jsonl').open('a',encoding='utf-8') as log:
            for task in tasks:
                identity = task['year'],task['dialogue_id'],task['target']
                if identity in done:
                    continue
                reserve = request_reserve(provider,prompt,task['input'])
                if spent + reserve > cap:
                    raise RuntimeError(f'Estimated spend guard: {spent:.4f} + next-request reserve {reserve:.4f} exceeds cap {cap:.2f}; stopped before request')
                save(pending, {k:v for k,v in task.items() if k not in ('input',)})
                started = time.monotonic()
                data = call_api(build_request(provider,prompt,task['input'],key))
                text, complete, usage, cost, stop = decode(provider,data)
                message, status, format_status = None, 'incomplete_or_refusal', 'not_parsed'
                if complete:
                    message,status,format_status = parse_prediction(text,set(task['context_ids']+task['target_ids']))
                record = {k:v for k,v in task.items() if k != 'input'}
                record.update(unit=UNIT,phase=1,provider=provider,model=data.get('model',MODELS[provider]),
                              status=status,label=message.get('label') if isinstance(message,dict) else None,
                              format_status=format_status,prediction=message,output_text=text,usage=usage,
                              response_id=data.get('id'),stop_reason=stop,estimated_cost_usd=cost,
                              seconds=round(time.monotonic()-started,3))
                log.write(json.dumps(record,ensure_ascii=False)+'\n')
                log.flush()
                os.fsync(log.fileno())
                records.append(record)
                done.add(identity)
                pending.unlink()
                spent += cost
                write_summary(folder,records,settings['total'])
                print(f'{provider} {len(done)}/{len(tasks)}: {record["label"] or status}; estimated USD {spent:.4f}',flush=True)
                if status != 'valid':
                    raise RuntimeError('Non-valid response saved; stopped before further paid calls')
    finally:
        write_summary(folder,records,settings['total'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('corpus',type=Path)
    parser.add_argument('--provider',choices=['both','gpt','claude'],default='both')
    parser.add_argument('--source-sample',type=Path,required=True)
    parser.add_argument('--pilot-exclusions',type=Path,required=True)
    parser.add_argument('--seed',type=int,default=20261119)
    parser.add_argument('--prompt',type=Path,default=ROOT/'system_prompt.txt')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--gpt-cap',type=float,default=16)
    parser.add_argument('--claude-cap',type=float,default=12)
    parser.add_argument('--execute',action='store_true',help='Actually call paid APIs; otherwise local preparation only')
    args = parser.parse_args()
    if any(not math.isfinite(v) or v <= 0 for v in (args.gpt_cap,args.claude_cap)):
        raise ValueError('Spend caps must be finite and positive')
    out,prompt,settings,tasks = configure(args)
    report = {'total_spans':len(tasks),'by_year':dict(Counter(t['year'] for t in tasks)),
              'original_targets':sum(len(t['original_targets']) for t in tasks),
              'deduplicated_targets':sum(len(t['original_targets'])-1 for t in tasks),
              'single_utterance_spans':sum(len(t['target_ids'])==1 for t in tasks),
              'multi_utterance_spans':sum(len(t['target_ids'])>1 for t in tasks),
              'max_target_utterances':max(len(t['target_ids']) for t in tasks),
              'input_bytes_min':min(len(t['input'].encode('utf-8')) for t in tasks),
              'input_bytes_max':max(len(t['input'].encode('utf-8')) for t in tasks),
              'spend_caps_usd':{'gpt':args.gpt_cap,'claude':args.claude_cap},
              'note':'No paid calls during preparation. Caps use existing runner cost estimates, not live account billing.'}
    # Independent terminals must not share save()'s temporary preflight filename.
    report_name = f'preflight_{args.provider}.json' if args.execute else 'preflight.json'
    save(out/report_name,report)
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
    if not args.execute:
        print('Prepared and verified locally. No API calls. Add --execute only when ready.',flush=True)
        return
    providers = ['gpt','claude'] if args.provider=='both' else [args.provider]
    # Check both keys before either provider can begin.
    for provider in providers:
        variable = 'OPENAI_API_KEY' if provider=='gpt' else 'ANTHROPIC_API_KEY'
        if not os.environ.get(variable,'').strip():
            raise ValueError(f'Set {variable} before executing')
    with ThreadPoolExecutor(max_workers=len(providers)) as executor:
        futures = {executor.submit(run_provider,p,tasks,prompt,settings,out,args.gpt_cap if p=='gpt' else args.claude_cap):p for p in providers}
        failures=[]
        for future in as_completed(futures):
            try: future.result()
            except Exception as error:
                failures.append(futures[future])
                print(f'{futures[future]} stopped: {error}',file=sys.stderr,flush=True)
        if failures:
            raise RuntimeError('Stopped providers: '+', '.join(failures))


if __name__=='__main__':
    try: main()
    except (ValueError,RuntimeError,OSError,KeyError,TypeError) as error:
        print(f'Stopped: {error}',file=sys.stderr)
        sys.exit(1)
