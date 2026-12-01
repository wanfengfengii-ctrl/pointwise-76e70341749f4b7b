from dataclasses import asdict, dataclass

from handover.reconcile import VerifiedPlayEntry
from handover.sources import ShowEvidence


@dataclass(frozen=True)
class UnplayedReview:
    proof_id: str
    segment_id: str
    revision_id: str
    status: str
    local_beat: int | None

    def as_dict(self):
        return asdict(self)


def build_unplayed_reviews(evidence: ShowEvidence, played: tuple[VerifiedPlayEntry, ...]):
    heard = {entry.receipt['proof_id'] for entry in played}
    reviews = []
    for proof_id, proof in evidence.accepted.items():
        if proof_id in heard:
            continue
        attempt = evidence.attempts.get(proof_id)
        status = 'not_requested' if attempt is None else attempt['status']
        local_beat = None if attempt is None else attempt['local_beat']
        reviews.append(UnplayedReview(proof_id, proof['segment_id'], proof['revision_id'], status, local_beat))
    return tuple(reviews)
