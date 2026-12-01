import json
import sqlite3
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


def invalid(message):
    return ApiError(400, 'invalid_input', message)


def missing(resource):
    return ApiError(404, 'not_found', f'{resource} was not found')


def conflict(message):
    return ApiError(409, 'identity_conflict', message)


def fields(value, *names):
    if not isinstance(value, dict) or set(value) != set(names):
        raise invalid(f'expected fields: {", ".join(names)}')
    return value


def identifier(value, name):
    if not isinstance(value, str) or not value or value.strip() != value:
        raise invalid(f'{name} must be a nonempty identifier without surrounding spaces')
    return value


def integer(value, name):
    if type(value) is not int:
        raise invalid(f'{name} must be an integer')
    return value


def json_text(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


class Database:
    def __init__(self, path, schema):
        self.path = path
        with closing(self.connect()) as connection:
            connection.executescript('BEGIN IMMEDIATE;\n' + schema + '\nCOMMIT;')

    def connect(self):
        connection = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys = ON')
        return connection

    @contextmanager
    def transaction(self, *, write=False):
        with closing(self.connect()) as connection, connection:
            connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield connection


class JsonHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            result = self.server.application.handle_request(self.path, self.read_body())
        except ApiError as error:
            self.reply(error.status, {'error': error.code, 'message': str(error)})
            return
        except sqlite3.Error:
            self.reply(503, {'error': 'storage_unavailable', 'message': 'database operation failed'})
            return
        self.reply(200, result)

    def read_body(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError as error:
            raise invalid('invalid Content-Length') from error
        if not 0 < size <= 2_000_000:
            raise invalid('JSON request body must contain 1 to 2000000 bytes')
        payload = self.rfile.read(size)
        if len(payload) != size:
            raise invalid('incomplete JSON request')
        try:
            return json.loads(payload)
        except (UnicodeError, ValueError) as error:
            raise invalid('request body must contain valid JSON') from error

    def reply(self, status, result):
        payload = json_text(result).encode('ascii')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, format, *args):
        pass


class JsonServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, application, port):
        self.application = application
        super().__init__(('127.0.0.1', port), JsonHandler)

    @property
    def origin(self):
        return f'http://127.0.0.1:{self.server_port}'


def loopback_port(origin):
    try:
        url = urlsplit(origin)
        port = url.port
    except (TypeError, ValueError) as error:
        raise ValueError('expected a loopback HTTP origin with a port') from error
    if (
        url.scheme != 'http' or url.hostname != '127.0.0.1' or not port
        or url.username is not None or url.password is not None
        or url.path not in ('', '/') or url.query or url.fragment
    ):
        raise ValueError('expected a loopback HTTP origin with a port')
    return port


def request_json(origin, path, body):
    port = loopback_port(origin)
    with closing(HTTPConnection('127.0.0.1', port, timeout=4)) as connection:
        connection.request('POST', path, body=json_text(body), headers={'Content-Type': 'application/json'})
        response = connection.getresponse()
        return response.status, json.loads(response.read())


def serve(application, port):
    with JsonServer(application, port) as server:
        print(server.origin, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


@contextmanager
def running_server(application, port=0):
    with JsonServer(application, port) as server:
        worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        worker.start()
        try:
            yield server.origin
        finally:
            server.shutdown()
            worker.join()
