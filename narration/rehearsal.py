from dataclasses import dataclass

from narration.duration import LocalDuration, parse_local_duration
from screening_runtime import invalid


@dataclass(frozen=True)
class RehearsalInput:
    text: str
    duration: LocalDuration


def preflight_revision(text, duration):
    if not isinstance(text, str) or not text.strip():
        raise invalid('narration text must contain a spoken passage')
    return RehearsalInput(text, parse_local_duration(duration))
