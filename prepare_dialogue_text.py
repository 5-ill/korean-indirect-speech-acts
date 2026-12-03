"""Transcript normalization used by the v3 runner."""

LAUGHTER_TAG = "{laughing}"
LAUGHTER_TEXT = "[웃음]"


def prepare_utterance(form: str, original_form: str) -> str:
    """Use the normalized transcript and retain the presence of laughter."""
    text = " ".join(form.splitlines()).replace(LAUGHTER_TAG, LAUGHTER_TEXT)
    if LAUGHTER_TAG in original_form and LAUGHTER_TEXT not in text:
        return f"{text} {LAUGHTER_TEXT}" if text else LAUGHTER_TEXT
    return text
