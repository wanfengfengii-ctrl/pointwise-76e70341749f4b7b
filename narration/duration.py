from dataclasses import dataclass

from screening_runtime import integer, invalid


@dataclass(frozen=True)
class LocalDuration:
    beats: int

    def __post_init__(self):
        if integer(self.beats, 'duration') <= 0:
            raise invalid('duration must be a positive number of local beats')

    def end_at(self, start):
        return integer(start, 'local_beat') + self.beats


def parse_local_duration(value):
    return LocalDuration(value)
