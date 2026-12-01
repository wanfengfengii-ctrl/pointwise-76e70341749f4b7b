"""Rehearse the HOLD.md actual-stop flow and print a machine-readable summary."""
from http.client import RemoteDisconnected
from pathlib import Path
from tempfile import TemporaryDirectory

from hold_lab import ManualClock, running_link
from proof.desk import ProofDesk
from screening_runtime import json_text, request_json, running_server
from seat.service import SeatService

SHOW, EDITION = 'riverside', 'riverside-cut'
FILM = {'show_id': SHOW, 'edition_id': EDITION, 'total_beats': 16, 'dialogue': [[0, 8], [10, 16]]}
SCRIPT = {
    'segment_id': 'lantern', 'revision_id': 'r4',
    'text': '一盏纸灯映在河面上。水纹向两侧散开。', 'duration': 4,
}
OPEN = {'show_id': SHOW, 'hold_id': 'lantern-hold', 'film_beat': 9,
        'segment_id': 'lantern', 'revision_id': 'r4'}


class Pair:
    def __init__(self, root, policy, clock):
        self.clock = clock
        self.desk = ProofDesk(root / f'{policy}-desk.sqlite3', policy=policy, hold_budget=8, clock=clock)
        self.seat = SeatService(root / f'{policy}-seat.sqlite3', SHOW, EDITION, clock=clock)
        self.desk.handle_request('/put_film', FILM)
        self.desk.handle_request('/put_script', SCRIPT)

    def refused_stop(self):
        try:
            self.desk.handle_request('/hold/open', {**OPEN, 'film_beat': 10})
        except Exception as error:  # noqa: BLE001 - we assert the documented status
            if getattr(error, 'status', None) != 400:
                raise RuntimeError(f'unexpected refusal: {error}') from error
            return 400
        raise RuntimeError('a stop outside the silent gap was accepted')

    def seat_hold(self, ticket, action):
        with running_server(self.seat) as origin:
            status, result = request_json(origin, '/hold/seat', {'hold': ticket, 'action': action})
        if status != 200:
            raise RuntimeError(f'hold/seat {action} returned {status}: {result}')
        return result

    def resume(self, receipt=None):
        body = {'show_id': SHOW, 'hold_id': 'lantern-hold'}
        if receipt is not None:
            body['receipt'] = receipt
        return self.desk.handle_request('/hold/resume', body)


def rehearse_deadline(root):
    clock = ManualClock(100)
    pair = Pair(root, 'deadline', clock)
    refused = pair.refused_stop()
    ticket = pair.desk.handle_request('/hold/open', OPEN)

    clock.advance_to(103)
    pair.desk = ProofDesk(root / 'deadline-desk.sqlite3', policy='deadline', hold_budget=8, clock=clock)
    with running_link(pair.seat, drop_path='/hold/seat') as (origin, lost):
        try:
            request_json(origin, '/hold/seat', {'hold': ticket, 'action': 'play'})
        except RemoteDisconnected:
            pass
        else:
            raise RuntimeError('the first play reply was not dropped')
        if not lost.is_set():
            raise RuntimeError('the play request was not handled before the drop')
    played = pair.seat_hold(ticket, 'play')

    clock.advance_to(104)
    wait = pair.resume()
    clock.advance_to(108)
    resumed = pair.resume()
    replay = pair.seat_hold(ticket, 'play')
    return {
        'refused_stop': refused,
        'ticket': {k: ticket[k] for k in ('film_beat', 'held_beat', 'deadline_beat')},
        'played': played['receipt'],
        'wait_at_104': wait['status'],
        'resumed': resumed['status'],
        'resumed_receipt': resumed.get('receipt'),
        'replay_matches': replay == played,
    }


def rehearse_terminal(root):
    clock = ManualClock(100)
    pair = Pair(root, 'terminal', clock)
    ticket = pair.desk.handle_request('/hold/open', OPEN)
    clock.advance_to(103)
    played = pair.seat_hold(ticket, 'play')
    clock.advance_to(108)
    no_receipt = pair.resume()
    resumed = pair.resume(played['receipt'])
    return {
        'ticket': {k: ticket[k] for k in ('film_beat', 'held_beat', 'deadline_beat')},
        'played': played['receipt'],
        'wait_without_receipt': no_receipt['status'],
        'resumed': resumed['status'],
        'resumed_receipt': resumed.get('receipt'),
    }


def main():
    with TemporaryDirectory(prefix='narration-hold-') as directory:
        root = Path(directory)
        report = {'deadline': rehearse_deadline(root), 'terminal': rehearse_terminal(root)}
    print('POINTWISE_HOLD ' + json_text(report))


if __name__ == '__main__':
    main()
