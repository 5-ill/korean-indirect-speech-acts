"""Shared normalization and annotation validation from the pilot runner."""
import re

from prepare_dialogue_text import prepare_utterance

FIELDS = {
    "직접 거절": ("label", "reason", "evidence_ids"),
    "간접 거절": ("label", "reason", "evidence_ids"),
    "거절 아님": ("label",),
    "판정 보류": ("label", "reason"),
}

EXTRA_MARKS = {
    "{clearing}": "[목청 가다듬기]",
    "{singing}": "[노래]",
    "{applauding}": "[박수]",
    "~": "[담화 표지]",
}
MASK = re.compile(r"&([a-z]+(?:-[a-z]+)*)(\d*)&")
INCOMPLETE = re.compile(r"(?<!\S)-[^\s-]+-(?!\S)")
UNCERTAIN = re.compile(r"\(\((.*?)\)\)")

def prepare(raw, number):
    original = raw.get("original_form") or ""
    text = prepare_utterance(raw["form"], original)
    marks = ["[웃음]"] if "[웃음]" in text else []
    prefix = []
    uncertain = UNCERTAIN.findall(original)
    if any(re.fullmatch(r"[xX×\s]*", part) for part in uncertain):
        prefix.append("[청취 불가]")
    if INCOMPLETE.search(original):
        prefix.append("[불완전 발화]")
    for token, label in EXTRA_MARKS.items():
        if token in original:
            text = f"{text} {label}"
            marks.append(label)
    if any(part and not re.fullmatch(r"[xX×\s]*", part) for part in uncertain):
        text = f"{text} [전사 불확실]"
        marks.append("[전사 불확실]")
    if MASK.search(original):
        marks.append("[비식별]")
        text = f"{text} [비식별]"
    return {
        "number": number,
        "line": f"{number}. {raw['speaker_id']}: {' '.join([*prefix, text]).strip()}",
        "marks": [*prefix, *marks],
        "overlap": "발화겹침" in (raw.get("note") or "").replace(" ", ""),
    }


def validate(message, allowed):
    if not isinstance(message, dict) or not isinstance(message.get("label"), str):
        return "invalid_label"
    label = message["label"]
    if label not in FIELDS:
        return "invalid_label"
    if message.keys() != set(FIELDS[label]):
        return "invalid_fields"
    if "reason" in message:
        reason = message["reason"]
        if not isinstance(reason, str) or not reason.strip() or len(reason.splitlines()) != 1:
            return "invalid_reason"
    if "evidence_ids" in message:
        ids = message["evidence_ids"]
        if not isinstance(ids, list) or not ids or any(type(value) is not int or value not in allowed for value in ids):
            return "invalid_evidence"
    return "valid"
