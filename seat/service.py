import argparse

from holds import config as hold_config
from screening_runtime import ApiError, Database, fields, identifier, missing, serve
from seat import holds, intake, ledger, markers, receipts
from seat.playback import play


SCHEMA = intake.SCHEMA + markers.SCHEMA + receipts.SCHEMA + ledger.SCHEMA + holds.SCHEMA


def _snapshot(connection, body):
    fields(body, 'show_id')
    show_id = identifier(body['show_id'], 'show_id')
    return ledger.read_show_snapshot(connection, show_id).as_dict()


class SeatService:
    _routes = {
        '/accept_proof': (intake.accept_proof, True),
        '/accept_marker': (markers.accept_marker, True),
        '/play': (play, True),
        '/show_snapshot': (_snapshot, False),
    }

    def __init__(self, db_path, show_id, edition_id, *, clock=None):
        self.database = Database(db_path, SCHEMA)
        self.clock = hold_config.resolve_clock(clock)
        with self.database.transaction(write=True) as connection:
            intake.bind_seat_scope(connection, show_id, edition_id)

    def handle_request(self, path, body):
        if path == '/hold/seat':
            live_beat = hold_config.read_beat(self.clock)
            with self.database.transaction(write=True) as connection:
                return holds.handle_hold(connection, live_beat=live_beat, data=body)
        route = self._routes.get(path)
        if route is None:
            raise missing('route')
        operation, write = route
        with self.database.transaction(write=write) as connection:
            return operation(connection, body)


def main():
    parser = argparse.ArgumentParser(description='Independent narration playback seat')
    parser.add_argument('--db', required=True)
    parser.add_argument('--show', required=True)
    parser.add_argument('--edition', required=True)
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args()
    try:
        serve(SeatService(args.db, args.show, args.edition), args.port)
    except ApiError as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
