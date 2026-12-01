import re
from dataclasses import dataclass
from fractions import Fraction

from screening_runtime import fields, invalid


RATIONAL = re.compile(r'[+-]?[0-9]+(?:/[1-9][0-9]*)?')


def parse_rational(value, name):
    if type(value) is int:
        return Fraction(value)
    if isinstance(value, str) and RATIONAL.fullmatch(value):
        try:
            return Fraction(value)
        except ValueError as error:
            raise invalid(f'{name} is outside the supported rational representation') from error
    raise invalid(f'{name} must be an integer or an exact p/q string')


@dataclass(frozen=True, order=True)
class AffineRelation:
    a: Fraction
    b: Fraction

    def __post_init__(self):
        if self.a <= 0:
            raise invalid('candidate slope a must be positive')

    def at(self, local_beat):
        return self.a * local_beat + self.b

    def as_dict(self):
        return {'a': str(self.a), 'b': str(self.b)}


def normalize_candidates(raw):
    if not isinstance(raw, list) or not raw:
        raise invalid('candidates must be a nonempty array')
    relations = set()
    for candidate in raw:
        fields(candidate, 'a', 'b')
        relations.add(AffineRelation(parse_rational(candidate['a'], 'a'), parse_rational(candidate['b'], 'b')))
    return tuple(sorted(relations))
