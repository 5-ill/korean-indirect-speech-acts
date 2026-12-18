"""Search privately. Only summary counts are printed. Files contain transcriptions."""
import argparse
import json
from pathlib import Path
import expand, targeted, concrete

SOURCES = {'A':'nikl_matches.json','T':'targeted_matches.json',
           'X':'concrete_matches.json','V':'preference_matches.json'}


def matches(folder):
    result = {}
    for prefix, name in SOURCES.items():
        data = json.loads((folder/name).read_text(encoding='utf-8'))
        for row in (data[1] if prefix == 'A' else data):
            result[prefix + str(row['id'])] = row
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('corpus', 'sample', 'pilot_exclusions', 'output'):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    if a.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        p.error('Use a new private output folder outside the repository')
    if not all((a.corpus / str(year)).is_dir() for year in (2024, 2025)):
        p.error('Corpus year folders missing')
    pilots = {json.loads(s)['dialogue_id'] for s in a.pilot_exclusions.read_text(
        encoding='utf-8-sig').splitlines() if s.strip()}
    a.output.mkdir(exist_ok=False, parents=True)
    for module in (expand, targeted, concrete):
        module.run(a.corpus, a.sample, a.output, pilots)
    concrete.run(a.corpus, a.sample, a.output, pilots, preference=True)
    hits = matches(a.output)
    print("Unique responses:", len({(r['dialogue'],r['target'][0]) for r in hits.values()}))


if __name__ == '__main__':
    main()
