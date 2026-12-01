"""Playback-seat handling of actual-stop narration tickets."""
import json

from holds.tickets import HoldReceipt, HoldTicket, decode_hold
from screening_runtime import ApiError, conflict, fields, invalid, json_text
from seat.intake import read_seat_scope


SCHEMA = '''
CREATE TABLE IF NOT EXISTS seat_holds (
    hold_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS seat_hold_receipts (
    hold_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
'''

ACTIONS = ('play', 'read', 'decline')


def _stored_ticket(connection, hold_id):
    row = connection.execute('SELECT payload FROM seat_holds WHERE hold_id = ?', (hold_id,)).fetchone()
    return None if row is None else decode_hold(json.loads(row['payload']))


def _store_ticket(connection, ticket: HoldTicket):
    connection.execute(
        'INSERT INTO seat_holds(hold_id, payload) VALUES (?, ?)',
        (ticket.hold_id, json_text(ticket.as_dict())),
    )


def _receipt(connection, hold_id):
    row = connection.execute(
        'SELECT payload FROM seat_hold_receipts WHERE hold_id = ?', (hold_id,)
    ).fetchone()
    if row is None:
        return None
    data = json.loads(row['payload'])
    return HoldReceipt(**{**data, 'start_beat': data.get('start_beat'), 'end_beat': data.get('end_beat')})


def _store_receipt(connection, receipt: HoldReceipt):
    connection.execute(
        'INSERT INTO seat_hold_receipts(hold_id, payload) VALUES (?, ?)',
        (receipt.hold_id, json_text(receipt.as_dict())),
    )


def _result(status, receipt):
    return {'status': status, 'receipt': receipt.as_dict()}


def handle_hold(connection, *, live_beat, data):
    fields(data, 'hold', 'action')
    ticket = decode_hold(data['hold'])
    action = data['action']
    if action not in ACTIONS:
        raise invalid('action must be play, read or decline')

    scope = read_seat_scope(connection)
    if (ticket.show_id, ticket.edition_id) != (scope.show_id, scope.edition_id):
        raise ApiError(409, 'scope_mismatch', 'hold ticket does not belong to this seat show and edition')

    stored = _stored_ticket(connection, ticket.hold_id)
    if stored is not None and stored != ticket:
        raise conflict('hold_id was already handled with different material')

    receipt = _receipt(connection, ticket.hold_id)
    if action == 'read':
        if receipt is None:
            return {'status': 'pending', 'show_id': ticket.show_id, 'hold_id': ticket.hold_id}
        return _result(receipt.status, receipt)

    if receipt is not None:
        if receipt.status == 'played' and action == 'play':
            return _result('played', receipt)
        if receipt.status == 'declined' and action == 'decline':
            return _result('declined', receipt)
        raise conflict('hold has already reached a different terminal state')

    if action == 'decline':
        if ticket.policy != 'terminal':
            raise conflict('decline is only available under the terminal policy')
        _store_ticket(connection, ticket)
        declined = HoldReceipt(
            'declined', ticket.show_id, ticket.edition_id, ticket.hold_id,
            ticket.segment_id, ticket.revision_id,
        )
        _store_receipt(connection, declined)
        return _result('declined', declined)

    start = live_beat
    end = start + ticket.duration
    if ticket.policy == 'deadline' and end > ticket.deadline_beat:
        raise conflict('the reading cannot finish by the deadline beat')
    _store_ticket(connection, ticket)
    played = HoldReceipt(
        'played', ticket.show_id, ticket.edition_id, ticket.hold_id,
        ticket.segment_id, ticket.revision_id, start, end,
    )
    _store_receipt(connection, played)
    return _result('played', played)
