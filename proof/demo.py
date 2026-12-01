from pathlib import Path
from tempfile import TemporaryDirectory

from proof.desk import ProofDesk, seed_examples
from screening_runtime import json_text, request_json, running_server
from seat.service import SeatService


def _call(origin, endpoint, body):
    status, result = request_json(origin, endpoint, body)
    if status != 200:
        raise RuntimeError(f'{endpoint} returned HTTP {status}: {result}')
    return result


def main():
    with TemporaryDirectory(prefix='narration-demo-') as directory:
        root = Path(directory)
        desk_path = root / 'desk.sqlite3'
        seat_path = root / 'seat.sqlite3'
        sample = seed_examples(ProofDesk(desk_path))
        film = sample['film']
        show_id = film['show_id']
        edition_id = film['edition_id']
        proof_id = sample['proof']['proof_id']
        play_request = {'proof_id': proof_id, 'local_beat': 4}
        marker = {
            'marker_id': 'opening-slate', 'show_id': show_id, 'edition_id': edition_id,
            'local_beat': 1, 'film_beat': 5,
        }
        seat = SeatService(seat_path, show_id, edition_id)
        with running_server(seat) as seat_url:
            desk = ProofDesk(desk_path, seat_url)
            with running_server(desk) as desk_url:
                proof = _call(desk_url, '/get_proof', {'proof_id': proof_id})
                _call(seat_url, '/accept_proof', {'proof': proof})
            before = _call(seat_url, '/play', play_request)
            _call(seat_url, '/accept_marker', marker)
            after = _call(seat_url, '/play', play_request)

        reopened_seat = SeatService(seat_path, show_id, edition_id)
        with running_server(reopened_seat) as seat_url:
            replay = _call(seat_url, '/play', {'proof_id': proof_id, 'local_beat': 20})
            with running_server(ProofDesk(desk_path, seat_url)) as desk_url:
                close = _call(desk_url, '/close_show', {'show_id': show_id, 'book_id': 'evening-book'})
                archive = _call(desk_url, '/get_close', {'book_id': 'evening-book'})

        actual = {
            'before': before['status'],
            'after': after['status'],
            'film_span': after.get('receipt', {}).get('film_span'),
            'same_receipt_after_reopen': replay == after,
        }
        expected = {
            'before': 'wait', 'after': 'played', 'film_span': ['8', '10'], 'same_receipt_after_reopen': True,
        }
        downstream_actual = {
            'played_ids': [entry['receipt']['proof_id'] for entry in close['played']],
            'origins': [entry['origin']['revision_id'] for entry in close['played']],
            'unplayed_count': len(close['unplayed']),
            'same_archive': archive == close,
        }
        downstream_expected = {
            'played_ids': ['opening'], 'origins': ['r1'], 'unplayed_count': 0, 'same_archive': True,
        }
        if actual != expected or downstream_actual != downstream_expected:
            raise RuntimeError(f'unexpected playback or handover result: {actual}, {downstream_actual}')
        print('POINTWISE_SCENARIO ' + json_text({
            'case_id': 'v6.late_safe',
            'input': {'gaps': proof['gaps'], 'candidates': proof['candidates'], 'duration': proof['duration'],
                      'play': play_request, 'late_marker': marker},
            'expected': expected,
            'actual': actual,
            'downstream_expected': downstream_expected,
            'downstream_actual': downstream_actual,
            'code_paths': ['proof/dispatch.py', 'seat/eligibility.py', 'seat/playback.py', 'handover/session.py'],
            'oracle': 'At local [4,6), 2t gives [8,12) and t+4 gives [8,10). At local 1 only t+4 gives 5. One original receipt therefore belongs in the book.',
        }))


if __name__ == '__main__':
    main()
