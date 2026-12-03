"""Freeze a year-stratified sample without copying transcript text."""

import argparse
from itertools import groupby
import json
from pathlib import Path
from random import Random


YEARS = (2024, 2025)


def read_dialogues(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))["document"]


def sample(corpus, per_year, exclusion_files, seed):
    excluded = set()
    for path in exclusion_files:
        with path.open(encoding="utf-8-sig") as handle:
            for line in handle:
                row = json.loads(line)
                excluded.add((row["year"], row["dialogue_id"], row["target"]))

    selections = []
    for year in YEARS:
        directory = corpus / str(year)
        paths = sorted(directory.rglob("SD*.json"))
        Random(seed + year).shuffle(paths)
        remaining = per_year
        seen = set()
        for path in paths:
            for dialogue in read_dialogues(path):
                identifier = dialogue["id"]
                if identifier in seen:
                    raise ValueError(f"중복 대화 ID ({year}): {identifier}")
                seen.add(identifier)
                numbers = [
                    number for number in range(1, len(dialogue["utterance"]) + 1)
                    if (year, identifier, number) not in excluded
                ][:remaining]
                if numbers:
                    selections.append({
                        "year": year, "file": path.relative_to(directory).as_posix(),
                        "dialogue_id": identifier, "targets": numbers,
                    })
                remaining -= len(numbers)
                if not remaining:
                    break
            if not remaining:
                break
        if remaining:
            raise ValueError(f"{year}년에서 예비실험 제외 후 {remaining}발화가 부족합니다.")
    return {"seed": seed, "per_year": per_year, "excluded_targets": len(excluded), "selections": selections}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--per-year", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=20261116)
    parser.add_argument("--exclude", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    if args.per_year < 1:
        parser.error("--per-year must be positive")
    try:
        manifest = sample(args.corpus, args.per_year, args.exclude, args.seed)
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        with args.manifest.open("x", encoding="utf-8") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(f"Excluded {manifest['excluded_targets']} unique pilot target IDs.")
    for year, selections in groupby(manifest["selections"], key=lambda row: row["year"]):
        rows = list(selections)
        print(f"{year}: {sum(len(row['targets']) for row in rows)} utterances, {len(rows)} dialogues, "
              f"{len({row['file'] for row in rows})} files.")
    print(args.manifest)


if __name__ == "__main__":
    main()
