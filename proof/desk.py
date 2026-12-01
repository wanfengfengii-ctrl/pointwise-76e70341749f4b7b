import argparse
import json
from pathlib import Path

from film import editions, screenings
from handover import archive
from handover.session import close_show
from narration import revisions
from narration.scripts import put_script
from proof import issues
from proof.dispatch import encode_proof
from screening_runtime import ApiError, Database, fields, json_text, loopback_port, missing, serve


EXAMPLE = Path(__file__).resolve().parent.parent / 'examples' / 'screening.json'
SCHEMA = editions.SCHEMA + screenings.SCHEMA + revisions.SCHEMA + issues.SCHEMA + archive.SCHEMA


def _issue(connection, body):
    return encode_proof(issues.issue_proof(connection, body))


def _get_proof(connection, body):
    fields(body, 'proof_id')
    return encode_proof(issues.get_proof(connection, body['proof_id']))


def _get_close(connection, body):
    fields(body, 'book_id')
    return archive.get_close(connection, body['book_id'])


class ProofDesk:
    _routes = {
        '/put_film': (screenings.put_film, True),
        '/put_script': (put_script, True),
        '/issue_proof': (_issue, True),
        '/get_proof': (_get_proof, False),
        '/get_close': (_get_close, False),
    }

    def __init__(self, db_path, seat_origin=None):
        if seat_origin is not None:
            loopback_port(seat_origin)
        self.database = Database(db_path, SCHEMA)
        self.seat_origin = seat_origin

    def handle_request(self, path, body):
        if path == '/close_show':
            return close_show(self.database, self.seat_origin, body)
        route = self._routes.get(path)
        if route is None:
            raise missing('route')
        operation, write = route
        with self.database.transaction(write=write) as connection:
            return operation(connection, body)


def seed_examples(desk: ProofDesk):
    example = json.loads(EXAMPLE.read_text(encoding='utf-8'))
    with desk.database.transaction(write=True) as connection:
        film = screenings.put_film(connection, example['film'])
        script = put_script(connection, example['script'])
        proof = _issue(connection, example['proof'])
    return {'film': film, 'script': script, 'proof': proof}


def main():
    parser = argparse.ArgumentParser(description='Film edition, narration proof and handover desk')
    commands = parser.add_subparsers(dest='command', required=True)
    seed = commands.add_parser('seed')
    seed.add_argument('--db', required=True)
    run = commands.add_parser('serve')
    run.add_argument('--db', required=True)
    run.add_argument('--seat-url', required=True)
    run.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    try:
        if args.command == 'seed':
            print(json_text(seed_examples(ProofDesk(args.db))))
        else:
            serve(ProofDesk(args.db, args.seat_url), args.port)
    except (ApiError, ValueError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
