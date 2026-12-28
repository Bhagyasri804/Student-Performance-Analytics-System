from dataclasses import dataclass
from math import ceil

PAGE_SIZES = (10, 25, 50, 100)
DEFAULT_PAGE_SIZE = 25

def _positive_int(value, fallback):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return number if number > 0 else fallback

@dataclass(frozen=True)
class Page:
    number: int
    size: int
    total: int
    pages: int

    @property
    def offset(self):
        return (self.number - 1) * self.size

    @property
    def first(self):
        return self.offset + 1 if self.total else 0

    @property
    def last(self):
        return min(self.offset + self.size, self.total)

    @property
    def previous(self):
        return self.number - 1 if self.number > 1 else None

    @property
    def next(self):
        return self.number + 1 if self.number < self.pages else None

def make_page(total, number=None, size=None):
    size = _positive_int(size, DEFAULT_PAGE_SIZE)
    if size not in PAGE_SIZES:
        size = DEFAULT_PAGE_SIZE
    pages = max(1, ceil(total / size))
    number = min(_positive_int(number, 1), pages)
    return Page(number, size, total, pages)
