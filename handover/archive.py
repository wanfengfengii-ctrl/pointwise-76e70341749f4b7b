import json
from dataclasses import dataclass

from handover.exceptions import UnplayedReview
from handover.reconcile import VerifiedPlayEntry
from screening_runtime import conflict, identifier, json_text, missing


SCHEMA = '''
CREATE TABLE IF NOT EXISTS close_books (
    book_id TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
'''


@dataclass(frozen=True)
class CloseBook:
    book_id: str
    show_id: str
    edition_id: str
    played: tuple[VerifiedPlayEntry, ...]
    unplayed: tuple[UnplayedReview, ...]

    def as_dict(self):
        return {
            'book_id': self.book_id,
            'show_id': self.show_id,
            'edition_id': self.edition_id,
            'played': [entry.as_dict() for entry in self.played],
            'unplayed': [review.as_dict() for review in self.unplayed],
        }


def find_close_book(connection, book_id):
    row = connection.execute('SELECT payload FROM close_books WHERE book_id = ?', (book_id,)).fetchone()
    return None if row is None else json.loads(row['payload'])


def require_book_show(book, show_id):
    if book['show_id'] != show_id:
        raise conflict('book_id is already sealed for another show')
    return book


def save_close_book(connection, book: CloseBook):
    saved = find_close_book(connection, book.book_id)
    if saved is not None:
        return require_book_show(saved, book.show_id)
    payload = book.as_dict()
    connection.execute('INSERT INTO close_books VALUES (?, ?)', (book.book_id, json_text(payload)))
    return payload


def get_close(connection, book_id):
    saved = find_close_book(connection, identifier(book_id, 'book_id'))
    if saved is None:
        raise missing('close book')
    return saved
