from dataclasses import dataclass
from fractions import Fraction

from proof.dispatch import ProofEnvelope
from proof.gaps import covering_gap
from seat.markers import SyncMarker


@dataclass(frozen=True)
class PlayDecision:
    status: str
    film_span: tuple[Fraction, Fraction] | None = None


def decide_play(proof: ProofEnvelope, markers: tuple[SyncMarker, ...], local_beat: int):
    compatible = [
        relation for relation in proof.candidates
        if all(relation.at(marker.local_beat) == marker.film_beat for marker in markers)
    ]
    if not compatible:
        return PlayDecision('evidence_conflict')

    local_end = proof.duration.end_at(local_beat)
    film_spans = set()
    for relation in compatible:
        start, end = relation.at(local_beat), relation.at(local_end)
        if covering_gap(proof.gaps, start, end) is None:
            return PlayDecision('wait')
        film_spans.add((start, end))
    if len(film_spans) == 1:
        return PlayDecision('eligible', next(iter(film_spans)))
    return PlayDecision('eligible')
