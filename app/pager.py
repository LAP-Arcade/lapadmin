import dataclasses
import math

import flask

PER_PAGE = 50


@dataclasses.dataclass
class Page:
    items: list
    number: int
    per_page: int
    total: int
    anchor: str | None = None

    @property
    def count(self) -> int:
        return max(1, math.ceil(self.total / self.per_page))

    @property
    def window(self) -> list[int | None]:
        """
        The first, last, and pages around the current one, with None where
        pages are skipped.
        """
        shown = {1, self.count, *range(self.number - 2, self.number + 3)}
        window = []
        previous = 0
        for number in sorted(n for n in shown if 1 <= n <= self.count):
            if number - previous > 1:
                window.append(None)
            window.append(number)
            previous = number
        return window

    def url(self, number: int) -> str:
        """The current URL with its other arguments, at another page."""
        args = {**flask.request.args.to_dict(flat=False), "page": number}
        return flask.url_for(
            flask.request.endpoint,
            **flask.request.view_args,
            **args,
            _anchor=self.anchor,
        )


def paginate(source, per_page=PER_PAGE, anchor=None) -> Page:
    """
    Takes the page number from the request. The source can be a list or a
    query, which is then only fetched for the current page.
    """
    number = max(flask.request.args.get("page", 1, type=int), 1)
    start = (number - 1) * per_page
    if isinstance(source, list):
        total = len(source)
        items = source[start : start + per_page]
    else:
        total = source.count()
        items = source.offset(start).limit(per_page).all()
    return Page(items, number, per_page, total, anchor)
