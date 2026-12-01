"""Frozen actual-stop material shared by the control desk and the playback seat."""
from dataclasses import dataclass

from screening_runtime import fields, identifier, integer, invalid

POLICIES = ('deadline', 'terminal')

# The complete actual-stop ticket as delivered to the playback seat.
ENVELOPE_FIELDS = (
    'show_id', 'hold_id', 'edition_id', 'film_beat', 'segment_id', 'revision_id',
    'text', 'duration', 'held_beat', 'policy', 'deadline_beat',
)


@dataclass(frozen=True)
class HoldTicket:
    hold_id: str
    show_id: str
    edition_id: str
    film_beat: int
    segment_id: str
    revision_id: str
    text: str
    duration: int
    held_beat: int
    policy: str
    deadline_beat: int | None

    def as_dict(self):
        return {
            'show_id': self.show_id,
            'hold_id': self.hold_id,
            'edition_id': self.edition_id,
            'film_beat': self.film_beat,
            'segment_id': self.segment_id,
            'revision_id': self.revision_id,
            'text': self.text,
            'duration': self.duration,
            'held_beat': self.held_beat,
            'policy': self.policy,
            'deadline_beat': self.deadline_beat,
        }

    def identity(self):
        return (self.show_id, self.edition_id, self.hold_id, self.segment_id, self.revision_id)


def decode_hold(data):
    fields(data, *ENVELOPE_FIELDS)
    hold_id = identifier(data['hold_id'], 'hold_id')
    show_id = identifier(data['show_id'], 'show_id')
    edition_id = identifier(data['edition_id'], 'edition_id')
    segment_id = identifier(data['segment_id'], 'segment_id')
    revision_id = identifier(data['revision_id'], 'revision_id')
    if not isinstance(data['text'], str) or not data['text'].strip():
        raise invalid('hold text must contain a spoken passage')
    duration = integer(data['duration'], 'duration')
    if duration <= 0:
        raise invalid('duration must be a positive number of local beats')
    film_beat = integer(data['film_beat'], 'film_beat')
    held_beat = integer(data['held_beat'], 'held_beat')
    if data['policy'] not in POLICIES:
        raise invalid('policy must be deadline or terminal')
    if data['policy'] == 'deadline':
        deadline = integer(data['deadline_beat'], 'deadline_beat')
        if deadline < held_beat:
            raise invalid('deadline_beat cannot precede the hold beat')
    else:
        if data['deadline_beat'] is not None:
            raise invalid('terminal holds must not carry a deadline_beat')
        deadline = None
    return HoldTicket(
        hold_id, show_id, edition_id, film_beat, segment_id, revision_id,
        data['text'], duration, held_beat, data['policy'], deadline,
    )


def encode_hold(ticket: HoldTicket):
    return ticket.as_dict()


# --- seat receipts -------------------------------------------------------

PLAYED_FIELDS = (
    'status', 'show_id', 'edition_id', 'hold_id', 'segment_id', 'revision_id',
    'start_beat', 'end_beat',
)
DECLINED_FIELDS = ('status', 'show_id', 'edition_id', 'hold_id', 'segment_id', 'revision_id')


@dataclass(frozen=True)
class HoldReceipt:
    status: str
    show_id: str
    edition_id: str
    hold_id: str
    segment_id: str
    revision_id: str
    start_beat: int | None = None
    end_beat: int | None = None

    def as_dict(self):
        result = {
            'status': self.status,
            'show_id': self.show_id,
            'edition_id': self.edition_id,
            'hold_id': self.hold_id,
            'segment_id': self.segment_id,
            'revision_id': self.revision_id,
        }
        if self.status == 'played':
            result['start_beat'] = self.start_beat
            result['end_beat'] = self.end_beat
        return result

    def identity(self):
        return (self.show_id, self.edition_id, self.hold_id, self.segment_id, self.revision_id)


def decode_receipt(data):
    if not isinstance(data, dict) or data.get('status') not in ('played', 'declined'):
        raise invalid('seat receipt must have a played or declined status')
    if data['status'] == 'played':
        fields(data, *PLAYED_FIELDS)
        start = integer(data['start_beat'], 'start_beat')
        end = integer(data['end_beat'], 'end_beat')
        if not start < end:
            raise invalid('receipt interval must be nonempty')
        return HoldReceipt(
            'played', identifier(data['show_id'], 'show_id'), identifier(data['edition_id'], 'edition_id'),
            identifier(data['hold_id'], 'hold_id'), identifier(data['segment_id'], 'segment_id'),
            identifier(data['revision_id'], 'revision_id'), start, end,
        )
    fields(data, *DECLINED_FIELDS)
    return HoldReceipt(
        'declined', identifier(data['show_id'], 'show_id'), identifier(data['edition_id'], 'edition_id'),
        identifier(data['hold_id'], 'hold_id'), identifier(data['segment_id'], 'segment_id'),
        identifier(data['revision_id'], 'revision_id'),
    )
