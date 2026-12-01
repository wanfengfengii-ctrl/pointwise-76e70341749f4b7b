from dataclasses import dataclass

from handover.sources import ShowEvidence, incomplete, read_frozen_origin
from proof.alignment import parse_rational


@dataclass(frozen=True)
class VerifiedPlayEntry:
    receipt: dict
    origin: dict

    def as_dict(self):
        return {'receipt': self.receipt, 'origin': self.origin}


def reconcile_played(connection, evidence: ShowEvidence):
    entries = []
    for receipt in evidence.receipts:
        proof_id = receipt['proof_id']
        origin = read_frozen_origin(connection, proof_id)
        if origin != evidence.accepted[proof_id]:
            raise incomplete(f'accepted material differs from frozen origin for {proof_id}')
        for name in ('show_id', 'edition_id', 'segment_id', 'revision_id', 'text'):
            if receipt[name] != origin[name]:
                raise incomplete(f'first receipt differs from frozen origin for {proof_id}')
        if receipt['film_span'] is not None:
            start, end = (parse_rational(value, 'film_span') for value in receipt['film_span'])
            if not any(left <= start < end <= right for left, right in origin['gaps']):
                raise incomplete(f'first receipt lies outside frozen gaps for {proof_id}')
        entries.append(VerifiedPlayEntry(receipt, origin))
    return tuple(entries)
