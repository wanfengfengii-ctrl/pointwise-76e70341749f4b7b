from dataclasses import dataclass

from film.screenings import Screening, read_screening
from narration.revisions import ScriptRevision
from narration.scripts import get_script_revision
from proof.alignment import AffineRelation, normalize_candidates
from proof.gaps import FilmGap, derive_gaps
from screening_runtime import fields, identifier


@dataclass(frozen=True)
class ProofDraft:
    proof_id: str
    screening: Screening
    revision: ScriptRevision
    gaps: tuple[FilmGap, ...]
    candidates: tuple[AffineRelation, ...]


def prepare_proof(connection, data):
    fields(data, 'proof_id', 'show_id', 'segment_id', 'revision_id', 'candidates')
    proof_id = identifier(data['proof_id'], 'proof_id')
    show_id = identifier(data['show_id'], 'show_id')
    screening = read_screening(connection, show_id)
    revision = get_script_revision(connection, data['segment_id'], data['revision_id'])
    candidates = normalize_candidates(data['candidates'])
    edition = screening.edition
    return ProofDraft(proof_id, screening, revision, derive_gaps(edition.timebase, edition.dialogue), candidates)
