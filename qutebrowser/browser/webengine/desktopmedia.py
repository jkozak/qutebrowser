# SPDX-FileCopyrightText: Florian Bruhin (The Compiler) <mail@qutebrowser.org>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Picking a screen or window to share (QWebEngineDesktopMediaRequest)."""

import dataclasses
from typing import Any
from collections.abc import Callable

from qutebrowser.qt.core import QAbstractItemModel

from qutebrowser.browser import browsertab


KINDS = ('screen', 'window')


@dataclasses.dataclass(frozen=True)
class Source:

    """A screen or window which can be shared.

    Attributes:
        kind: Either 'screen' or 'window'.
        index: The row in the corresponding model of the request.
        title: The title of the screen/window.
    """

    kind: str
    index: int
    title: str

    @property
    def target(self) -> str:
        """The string used to refer to this source in commands."""
        return f'{self.kind}/{self.index}'


def _models(request: Any) -> dict[str, QAbstractItemModel | None]:
    return {'screen': request.screensModel(), 'window': request.windowsModel()}


def sources(request: Any) -> list[Source]:
    """Get all screens and windows offered by the given request."""
    return [
        Source(kind, row, model.data(model.index(row, 0)))
        for kind, model in _models(request).items()
        if model is not None
        for row in range(model.rowCount())
    ]


def parse_target(target: str) -> tuple[str, int]:
    """Parse a target like 'screen/0' into its kind and index."""
    kind, sep, index = target.partition('/')
    if kind not in KINDS or not sep or not index.isascii() or not index.isdigit():
        raise ValueError(
            f"Invalid target {target!r}, expected screen/<index> or window/<index>")
    return kind, int(index)


class Picker:

    """Holds the pending desktop media request of a tab, if any."""

    def __init__(self) -> None:
        # A QWebEngineDesktopMediaRequest, which only exists with Qt >= 6.7.
        self._request: Any = None
        self._on_done: Callable[[], None] | None = None

    @property
    def pending(self) -> bool:
        return self._request is not None

    def start(self, request: Any,
              on_done: Callable[[], None] | None = None) -> None:
        """Replace the pending request, cancelling the previous one.

        Args:
            request: The QWebEngineDesktopMediaRequest to answer.
            on_done: Called once the request was answered.
        """
        self.cancel()
        self._request = request
        self._on_done = on_done

    def _take(self) -> tuple[Any, Callable[[], None] | None]:
        """Get the pending request, marking it as answered."""
        request, self._request = self._request, None
        on_done, self._on_done = self._on_done, None
        return request, on_done

    def sources(self) -> list[Source]:
        """Get the screens/windows offered by the pending request, if any."""
        if self._request is None:
            return []
        return sources(self._request)

    def select(self, target: str) -> None:
        """Share the given screen/window with the page."""
        if self._request is None:
            raise browsertab.WebTabError("No screen sharing request pending.")

        try:
            kind, row = parse_target(target)
        except ValueError as e:
            raise browsertab.WebTabError(str(e))

        model = _models(self._request)[kind]
        if model is None or row >= model.rowCount():
            raise browsertab.WebTabError(f"There is no {kind} {row}.")

        request, on_done = self._take()
        if kind == 'screen':
            request.selectScreen(model.index(row, 0))
        else:
            request.selectWindow(model.index(row, 0))
        if on_done is not None:
            on_done()

    def cancel(self) -> None:
        """Deny the pending request, if any."""
        if self._request is None:
            return
        request, on_done = self._take()
        request.cancel()
        if on_done is not None:
            on_done()
