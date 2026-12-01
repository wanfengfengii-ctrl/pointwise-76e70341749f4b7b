from screening_runtime import fields, identifier, integer
from seat.eligibility import decide_play
from seat.intake import read_accepted_proof
from seat.ledger import AttemptOutcome, record_attempt
from seat.markers import list_markers
from seat.receipts import get_first_receipt, record_first_play


def play(connection, data):
    fields(data, 'proof_id', 'local_beat')
    proof_id = identifier(data['proof_id'], 'proof_id')
    local_beat = integer(data['local_beat'], 'local_beat')
    receipt = get_first_receipt(connection, proof_id)
    if receipt is not None:
        return {'status': 'played', 'receipt': receipt.as_dict()}

    proof = read_accepted_proof(connection, proof_id)
    decision = decide_play(proof, list_markers(connection), local_beat)
    if decision.status != 'eligible':
        record_attempt(connection, AttemptOutcome(proof_id, local_beat, decision.status))
        return {'status': decision.status, 'proof_id': proof_id, 'local_beat': local_beat}

    film_span = None
    if decision.film_span is not None:
        start, end = decision.film_span
        film_span = (str(start), str(end))
    receipt = record_first_play(
        connection, proof_id=proof_id, show_id=proof.show_id, edition_id=proof.edition_id,
        segment_id=proof.segment_id, revision_id=proof.revision_id, text=proof.text,
        local_beat=local_beat, film_span=film_span,
    )
    return {'status': 'played', 'receipt': receipt.as_dict()}
