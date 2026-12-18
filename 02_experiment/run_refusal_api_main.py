"""Freeze the main utterance sample and provide shared API helpers for v3."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01_corpus"))

from run_refusal_pilot import validate

MODELS = {"gpt": "gpt-6.1-sol", "claude": "claude-sonnet-5-5"}

def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def make_sample(source, total, seed):
    if total <= 0 or total % 2:
        raise ValueError("Total must be a positive even number")
    rng = random.Random(seed)
    wanted = set()
    for year in (2024, 2025):
        population = [(e["year"], e["dialogue_id"], n)
                      for e in source["selections"] if e["year"] == year
                      for n in e["targets"]]
        if len(population) != len(set(population)):
            raise ValueError("Duplicate source targets")
        wanted.update(rng.sample(population, total // 2))
    selections = []
    for entry in source["selections"]:
        targets = [n for n in entry["targets"]
                   if (entry["year"], entry["dialogue_id"], n) in wanted]
        if targets:
            selections.append({**entry, "targets": targets})
    return {"seed": seed, "per_year": total // 2, "selections": selections}


def build_request(provider, prompt, user_input, key):
    if provider == "gpt":
        payload = {"model": MODELS[provider], "store": False,
                   "reasoning": {"effort": "low"}, "max_output_tokens": 4096,
                   "text": {"format": {"type": "json_object"}},
                   "input": [{"role": "system", "content": prompt},
                             {"role": "user", "content": user_input}]}
        url = "https://api.openai.com/v1/responses"
        headers = {"Authorization": "Bearer " + key}
    else:
        payload = {"model": MODELS[provider], "max_tokens": 4096,
                   "output_config": {"effort": "low"},
                   "system": [{"type": "text", "text": prompt,
                               "cache_control": {"type": "ephemeral"}}],
                   "messages": [{"role": "user", "content": user_input}]}
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    return Request(url, json.dumps(payload).encode("utf-8"),
                   {**headers, "Content-Type": "application/json"})


def call_api(request):
    for attempt in range(4):
        try:
            with urlopen(request, timeout=240) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code == 429 and attempt < 3:
                print("Rate limit: waiting before retry", flush=True)
                time.sleep(15 * (attempt + 1))
                continue
            raise RuntimeError(f"API HTTP {error.code}; stopped without printing response/key") from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise RuntimeError("Network/response failure: last request may be billed; no automatic retry") from None


def decode(provider, data):
    usage = data.get("usage") or {}
    if provider == "gpt":
        text = "".join(c.get("text", "") for block in data.get("output", [])
                       if block.get("type") == "message" for c in block.get("content", [])
                       if c.get("type") == "output_text")
        complete = data.get("status") == "completed"
        cached = usage.get("input_tokens_details", {}).get("cached_tokens", 0)
        cost = ((usage.get("input_tokens", 0) - cached) * 2 + cached * .10
                + usage.get("output_tokens", 0) * 10) / 1e6
        stop = data.get("incomplete_details") or data.get("status")
    else:
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        complete = data.get("stop_reason") == "end_turn"
        creation = usage.get("cache_creation", {})
        write_1h = creation.get("ephemeral_1h_input_tokens", 0)
        write_5m = creation.get("ephemeral_5m_input_tokens",
                                usage.get("cache_creation_input_tokens", 0) - write_1h)
        cost = (usage.get("input_tokens", 0) * 2 + write_5m * 2.5 + write_1h * 4
                + usage.get("cache_read_input_tokens", 0) * .10
                + usage.get("output_tokens", 0) * 10) / 1e6
        stop = data.get("stop_reason")
    return text, complete, usage, cost, stop


def parse_prediction(text, allowed):
    try:
        message = json.loads(text)
        return message, validate(message, allowed), "json_only"
    except ValueError:
        pass
    # Preserve the original text and flag a format violation. Recover only a
    # single unambiguous valid annotation, never infer a label from prose.
    decoder = json.JSONDecoder()
    candidates = []
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            message, end = decoder.raw_decode(text, index)
        except ValueError:
            continue
        if validate(message, allowed) == "valid":
            candidates.append(message)
    if len(candidates) == 1:
        return candidates[0], "valid", "extra_text"
    return None, "invalid_json", "invalid_json"


def write_summary(folder, records, total):
    summary = {"planned_targets": total, "responses_received": len(records),
               "valid": sum(r["status"] == "valid" for r in records),
               "statuses": dict(Counter(r["status"] for r in records)),
               "labels": dict(Counter(r.get("label") for r in records if r["status"] == "valid")),
               "format_statuses": dict(Counter(r.get("format_status", "not_recorded") for r in records)),
               "estimated_cost_usd": round(sum(r["estimated_cost_usd"] for r in records), 8),
               "note": "Known responses only; excludes tax and requests with unknown billing."}
    save(folder / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_manifest', type=Path)
    parser.add_argument('output_manifest', type=Path)
    parser.add_argument('--total', type=int, default=4000)
    parser.add_argument('--seed', type=int, default=20261119)
    args = parser.parse_args()
    source = json.loads(args.source_manifest.read_text(encoding='utf-8-sig'))
    result = make_sample(source, args.total, args.seed)
    args.output_manifest.parent.mkdir(parents=True, exist_ok=True)
    with args.output_manifest.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')

if __name__ == '__main__':
    main()
