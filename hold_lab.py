"""Virtual show clock and loopback transport for the hold rehearsal."""
from contextlib import contextmanager
from http.client import RemoteDisconnected
from threading import Event, Lock, Thread

from screening_runtime import JsonHandler, JsonServer, request_json


class ManualClock:
    def __init__(self, beat=0):
        if type(beat) is not int:
            raise ValueError("clock beat must be an integer")
        self._beat = beat
        self._lock = Lock()

    def __call__(self):
        with self._lock:
            return self._beat

    def advance_to(self, beat):
        with self._lock:
            if type(beat) is not int or beat < self._beat:
                raise ValueError("clock must advance to an integer beat without going back")
            self._beat = beat


@contextmanager
def running_link(application, *, drop_path=None):
    reply_lost = Event()
    drop_lock = Lock()

    class ReplyHandler(JsonHandler):
        def reply(self, status, result):
            if status == 200 and self.path == drop_path:
                with drop_lock:
                    if not reply_lost.is_set():
                        reply_lost.set()
                        self.close_connection = True
                        return
            super().reply(status, result)

    with JsonServer(application, 0) as server:
        server.RequestHandlerClass = ReplyHandler
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        thread.start()
        try:
            yield server.origin, reply_lost
        finally:
            server.shutdown()
            thread.join()


class Echo:
    def __init__(self):
        self.handled = []

    def handle_request(self, path, body):
        self.handled.append((path, body))
        return body


def main():
    clock = ManualClock(100)
    clock.advance_to(103)
    try:
        clock.advance_to(100)
    except ValueError:
        pass
    else:
        raise AssertionError("clock accepted a backward step")
    if clock() != 103:
        raise AssertionError("clock did not preserve the current beat")
    app = Echo()
    with running_link(app, drop_path="/signal") as (origin, lost):
        body = {"beat": clock()}
        try:
            request_json(origin, "/signal", body)
        except RemoteDisconnected:
            pass
        else:
            raise AssertionError("the first response was not dropped")
        if not lost.is_set() or app.handled != [("/signal", body)]:
            raise AssertionError("the application did not handle the dropped request exactly once")
        if request_json(origin, "/signal", body) != (200, body):
            raise AssertionError("the next response did not reach the caller")
    print("HOLD_LAB clock=103 handled_before_loss=1 retry_reply=200")


if __name__ == "__main__":
    main()
