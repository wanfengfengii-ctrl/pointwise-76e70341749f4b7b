from narration.rehearsal import preflight_revision
from narration.revisions import ScriptRevision, read_revision, save_revision
from screening_runtime import fields, identifier


def put_script(connection, data):
    fields(data, 'segment_id', 'revision_id', 'text', 'duration')
    segment_id = identifier(data['segment_id'], 'segment_id')
    revision_id = identifier(data['revision_id'], 'revision_id')
    reading = preflight_revision(data['text'], data['duration'])
    revision = ScriptRevision(segment_id, revision_id, reading.text, reading.duration)
    return save_revision(connection, revision).as_dict()


def get_script_revision(connection, segment_id, revision_id):
    return read_revision(
        connection, identifier(segment_id, 'segment_id'), identifier(revision_id, 'revision_id')
    )
