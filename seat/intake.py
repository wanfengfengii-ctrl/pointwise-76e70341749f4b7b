import json
from dataclasses import dataclass

from proof.dispatch import decode_proof, encode_proof
from screening_runtime import ApiError, conflict, fields, identifier, json_text, missing


SCHEMA = '''
CREATE TABLE IF NOT EXISTS seat_scope (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    show_id TEXT NOT NULL,
    edition_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS accepted_proofs (
    arrival INTEGER PRIMARY KEY,
    proof_id TEXT NOT NULL UNIQUE,
    payload TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class SeatScope:
    show_id: str
    edition_id: str

    def require(self, show_id, edition_id):
        if (self.show_id, self.edition_id) != (show_id, edition_id):
            raise ApiError(409, 'scope_mismatch', 'material does not belong to this seat show and edition')


def bind_seat_scope(connection, show_id, edition_id):
    scope = SeatScope(identifier(show_id, 'show_id'), identifier(edition_id, 'edition_id'))
    row = connection.execute('SELECT show_id, edition_id FROM seat_scope WHERE singleton = 1').fetchone()
    if row is None:
        connection.execute('INSERT INTO seat_scope VALUES (1, ?, ?)', (scope.show_id, scope.edition_id))
    else:
        scope.require(row['show_id'], row['edition_id'])
    return scope


def read_seat_scope(connection):
    row = connection.execute('SELECT show_id, edition_id FROM seat_scope WHERE singleton = 1').fetchone()
    if row is None:
        raise missing('seat scope')
    return SeatScope(row['show_id'], row['edition_id'])


def accept_proof(connection, data):
    fields(data, 'proof')
    proof = decode_proof(data['proof'])
    read_seat_scope(connection).require(proof.show_id, proof.edition_id)
    payload = json_text(encode_proof(proof))
    row = connection.execute(
        'SELECT payload FROM accepted_proofs WHERE proof_id = ?', (proof.proof_id,)
    ).fetchone()
    if row is None:
        connection.execute('INSERT INTO accepted_proofs(proof_id, payload) VALUES (?, ?)', (proof.proof_id, payload))
    elif row['payload'] != payload:
        raise conflict('proof_id has already been accepted with different material')
    return {'status': 'accepted', 'proof_id': proof.proof_id, 'show_id': proof.show_id, 'edition_id': proof.edition_id}


def read_accepted_proof(connection, proof_id):
    row = connection.execute('SELECT payload FROM accepted_proofs WHERE proof_id = ?', (proof_id,)).fetchone()
    if row is None:
        raise missing('accepted proof')
    return decode_proof(json.loads(row['payload']))


def list_accepted_proofs(connection):
    rows = connection.execute('SELECT payload FROM accepted_proofs ORDER BY arrival')
    return tuple(decode_proof(json.loads(row['payload'])) for row in rows)
