from dataclasses import dataclass
from http.client import HTTPException

from proof.alignment import parse_rational
from proof.dispatch import decode_proof, encode_proof
from proof.issues import get_proof
from screening_runtime import ApiError, fields, integer, invalid, request_json


@dataclass(frozen=True)
class ShowEvidence:
    show_id: str
    edition_id: str
    accepted: dict
    receipts: tuple[dict, ...]
    attempts: dict


def incomplete(message):
    return ApiError(503, 'source_incomplete', message)


def _validate_receipt(receipt, expected_sequence, accepted, seen):
    fields(
        receipt, 'proof_id', 'show_id', 'edition_id', 'segment_id', 'revision_id',
        'text', 'sequence', 'local_beat', 'film_span',
    )
    proof_id = receipt['proof_id']
    if not isinstance(proof_id, str) or proof_id not in accepted or proof_id in seen:
        raise invalid('receipt must identify one previously accepted proof')
    if integer(receipt['sequence'], 'sequence') != expected_sequence:
        raise invalid('receipt sequence is incomplete or unordered')
    integer(receipt['local_beat'], 'local_beat')
    span = receipt['film_span']
    if span is not None:
        if not isinstance(span, list) or len(span) != 2:
            raise invalid('receipt interval must contain two endpoints')
        start, end = (parse_rational(value, 'film_span') for value in span)
        if not start < end:
            raise invalid('receipt interval must be nonempty')
    seen.add(proof_id)


def _parse_snapshot(data, show_id, edition_id):
    fields(
        data, 'version', 'complete', 'show_id', 'edition_id', 'accepted_count',
        'receipt_count', 'accepted', 'receipts', 'attempts',
    )
    if integer(data['version'], 'version') != 1 or data['complete'] is not True:
        raise invalid('snapshot is not complete')
    if (data['show_id'], data['edition_id']) != (show_id, edition_id):
        raise invalid('snapshot scope does not match the screening')
    for name in ('accepted', 'receipts', 'attempts'):
        if not isinstance(data[name], list):
            raise invalid(f'{name} must be an array')
    if integer(data['accepted_count'], 'accepted_count') != len(data['accepted']):
        raise invalid('accepted count does not match the snapshot')
    if integer(data['receipt_count'], 'receipt_count') != len(data['receipts']):
        raise invalid('receipt count does not match the snapshot')

    accepted = {}
    for raw in data['accepted']:
        proof = decode_proof(raw)
        if (proof.show_id, proof.edition_id) != (show_id, edition_id) or proof.proof_id in accepted:
            raise invalid('snapshot contains a duplicate or foreign proof')
        accepted[proof.proof_id] = encode_proof(proof)

    seen = set()
    receipts = tuple(data['receipts'])
    for sequence, receipt in enumerate(receipts, start=1):
        _validate_receipt(receipt, sequence, accepted, seen)

    attempts = {}
    for attempt in data['attempts']:
        fields(attempt, 'proof_id', 'local_beat', 'status')
        proof_id = attempt['proof_id']
        if not isinstance(proof_id, str) or proof_id not in accepted or proof_id in seen or proof_id in attempts:
            raise invalid('invalid attempt reference in snapshot')
        integer(attempt['local_beat'], 'local_beat')
        if attempt['status'] not in ('wait', 'evidence_conflict'):
            raise invalid('invalid review status in snapshot')
        attempts[proof_id] = attempt
    return ShowEvidence(show_id, edition_id, accepted, receipts, attempts)


def read_show_evidence(seat_origin, show_id, edition_id):
    if seat_origin is None:
        raise ApiError(503, 'source_unavailable', 'playback seat is not configured')
    try:
        status, data = request_json(seat_origin, '/show_snapshot', {'show_id': show_id})
    except (OSError, HTTPException) as error:
        raise ApiError(503, 'source_unavailable', 'playback seat could not be reached') from error
    except (ValueError, UnicodeError) as error:
        raise incomplete('playback seat returned an unreadable snapshot') from error
    if status >= 500:
        raise ApiError(503, 'source_unavailable', 'playback seat could not provide its snapshot')
    if status != 200:
        raise incomplete('playback seat refused the requested show snapshot')
    try:
        return _parse_snapshot(data, show_id, edition_id)
    except ApiError as error:
        raise incomplete(f'invalid playback snapshot: {error}') from error


def read_frozen_origin(connection, proof_id):
    try:
        return encode_proof(get_proof(connection, proof_id))
    except ApiError as error:
        raise incomplete(f'frozen origin cannot be read for {proof_id}') from error
