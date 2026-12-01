from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from proof.desk import ProofDesk, seed_examples
from screening_runtime import request_json, running_server
from seat.service import SeatService


SHOW = 'riverside'
EDITION = 'riverside-cut'


def film(**changes):
    return {'show_id': SHOW, 'edition_id': EDITION, 'total_beats': 16,
            'dialogue': [[0, 8], [10, 16]], **changes}


def script(**changes):
    return {'segment_id': 'lantern', 'revision_id': 'r1', 'text': '一盏纸灯映在河面上。',
            'duration': 2, **changes}


def issue(proof_id, **changes):
    return {'proof_id': proof_id, 'show_id': SHOW, 'segment_id': 'lantern', 'revision_id': 'r1',
            'candidates': [{'a': 1, 'b': 4}], **changes}


def marker(marker_id, local_beat, film_beat, **changes):
    return {'marker_id': marker_id, 'show_id': SHOW, 'edition_id': EDITION,
            'local_beat': local_beat, 'film_beat': film_beat, **changes}


class LivePair:
    def __init__(self, *, seed=True, clock=None, policy=None, hold_budget=None):
        self.has_seed = seed
        self.clock = clock
        self.policy = policy
        self.hold_budget = hold_budget
        self.desk_context = None
        self.seat_context = None
        self.seat_port = 0
        self.desk_port = 0

    def __enter__(self):
        self.directory = TemporaryDirectory(prefix='narration-test-')
        root = Path(self.directory.name)
        self.desk_path = root / 'desk.sqlite3'
        self.seat_path = root / 'seat.sqlite3'
        try:
            self.start_seat()
            self.start_desk()
            if self.has_seed:
                self.seed = seed_examples(self.desk_app)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        drop = getattr(self, '_drop_context', None)
        if drop is not None:
            drop.__exit__(None, None, None)
            self._drop_context = None
            self.seat_context = None
        try:
            self.stop_desk()
        finally:
            try:
                self.stop_seat()
            finally:
                self.directory.cleanup()

    def start_desk(self):
        self.desk_app = ProofDesk(
            self.desk_path, self.seat_url, clock=self.clock, policy=self.policy,
            hold_budget=self.hold_budget,
        )
        context = running_server(self.desk_app, self.desk_port)
        self.desk_url = context.__enter__()
        self.desk_context = context
        self.desk_port = int(self.desk_url.rsplit(':', 1)[1])

    def stop_desk(self):
        if self.desk_context is not None:
            self.desk_context.__exit__(None, None, None)
            self.desk_context = None

    def start_seat(self):
        self.seat_app = SeatService(self.seat_path, SHOW, EDITION, clock=self.clock)
        context = running_server(self.seat_app, self.seat_port)
        self.seat_url = context.__enter__()
        self.seat_context = context
        self.seat_port = int(self.seat_url.rsplit(':', 1)[1])

    def stop_seat(self):
        if self.seat_context is not None:
            self.seat_context.__exit__(None, None, None)
            self.seat_context = None

    def restart_seat(self):
        self.stop_seat()
        self.start_seat()

    def desk(self, endpoint, body):
        return request_json(self.desk_url, '/' + endpoint, body)

    def seat(self, endpoint, body):
        return request_json(self.seat_url, '/' + endpoint, body)

    def play(self, proof_id, local_beat):
        return self.seat('play', {'proof_id': proof_id, 'local_beat': local_beat})

    def snapshot(self):
        return self.seat('show_snapshot', {'show_id': SHOW})

    def close_book(self, book_id):
        return self.desk('close_show', {'show_id': SHOW, 'book_id': book_id})

    def open_hold(self, hold_id='lantern-hold', film_beat=9, segment_id='lantern', revision_id='r4', **changes):
        return self.desk('hold/open', {
            'show_id': SHOW, 'hold_id': hold_id, 'film_beat': film_beat,
            'segment_id': segment_id, 'revision_id': revision_id, **changes,
        })

    def seat_hold(self, hold, action):
        return self.seat('hold/seat', {'hold': hold, 'action': action})

    def resume_hold(self, hold_id='lantern-hold', receipt=None, **changes):
        body = {'show_id': SHOW, 'hold_id': hold_id, **changes}
        if receipt is not None:
            body['receipt'] = receipt
        return self.desk('hold/resume', body)

    def drop_first_seat_reply(self, path='/hold/seat'):
        """Rehost the seat behind a link that drops the first successful reply."""
        from hold_lab import running_link

        self.stop_seat()
        self.seat_app = SeatService(self.seat_path, SHOW, EDITION, clock=self.clock)
        self._drop_context = running_link(self.seat_app, drop_path=path)
        self.seat_url, self.drop_lost = self._drop_context.__enter__()
        self.seat_port = int(self.seat_url.rsplit(':', 1)[1])

    def close_drop_link(self):
        self._drop_context.__exit__(None, None, None)
        self._drop_context = None
        self.start_seat()


class ShowTest(TestCase):
    def ok(self, response):
        status, body = response
        self.assertEqual(status, 200, body)
        return body

    def error(self, response, status, code):
        actual_status, body = response
        self.assertEqual(actual_status, status, body)
        self.assertEqual(body['error'], code)
        return body

    def issue_and_accept(self, pair, proof_id, **changes):
        proof = self.ok(pair.desk('issue_proof', issue(proof_id, **changes)))
        self.ok(pair.seat('accept_proof', {'proof': proof}))
        return proof
