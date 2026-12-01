import json

from proof.dispatch import decode_proof, encode_proof, freeze_envelope
from proof.planning import prepare_proof
from screening_runtime import conflict, identifier, json_text, missing


SCHEMA = '''
CREATE TABLE IF NOT EXISTS issued_proofs (
    proof_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
'''


def issue_proof(connection, data):
    proof = freeze_envelope(prepare_proof(connection, data))
    payload = json_text(encode_proof(proof))
    row = connection.execute(
        'SELECT payload FROM issued_proofs WHERE proof_id = ?', (proof.proof_id,)
    ).fetchone()
    if row is None:
        connection.execute('INSERT INTO issued_proofs VALUES (?, ?)', (proof.proof_id, payload))
    elif row['payload'] != payload:
        raise conflict('proof_id already identifies different frozen material')
    return proof


def get_proof(connection, proof_id):
    proof_id = identifier(proof_id, 'proof_id')
    row = connection.execute('SELECT payload FROM issued_proofs WHERE proof_id = ?', (proof_id,)).fetchone()
    if row is None:
        raise missing('proof')
    return decode_proof(json.loads(row['payload']))
