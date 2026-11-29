# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

qutebrowser is a keyboard-driven, vim-like browser written in Python on top of Qt (PyQt6 by default, PyQt5 still supported; QtWebEngine is the main backend, QtWebKit is legacy). The authoritative developer guide is `doc/contributing.asciidoc`.

## Commands

Everything runs through `tox` (envs defined in `tox.ini`). Arguments after `--` are passed to the underlying tool.

```sh
# Tests (pytest). `py` uses $PYTHON/python3 with the system-wide PyQt, linked into the venv
# by scripts/link_pyqt.py; `py311-pyqt69` etc. install a pinned PyQt from PyPI instead.
tox -e py                                                    # whole suite
tox -e py -- tests/unit/browser/test_webelem.py              # one file
tox -e py -- tests/unit/browser/test_webelem.py::test_name   # one test
tox -e py -- tests/end2end/features/test_tabs_bdd.py -k undo # BDD scenarios by name
tox -e py -- --lf                                            # last failed
tox -e py-qt5 -- tests/unit                                  # run against PyQt5
tox -e py310-pyqt515-cov -- tests/unit/foo/test_bar.py       # with coverage + check_coverage.py

# Linters / checkers
tox -e flake8
tox -e pylint            # also runs custom checkers from scripts/dev/pylint_checkers on tests
tox -e mypy-pyqt6        # and mypy-pyqt5: both are needed to cover IS_QT5/IS_QT6 branches
tox -e vulture
tox -e misc              # scripts/dev/misc_checks.py: spelling, conflict markers, untracked files
tox -e eslint            # qutebrowser/javascript
tox -e yamllint
tox -e docs              # regenerate + check generated docs (see below)

# Run a dev instance without touching the real profile or a running instance
python3 -m qutebrowser --debug --temp-basedir
```

`shell.nix` (local, NixOS) provides Python with PyQt6/QtWebEngine and the test dependencies from nixpkgs, so inside `nix-shell` tests can be run directly with `python -bb -m pytest <args>` (the tox envs with pinned PyPI PyQt wheels are not expected to work on NixOS). Without tox, the equivalent test invocation is `python3 -bb -m pytest <args>` with `QUTE_QT_WRAPPER=PyQt6 PYTEST_QT_API=pyqt6` set and the packages from `misc/requirements/requirements-tests.txt` installed.

Test-specific knobs:
- `--qute-backend=webengine|webkit` or `QUTE_TESTS_BACKEND` selects the backend (otherwise auto-detected by import).
- Mark a test with `@pytest.mark.this` during development and select it with `-m this`.
- `pytest.ini` sets `qt_log_level_fail = WARNING`: any unexpected Qt warning fails the test, as does any unexpected Python log message at WARNING or above (`tests/helpers/logfail.py`). Expect them explicitly (`caplog.at_level(...)`, or `qt_log_ignore`) rather than loosening the config.

## Things that need to stay in sync

- `doc/help/commands.asciidoc` and `doc/help/settings.asciidoc` are **generated** from command docstrings and `qutebrowser/config/configdata.yml` by `scripts/dev/src2asciidoc.py`. Don't hand-edit them; after changing a command or setting, regenerate (`tox -e docs`, or run the script directly). CI fails on drift via `scripts/dev/check_doc_changes.py`.
- `misc/requirements/requirements-*.txt` are generated from the `*.txt-raw` files next to them by `scripts/dev/recompile_requirements.py`; edit the `-raw` file (see `misc/requirements/README.md` for the `#@` directives).
- `scripts/dev/check_coverage.py` has a `PERFECT_FILES` list of (test file, source file) pairs that must keep 100% coverage from that test file alone. New fully-covered modules get added there; touching a listed module means keeping it at 100%.
- Each new source file starts with the SPDX header used throughout (`SPDX-FileCopyrightText` / `SPDX-License-Identifier: GPL-3.0-or-later`).

## Architecture

### Qt wrapper layer (`qutebrowser/qt/`)

Never import from `PyQt5`/`PyQt6` directly; import from `qutebrowser.qt.core`, `.gui`, `.widgets`, `.webenginecore`, etc. `qutebrowser/qt/machinery.py` picks the wrapper (`--qt-wrapper`, then `QUTE_QT_WRAPPER`, then autodetect) and exposes constants such as `machinery.IS_QT5` / `IS_QT6`. The wrapper modules only paper over 1:1 renames and module moves (always exposing the Qt 6 shape); real API differences are handled at the call site:

```python
if machinery.IS_QT5:
    ...
else:
    ...
```

mypy and pyright are told to treat those constants as fixed (`QUTE_CONSTANTS_ARGS` in tox, `pyrightconfig.json`), which is why mypy is run once per Qt major version. `machinery.py` itself must not import qutebrowser or PyQt at import time.

### Startup sequence

`qutebrowser/qutebrowser.py:main()` (argparse, kept importable with minimal dependencies) -> `misc/earlyinit.py` (dependency/Qt version checks that must work even when things are broken, so it avoids most imports) -> `app.py:run()`. `app.run()` initializes config *before* the `QApplication` exists (`config/configinit.py:early_init`, since config determines Qt arguments via `config/qtargs.py`), creates the application, then `init()` / `_init_modules()` call each subsystem's module-level `init()` in a deliberate order. A new subsystem that needs global setup gets an `init()` hooked in there. `misc/ipc.py` forwards command lines to an already-running instance.

### Backend abstraction (`qutebrowser/browser/`)

`browser/browsertab.py` defines `AbstractTab` plus a set of per-concern helper objects hung off it (`AbstractSearch`, `AbstractZoom`, `AbstractCaret`, `AbstractScroller`, `AbstractHistory`, `AbstractElements`, `AbstractAudio`, `AbstractPrinting`, `AbstractAction`, and `AbstractTabPrivate` for internals). `browser/webengine/` and `browser/webkit/` provide the concrete implementations; `browsertab.create()` picks one based on `objects.backend`. Code outside those two packages should go through the abstract tab API rather than touching `QWebEngineView`/`QWebView`. Backend-neutral features (hints, downloads, history, `qute://` pages in `qutescheme.py`, greasemonkey, navigation) live directly in `browser/`. JavaScript injected into pages lives in `qutebrowser/javascript/`, HTML templates for internal pages in `qutebrowser/html/` (jinja, via `utils/jinja.py`).

The UI shell is in `mainwindow/`: `MainWindow` owns a `TabbedBrowser` (the tab container that most commands act on), the statusbar, prompts and message view.

### Commands

User-facing commands are plain functions/methods decorated with `@cmdutils.register()` (`qutebrowser/api/cmdutils.py`). The CLI-style argument parser, flags and completion are derived from the signature: annotations give types, `foo=False` becomes `--foo`/`-f`, and `@cmdutils.argument(...)` (placed *after* `register`) customizes one argument or injects `Value.count` / `Value.win_id` / `Value.cur_tab`. For methods, `instance='name'` plus `scope=` names the object-registry entry to use as `self`.

Command docstrings are user documentation: the text before a `//` line goes into the generated docs, everything after is internal. Arguments documented under `Args:` appear in `:help`.

Parsing and dispatch live in `commands/` (`parser.py`, `runners.py`, `command.py`); the big tab-related command class is `browser/commands.py:CommandDispatcher`.

### Components and the extension API

`qutebrowser/components/` holds self-contained features (adblocking, scroll/zoom/caret/misc commands) written against `qutebrowser.api` (the future third-party extension API) rather than browser internals; in practice they also use `qutebrowser.qt`, a few `qutebrowser.utils` helpers and completion models, but nothing from `browser/`, `mainwindow/` or `config/` directly. They're discovered and loaded by `extensions/loader.py` and use `@hook.init()` / `@hook.config_changed()` from `api/hook.py` instead of being wired into `app.py`. Prefer adding new self-contained commands there; widening `qutebrowser.api` is a deliberate API decision.

### Config

`config/configdata.yml` is the single source of truth for settings: name, type (a class from `configtypes.py`), default, supported backends, and description. Access goes through `config.val.some.setting` (read), `config.instance` (set/get with URL patterns), and `config.cache` for hot paths; react to changes with `@config.change_filter('name')` or the `changed` signal. `configfiles.py` handles `autoconfig.yml` and the user's `config.py`; `websettings.py` plus the per-backend `*settings.py` map settings onto Qt web settings. Renamed/removed settings keep a stub in `configdata.yml` with `renamed: new.name` or `deleted: true`; anything beyond a plain rename/delete needs a `_migrate_*` method in `configfiles.py:YamlMigrations`.

### Key input and modes

`keyinput/modeman.py` owns the per-window `ModeManager`, which routes key events to the parser for the current `usertypes.KeyMode` (`modeparsers.py`, built on `basekeyparser.py`). `keyutils.py` contains the `KeyInfo`/`KeySequence` types that normalize Qt key handling; key bindings are config (`bindings.default` / `bindings.commands`).

### Object registry, logging, messages

- `utils/objreg.py` is a global/per-window/per-tab registry of long-lived objects, used mainly for command `instance=` lookup. Process-wide singletons that don't need it (`objects.qapp`, `objects.backend`, `objects.commands`) live in `misc/objects.py`.
- Loggers are named categories defined in `utils/log.py` (`log.webview.debug(...)`, `log.config...`), not per-module loggers. Add a category there if none fits.
- User-facing notifications go through `utils/message.py` (`message.error/warning/info`); command failures raise `cmdutils.CommandError`.

## Conventions specific to this codebase

- Use `QUrl` for URLs internally: convert user input early with `urlutils.fuzzy_url` (handling `FuzzyError`), convert back late with `url.toDisplayString()`; name strings `urlstr` and `QUrl`s `url`. Call `qtutils.ensure_valid()` on any `QUrl`/`QModelIndex` etc. you receive or create, and `qtutils.check_overflow()` before passing large ints to Qt.
- Prefer Python stdlib over Qt equivalents, except `QProcess` (not `subprocess`), `QThread` (not `threading`) and `QUrl`.
- Unused parameters are named `_foo`, not `_`. Lint suppressions use the narrowest scope and the message name (`# pylint: disable=name`, `# type: ignore[code]`; bare ignores are rejected).
- Google-style docstrings without a `Raises:` section; class docstrings list `Attributes:` / `Class attributes:` / `Signals:`. Import order: stdlib, `qutebrowser.qt`, then qutebrowser.
- Workarounds for Qt bugs are tagged with a `WORKAROUND for <url>` comment so they can be found and removed later.

## Tests

- `tests/unit/` mirrors the package layout. Shared fixtures are in `tests/helpers/fixtures.py` (star-imported by `tests/conftest.py`): `config_stub` (real config on a temp dir; set values via `config_stub.val.x = ...`), `key_config_stub`, `message_mock`, `fake_web_tab`, `web_tab` / `webengine_tab` / `webkit_tab` (real tabs, parametrized over available backends), `tabbed_browser_stubs`, `mode_manager`, `data_tmpdir` / `config_tmpdir`, plus `stubs` (`tests/helpers/stubs.py`) for fake Qt/qutebrowser objects. `qtbot`/`qapp` come from pytest-qt.
- `tests/end2end/` spawns a real qutebrowser subprocess (`fixtures/quteprocess.py`) against a local test webserver (`fixtures/webserver.py`, pages in `tests/end2end/data/`) and asserts on its log output. Most are pytest-bdd: `features/<name>.feature` holds Gherkin scenarios, `features/test_<name>_bdd.py` binds them, shared steps are in `features/conftest.py` and `tests/end2end/conftest.py`. They need a display (pytest-xvfb or the offscreen platform plugin) and are much slower than unit tests.
- Backend/platform/Qt-version conditionals are expressed as markers (`qtwebengine_skip`, `qtwebkit_skip`, `qt6_only`, `posix`, `no_xvfb`, ... see `pytest.ini`; `--strict-markers` is on) and, in feature files, as `@tag`s translated in `tests/end2end/conftest.py`.
