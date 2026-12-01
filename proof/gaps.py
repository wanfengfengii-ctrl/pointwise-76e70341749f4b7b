from dataclasses import dataclass
from fractions import Fraction

from film.dialogue import DialogueSpan
from film.timebase import FilmTimebase


@dataclass(frozen=True)
class FilmGap:
    start: int
    end: int


def derive_gaps(timebase: FilmTimebase, dialogue: tuple[DialogueSpan, ...]):
    gaps = []
    cursor = 0
    for span in dialogue:
        if cursor < span.start:
            gaps.append(FilmGap(cursor, span.start))
        cursor = span.end
    if cursor < timebase.total_beats:
        gaps.append(FilmGap(cursor, timebase.total_beats))
    return tuple(gaps)


def covering_gap(gaps: tuple[FilmGap, ...], start: Fraction, end: Fraction):
    for gap in gaps:
        if gap.start <= start < end <= gap.end:
            return gap
    return None
