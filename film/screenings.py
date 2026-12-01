from dataclasses import dataclass

from film.dialogue import normalize_dialogue
from film.editions import Edition, read_edition, save_edition
from film.timebase import FilmTimebase
from screening_runtime import conflict, fields, identifier, missing


SCHEMA = '''
CREATE TABLE IF NOT EXISTS screenings (
    show_id TEXT PRIMARY KEY,
    edition_id TEXT NOT NULL REFERENCES editions(edition_id)
);
'''


@dataclass(frozen=True)
class Screening:
    show_id: str
    edition: Edition

    def as_dict(self):
        return {'show_id': self.show_id, **self.edition.as_dict()}


def put_film(connection, data):
    fields(data, 'show_id', 'edition_id', 'total_beats', 'dialogue')
    show_id = identifier(data['show_id'], 'show_id')
    edition_id = identifier(data['edition_id'], 'edition_id')
    timebase = FilmTimebase(data['total_beats'])
    edition = Edition(edition_id, timebase, normalize_dialogue(timebase, data['dialogue']))
    save_edition(connection, edition)
    row = connection.execute('SELECT edition_id FROM screenings WHERE show_id = ?', (show_id,)).fetchone()
    if row is None:
        connection.execute('INSERT INTO screenings VALUES (?, ?)', (show_id, edition_id))
    elif row['edition_id'] != edition_id:
        raise conflict('show_id is already bound to a different edition')
    return Screening(show_id, edition).as_dict()


def read_screening(connection, show_id):
    row = connection.execute('SELECT edition_id FROM screenings WHERE show_id = ?', (show_id,)).fetchone()
    if row is None:
        raise missing('screening')
    return Screening(show_id, read_edition(connection, row['edition_id']))
