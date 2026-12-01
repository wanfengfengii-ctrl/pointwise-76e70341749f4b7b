from dataclasses import dataclass

from proof.dispatch import ProofEnvelope, encode_proof
from screening_runtime import ApiError
from seat.intake import SeatScope, list_accepted_proofs, read_seat_scope
from seat.receipts import PlayReceipt, list_played_receipts


SCHEMA = '''
CREATE TABLE IF NOT EXISTS last_attempts (
    proof_id TEXT PRIMARY KEY REFERENCES accepted_proofs(proof_id),
    local_beat TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('wait', 'evidence_conflict'))
);
'''


@dataclass(frozen=True)
class AttemptOutcome:
    proof_id: str
    local_beat: int
    status: str

    def as_dict(self):
        return {'proof_id': self.proof_id, 'local_beat': self.local_beat, 'status': self.status}


@dataclass(frozen=True)
class SeatShowSnapshot:
    scope: SeatScope
    accepted: tuple[ProofEnvelope, ...]
    receipts: tuple[PlayReceipt, ...]
    attempts: tuple[AttemptOutcome, ...]

    def as_dict(self):
        return {
            'version': 1,
            'complete': True,
            'show_id': self.scope.show_id,
            'edition_id': self.scope.edition_id,
            'accepted_count': len(self.accepted),
            'receipt_count': len(self.receipts),
            'accepted': [encode_proof(proof) for proof in self.accepted],
            'receipts': [receipt.as_dict() for receipt in self.receipts],
            'attempts': [attempt.as_dict() for attempt in self.attempts],
        }


def record_attempt(connection, outcome: AttemptOutcome):
    connection.execute(
        '''INSERT INTO last_attempts VALUES (?, ?, ?)
           ON CONFLICT(proof_id) DO UPDATE SET local_beat = excluded.local_beat, status = excluded.status''',
        (outcome.proof_id, str(outcome.local_beat), outcome.status),
    )


def read_show_snapshot(connection, show_id):
    scope = read_seat_scope(connection)
    if scope.show_id != show_id:
        raise ApiError(409, 'scope_mismatch', 'snapshot requested for a different show')
    accepted = list_accepted_proofs(connection)
    receipts = list_played_receipts(connection)
    rows = connection.execute(
        '''SELECT attempts.proof_id, attempts.local_beat, attempts.status
           FROM last_attempts AS attempts
           JOIN accepted_proofs AS accepted ON accepted.proof_id = attempts.proof_id
           LEFT JOIN first_plays AS played ON played.proof_id = attempts.proof_id
           WHERE played.proof_id IS NULL
           ORDER BY accepted.arrival'''
    )
    attempts = tuple(AttemptOutcome(row['proof_id'], int(row['local_beat']), row['status']) for row in rows)
    return SeatShowSnapshot(scope, accepted, receipts, attempts)
