# SPDX-FileCopyrightText: Florian Bruhin (The Compiler) <mail@qutebrowser.org>
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for picking a screen/window to share."""

import pytest

from qutebrowser.browser import browsertab
from qutebrowser.browser.webengine import desktopmedia


@pytest.fixture
def request_stub(stubs):
    return stubs.FakeDesktopMediaRequest(
        screens=['Screen 1', 'Screen 2'], windows=['xterm', 'emacs', 'xterm'])


@pytest.fixture
def picker(request_stub):
    picker = desktopmedia.Picker()
    picker.start(request_stub)
    return picker


def test_sources(request_stub):
    assert desktopmedia.sources(request_stub) == [
        desktopmedia.Source('screen', 0, 'Screen 1'),
        desktopmedia.Source('screen', 1, 'Screen 2'),
        desktopmedia.Source('window', 0, 'xterm'),
        desktopmedia.Source('window', 1, 'emacs'),
        desktopmedia.Source('window', 2, 'xterm'),
    ]


def test_sources_null_models(stubs):
    req = stubs.FakeDesktopMediaRequest()
    req.screensModel = lambda: None
    req.windowsModel = lambda: None
    assert desktopmedia.sources(req) == []


def test_source_target():
    assert desktopmedia.Source('window', 2, 'xterm').target == 'window/2'


@pytest.mark.parametrize('target, expected', [
    ('screen/0', ('screen', 0)),
    ('window/12', ('window', 12)),
])
def test_parse_target(target, expected):
    assert desktopmedia.parse_target(target) == expected


@pytest.mark.parametrize('target', [
    '', 'screen', 'screen/', 'screen/x', 'tab/0', 'window/-1', 'window/1/2',
    'xterm',
])
def test_parse_target_invalid(target):
    with pytest.raises(ValueError):
        desktopmedia.parse_target(target)


class TestPicker:

    def test_initial(self):
        picker = desktopmedia.Picker()
        assert not picker.pending
        assert picker.sources() == []

    def test_start(self, picker, request_stub):
        assert picker.pending
        assert picker.sources() == desktopmedia.sources(request_stub)

    @pytest.mark.parametrize('target, expected', [
        ('screen/1', ('screen', 1)),
        ('window/2', ('window', 2)),
    ])
    def test_select(self, picker, request_stub, target, expected):
        picker.select(target)
        assert request_stub.selected == expected
        assert not request_stub.cancelled
        assert not picker.pending

    @pytest.mark.parametrize('target', ['bogus', 'screen/2', 'window/3'])
    def test_select_invalid(self, picker, request_stub, target):
        with pytest.raises(browsertab.WebTabError):
            picker.select(target)
        assert request_stub.selected is None
        assert picker.pending

    def test_select_nothing_pending(self):
        with pytest.raises(browsertab.WebTabError, match="No screen sharing"):
            desktopmedia.Picker().select('screen/0')

    def test_cancel(self, picker, request_stub):
        picker.cancel()
        assert request_stub.cancelled
        assert not picker.pending
        assert picker.sources() == []

    def test_cancel_nothing_pending(self):
        desktopmedia.Picker().cancel()

    def test_cancel_after_select(self, picker, request_stub):
        picker.select('screen/0')
        picker.cancel()
        assert not request_stub.cancelled

    @pytest.mark.parametrize('answer', [
        lambda picker: picker.select('screen/0'),
        lambda picker: picker.cancel(),
    ])
    def test_on_done(self, request_stub, answer):
        calls = []
        picker = desktopmedia.Picker()
        picker.start(request_stub, on_done=lambda: calls.append(True))
        assert not calls
        answer(picker)
        assert calls == [True]
        picker.cancel()
        assert calls == [True]

    def test_on_done_not_called_for_invalid(self, request_stub):
        calls = []
        picker = desktopmedia.Picker()
        picker.start(request_stub, on_done=lambda: calls.append(True))
        with pytest.raises(browsertab.WebTabError):
            picker.select('screen/99')
        assert not calls

    def test_start_cancels_previous(self, picker, request_stub, stubs):
        new = stubs.FakeDesktopMediaRequest(screens=['Other'])
        picker.start(new)
        assert request_stub.cancelled
        assert not new.cancelled
        assert [s.title for s in picker.sources()] == ['Other']
