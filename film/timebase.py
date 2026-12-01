from dataclasses import dataclass

from screening_runtime import integer, invalid


@dataclass(frozen=True)
class FilmTimebase:
    total_beats: int

    def __post_init__(self):
        if integer(self.total_beats, 'total_beats') <= 0:
            raise invalid('total_beats must be positive')

    def validate_span(self, start, end):
        integer(start, 'dialogue start')
        integer(end, 'dialogue end')
        if not 0 <= start < end <= self.total_beats:
            raise invalid('dialogue must be a nonempty span within the film')
