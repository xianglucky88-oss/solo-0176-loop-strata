"""Rationals extended by a positive infinitesimal, for one-sided rates."""
from fractions import Fraction


class Eps:
    """A rational value plus a rational multiple of a positive infinitesimal.

    ``Eps(v, c)`` denotes ``v + c·ε`` where ε is positive yet smaller than
    every positive rational, so instances compare lexicographically by value
    and then by coefficient. Only addition, subtraction, negation and scaling
    by plain rationals are supported, which is all the persistence pipeline
    needs; multiplying two perturbed numbers would be meaningless here.
    """

    __slots__ = ('value', 'coeff')

    def __init__(self, value, coeff=0):
        self.value = Fraction(value)
        self.coeff = Fraction(coeff)

    @staticmethod
    def _wrap(other):
        if isinstance(other, Eps):
            return other
        if isinstance(other, (int, Fraction)):
            return Eps(other)
        return NotImplemented

    def __repr__(self):
        return f'Eps({self.value}, {self.coeff})'

    def __hash__(self):
        return hash(self.value) if self.coeff == 0 else hash((self.value, self.coeff))

    def __eq__(self, other):
        other = Eps._wrap(other)
        if other is NotImplemented:
            return NotImplemented
        return self.value == other.value and self.coeff == other.coeff

    def __lt__(self, other):
        other = Eps._wrap(other)
        if other is NotImplemented:
            return NotImplemented
        return (self.value, self.coeff) < (other.value, other.coeff)

    def __le__(self, other):
        other = Eps._wrap(other)
        if other is NotImplemented:
            return NotImplemented
        return (self.value, self.coeff) <= (other.value, other.coeff)

    def __gt__(self, other):
        other = Eps._wrap(other)
        if other is NotImplemented:
            return NotImplemented
        return (self.value, self.coeff) > (other.value, other.coeff)

    def __ge__(self, other):
        other = Eps._wrap(other)
        if other is NotImplemented:
            return NotImplemented
        return (self.value, self.coeff) >= (other.value, other.coeff)

    def __add__(self, other):
        other = Eps._wrap(other)
        if other is NotImplemented:
            return NotImplemented
        return Eps(self.value + other.value, self.coeff + other.coeff)

    __radd__ = __add__

    def __neg__(self):
        return Eps(-self.value, -self.coeff)

    def __sub__(self, other):
        other = Eps._wrap(other)
        if other is NotImplemented:
            return NotImplemented
        return Eps(self.value - other.value, self.coeff - other.coeff)

    def __rsub__(self, other):
        other = Eps._wrap(other)
        if other is NotImplemented:
            return NotImplemented
        return Eps(other.value - self.value, other.coeff - self.coeff)

    def __mul__(self, other):
        if not isinstance(other, (int, Fraction)):
            return NotImplemented
        return Eps(self.value * other, self.coeff * other)

    __rmul__ = __mul__

    def __truediv__(self, other):
        if not isinstance(other, (int, Fraction)):
            return NotImplemented
        return Eps(self.value / other, self.coeff / other)
