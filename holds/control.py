"""Control-desk side of the actual-stop narration flow (open and resume)."""
import json
from dataclasses import dataclass

from film.screenings import read_screening
from holds.tickets import HoldTicket, decode_hold, decode_receipt, encode_hold
from narration.scripts import get_script_revision
from proof.gaps import derive_gaps
from screening_runtime import (
    conflict, fields, identifier, integer, invalid, json_text, missing,
)

SCHEMA = '''
CREATE TABLE IF NOT EXISTS hold_tickets (
    hold_id TEXT PRIMARY KEY,
    show_id TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS show_holds (
    show_id TEXT PRIMARY KEY,
    hold_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hold_resumes (
    hold_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class ResumeOutcome:
    status: str
    ticket: HoldTicket
    receipt: dict | None = None

    def as_dict(self):
        result = {'status': self.status}
        if self.receipt is not None:
            result['receipt'] = self.receipt
        return result


def _read_ticket(connection, hold_id):
    row = connection.execute(
        'SELECT payload FROM hold_tickets WHERE hold_id = ?', (hold_id,)
    ).fetchone()
    return None if row is None else decode_hold(json.loads(row['payload']))


def _silent_gap(edition, film_beat):
    for gap in derive_gaps(edition.timebase, edition.dialogue):
        if gap.start <= film_beat < gap.end:
            return gap
    raise invalid('film_beat must lie inside a silent half-open gap')


def open_hold(connection, *, live_beat, policy, budget, data):
    fields(data, 'show_id', 'hold_id', 'film_beat', 'segment_id', 'revision_id')
    show_id = identifier(data['show_id'], 'show_id')
    hold_id = identifier(data['hold_id'], 'hold_id')
    film_beat = integer(data['film_beat'], 'film_beat')
    segment_id = identifier(data['segment_id'], 'segment_id')
    revision_id = identifier(data['revision_id'], 'revision_id')

    screening = read_screening(connection, show_id)
    _silent_gap(screening.edition, film_beat)

    existing = _read_ticket(connection, hold_id)
    if existing is not None:
        same = (
            existing.show_id == show_id
            and existing.film_beat == film_beat
            and existing.segment_id == segment_id
            and existing.revision_id == revision_id
        )
        if same:
            return encode_hold(existing)
        raise conflict('hold_id already identifies different frozen stop material')

    revision = get_script_revision(connection, segment_id, revision_id)

    opened = connection.execute(
        'SELECT hold_id FROM show_holds WHERE show_id = ?', (show_id,)
    ).fetchone()
    if opened is not None:
        raise conflict('this show has already opened a hold')

    deadline = live_beat + budget if policy == 'deadline' else None
    ticket = HoldTicket(
        hold_id=hold_id,
        show_id=show_id,
        edition_id=screening.edition.edition_id,
        film_beat=film_beat,
        segment_id=segment_id,
        revision_id=revision_id,
        text=revision.text,
        duration=revision.duration.beats,
        held_beat=live_beat,
        policy=policy,
        deadline_beat=deadline,
    )
    connection.execute(
        'INSERT INTO hold_tickets(hold_id, show_id, payload) VALUES (?, ?, ?)',
        (hold_id, show_id, json_text(encode_hold(ticket))),
    )
    connection.execute('INSERT INTO show_holds(show_id, hold_id) VALUES (?, ?)', (show_id, hold_id))
    return encode_hold(ticket)


def _load_hold_ticket(connection, show_id, hold_id):
    read_screening(connection, show_id)
    ticket = _read_ticket(connection, hold_id)
    if ticket is None:
        raise missing('hold')
    if ticket.show_id != show_id:
        raise conflict('hold does not belong to the requested show')
    return ticket


def _resume_receipt_ready(ticket, receipt, live_beat):
    if receipt is None:
        return False
    if receipt.identity() != ticket.identity():
        raise conflict('seat receipt does not belong to this hold')
    if receipt.status == 'declined':
        return True
    return live_beat >= receipt.end_beat


def resume_hold(connection, *, live_beat, policy, data):
    if not isinstance(data, dict) or not {'show_id', 'hold_id'} <= set(data) \
            or not set(data) <= {'show_id', 'hold_id', 'receipt'}:
        raise invalid('expected fields: show_id, hold_id, optional receipt')
    show_id = identifier(data['show_id'], 'show_id')
    hold_id = identifier(data['hold_id'], 'hold_id')
    ticket = _load_hold_ticket(connection, show_id, hold_id)
    if ticket.policy != policy:
        raise conflict('hold uses a resume policy this service does not apply')

    receipt = None if 'receipt' not in data else decode_receipt(data['receipt'])
    if receipt is not None and receipt.identity() != ticket.identity():
        raise conflict('seat receipt does not belong to this hold')

    saved = connection.execute(
        'SELECT payload FROM hold_resumes WHERE hold_id = ?', (hold_id,)
    ).fetchone()
    if saved is not None:
        return ResumeOutcome('resumed', ticket, json.loads(saved['payload']))

    if ticket.policy == 'deadline':
        # Any authorized first play must finish by the deadline, so at the
        # deadline beat the desk can resume safely even while offline.
        ready = live_beat >= ticket.deadline_beat
    else:
        ready = _resume_receipt_ready(ticket, receipt, live_beat)
    if not ready:
        return ResumeOutcome('wait', ticket)

    payload = {
        'show_id': ticket.show_id,
        'edition_id': ticket.edition_id,
        'hold_id': ticket.hold_id,
        'film_beat': ticket.film_beat,
        'resumed_beat': live_beat,
    }
    connection.execute(
        'INSERT INTO hold_resumes(hold_id, payload) VALUES (?, ?)', (hold_id, json_text(payload))
    )
    return ResumeOutcome('resumed', ticket, payload)
