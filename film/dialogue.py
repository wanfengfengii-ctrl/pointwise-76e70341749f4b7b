from dataclasses import dataclass

from film.timebase import FilmTimebase
from screening_runtime import invalid


@dataclass(frozen=True, order=True)
class DialogueSpan:
    start: int
    end: int


def normalize_dialogue(timebase: FilmTimebase, raw):
    if not isinstance(raw, list):
        raise invalid('dialogue must be an array of pairs')
    spans = []
    for pair in raw:
        if not isinstance(pair, list) or len(pair) != 2:
            raise invalid('each dialogue span must have two endpoints')
        start, end = pair
        timebase.validate_span(start, end)
        spans.append(DialogueSpan(start, end))

    merged = []
    for span in sorted(spans):
        if merged and span.start <= merged[-1].end:
            previous = merged[-1]
            merged[-1] = DialogueSpan(previous.start, max(previous.end, span.end))
        else:
            merged.append(span)
    return tuple(merged)
