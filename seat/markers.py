import json
from dataclasses import dataclass
from fractions import Fraction

from proof.alignment import parse_rational
from screening_runtime import conflict, fields, identifier, integer, json_text
from seat.intake import read_seat_scope


SCHEMA = '''
CREATE TABLE IF NOT EXISTS sync_markers (
    arrival INTEGER PRIMARY KEY,
    marker_id TEXT NOT NULL UNIQUE,
    payload TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class SyncMarker:
    marker_id: str
    show_id: str
    edition_id: str
    local_beat: int
    film_beat: Fraction

    def as_dict(self):
        return {
            'marker_id': self.marker_id,
            'show_id': self.show_id,
            'edition_id': self.edition_id,
            'local_beat': self.local_beat,
            'film_beat': str(self.film_beat),
        }


def _parse(data):
    fields(data, 'marker_id', 'show_id', 'edition_id', 'local_beat', 'film_beat')
    return SyncMarker(
        identifier(data['marker_id'], 'marker_id'),
        identifier(data['show_id'], 'show_id'),
        identifier(data['edition_id'], 'edition_id'),
        integer(data['local_beat'], 'local_beat'),
        parse_rational(data['film_beat'], 'film_beat'),
    )


def accept_marker(connection, data):
    marker = _parse(data)
    read_seat_scope(connection).require(marker.show_id, marker.edition_id)
    payload = json_text(marker.as_dict())
    row = connection.execute(
        'SELECT payload FROM sync_markers WHERE marker_id = ?', (marker.marker_id,)
    ).fetchone()
    if row is None:
        connection.execute('INSERT INTO sync_markers(marker_id, payload) VALUES (?, ?)', (marker.marker_id, payload))
    elif row['payload'] != payload:
        raise conflict('marker_id already identifies another beat pair')
    return marker.as_dict()


def list_markers(connection):
    rows = connection.execute('SELECT payload FROM sync_markers ORDER BY arrival')
    return tuple(_parse(json.loads(row['payload'])) for row in rows)
