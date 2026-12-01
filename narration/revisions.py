import json
from dataclasses import dataclass

from narration.duration import LocalDuration, parse_local_duration
from screening_runtime import conflict, json_text, missing


SCHEMA = '''
CREATE TABLE IF NOT EXISTS script_revisions (
    segment_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (segment_id, revision_id)
);
'''


@dataclass(frozen=True)
class ScriptRevision:
    segment_id: str
    revision_id: str
    text: str
    duration: LocalDuration

    def as_dict(self):
        return {
            'segment_id': self.segment_id,
            'revision_id': self.revision_id,
            'text': self.text,
            'duration': self.duration.beats,
        }


def save_revision(connection, revision: ScriptRevision):
    identity = (revision.segment_id, revision.revision_id)
    payload = json_text(revision.as_dict())
    row = connection.execute(
        'SELECT payload FROM script_revisions WHERE segment_id = ? AND revision_id = ?', identity
    ).fetchone()
    if row is None:
        connection.execute('INSERT INTO script_revisions VALUES (?, ?, ?)', (*identity, payload))
    elif row['payload'] != payload:
        raise conflict('revision_id already identifies different rehearsal material for this segment')
    return revision


def read_revision(connection, segment_id, revision_id):
    row = connection.execute(
        'SELECT payload FROM script_revisions WHERE segment_id = ? AND revision_id = ?',
        (segment_id, revision_id),
    ).fetchone()
    if row is None:
        raise missing('script revision')
    data = json.loads(row['payload'])
    return ScriptRevision(segment_id, revision_id, data['text'], parse_local_duration(data['duration']))
