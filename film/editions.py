import json
from dataclasses import dataclass

from film.dialogue import DialogueSpan
from film.timebase import FilmTimebase
from screening_runtime import conflict, json_text, missing


SCHEMA = '''
CREATE TABLE IF NOT EXISTS editions (
    edition_id TEXT PRIMARY KEY,
    definition TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class Edition:
    edition_id: str
    timebase: FilmTimebase
    dialogue: tuple[DialogueSpan, ...]

    def as_dict(self):
        return {
            'edition_id': self.edition_id,
            'total_beats': self.timebase.total_beats,
            'dialogue': [[span.start, span.end] for span in self.dialogue],
        }


def save_edition(connection, edition: Edition):
    payload = json_text(edition.as_dict())
    row = connection.execute(
        'SELECT definition FROM editions WHERE edition_id = ?', (edition.edition_id,)
    ).fetchone()
    if row is None:
        connection.execute('INSERT INTO editions VALUES (?, ?)', (edition.edition_id, payload))
    elif row['definition'] != payload:
        raise conflict('edition_id already identifies another film definition')
    return edition


def read_edition(connection, edition_id):
    row = connection.execute('SELECT definition FROM editions WHERE edition_id = ?', (edition_id,)).fetchone()
    if row is None:
        raise missing('edition')
    data = json.loads(row['definition'])
    return Edition(
        edition_id,
        FilmTimebase(data['total_beats']),
        tuple(DialogueSpan(start, end) for start, end in data['dialogue']),
    )
