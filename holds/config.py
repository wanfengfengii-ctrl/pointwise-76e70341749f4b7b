import os
import time

from screening_runtime import invalid

POLICIES = ('deadline', 'terminal')


def system_clock():
    # Wall-clock seconds keep the control desk and the seat roughly aligned
    # across the two processes when no shared virtual clock is supplied.
    return int(time.time())


def resolve_clock(clock):
    return system_clock if clock is None else clock


def read_beat(clock):
    beat = clock()
    if type(beat) is not int:
        raise invalid('the shared show clock must yield an integer beat')
    return beat


def resolve_policy(explicit=None):
    value = explicit if explicit is not None else os.environ.get('HOLD_POLICY', 'deadline')
    if value not in POLICIES:
        raise ValueError('hold policy must be deadline or terminal')
    return value


def resolve_budget(explicit=None):
    if explicit is None:
        raw = os.environ.get('HOLD_BUDGET')
        explicit = 8 if raw is None else int(raw)
    if type(explicit) is not int or explicit <= 0:
        raise ValueError('hold budget must be a positive integer of live beats')
    return explicit
