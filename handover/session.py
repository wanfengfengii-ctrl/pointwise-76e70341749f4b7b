from film.screenings import read_screening
from handover.archive import CloseBook, find_close_book, require_book_show, save_close_book
from handover.exceptions import build_unplayed_reviews
from handover.reconcile import reconcile_played
from handover.sources import read_show_evidence
from screening_runtime import fields, identifier


def close_show(database, seat_origin, data):
    fields(data, 'show_id', 'book_id')
    show_id = identifier(data['show_id'], 'show_id')
    book_id = identifier(data['book_id'], 'book_id')
    with database.transaction() as connection:
        saved = find_close_book(connection, book_id)
        if saved is not None:
            return require_book_show(saved, show_id)
        screening = read_screening(connection, show_id)

    edition_id = screening.edition.edition_id
    evidence = read_show_evidence(seat_origin, show_id, edition_id)
    with database.transaction(write=True) as connection:
        saved = find_close_book(connection, book_id)
        if saved is not None:
            return require_book_show(saved, show_id)
        played = reconcile_played(connection, evidence)
        unplayed = build_unplayed_reviews(evidence, played)
        return save_close_book(connection, CloseBook(book_id, show_id, edition_id, played, unplayed))
