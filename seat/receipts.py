import json
from dataclasses import dataclass

from screening_runtime import json_text


SCHEMA = '''
CREATE TABLE IF NOT EXISTS first_plays (
    sequence INTEGER PRIMARY KEY,
    proof_id TEXT NOT NULL UNIQUE REFERENCES accepted_proofs(proof_id),
    played_material TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class PlayReceipt:
    sequence: int
    proof_id: str
    show_id: str
    edition_id: str
    segment_id: str
    revision_id: str
    text: str
    local_beat: int
    film_span: tuple[str, str] | None

    def as_dict(self):
        return {
            'sequence': self.sequence,
            'proof_id': self.proof_id,
            'show_id': self.show_id,
            'edition_id': self.edition_id,
            'segment_id': self.segment_id,
            'revision_id': self.revision_id,
            'text': self.text,
            'local_beat': self.local_beat,
            'film_span': list(self.film_span) if self.film_span is not None else None,
        }


def _read_row(row):
    material = json.loads(row['played_material'])
    if material['film_span'] is not None:
        material['film_span'] = tuple(material['film_span'])
    return PlayReceipt(row['sequence'], row['proof_id'], **material)


def get_first_receipt(connection, proof_id):
    row = connection.execute('SELECT * FROM first_plays WHERE proof_id = ?', (proof_id,)).fetchone()
    return None if row is None else _read_row(row)


def record_first_play(
    connection, *, proof_id, show_id, edition_id, segment_id, revision_id, text, local_beat, film_span,
):
    material = {
        'show_id': show_id,
        'edition_id': edition_id,
        'segment_id': segment_id,
        'revision_id': revision_id,
        'text': text,
        'local_beat': local_beat,
        'film_span': film_span,
    }
    cursor = connection.execute(
        'INSERT INTO first_plays(proof_id, played_material) VALUES (?, ?)', (proof_id, json_text(material))
    )
    return PlayReceipt(cursor.lastrowid, proof_id, **material)


def list_played_receipts(connection):
    return tuple(_read_row(row) for row in connection.execute('SELECT * FROM first_plays ORDER BY sequence'))
