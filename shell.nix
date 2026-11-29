{ pkgs ? import <nixpkgs> { } }:

let
  python = pkgs.python3.withPackages (ps: with ps; [
    # runtime (requirements.txt)
    pyqt6
    pyqt6-webengine
    adblock
    colorama
    jinja2
    packaging
    pygments
    pyyaml

    # tests (misc/requirements/requirements-tests.txt-raw)
    beautifulsoup4
    cheroot
    coverage
    flask
    hypothesis
    pillow
    pytest
    pytest-bdd
    pytest-benchmark
    pytest-cov
    pytest-instafail
    pytest-mock
    pytest-qt
    pytest-repeat
    pytest-rerunfailures
    pytest-xdist
    pytest-xvfb
    pyvirtualdisplay
    tldextract
    vulture

    # linters which are usable without tox
    flake8
    mypy
    pylint
    tox
  ]);
in
pkgs.mkShell {
  packages = [
    python
    pkgs.asciidoc
    pkgs.xorg-server # Xvfb for pytest-xvfb
    pkgs.dbus # dbus-run-session, as used on CI
    pkgs.qt6.qtwayland
  ];

  # Same wrapper selection as [testenv] in tox.ini
  QUTE_QT_WRAPPER = "PyQt6";
  PYTEST_QT_API = "pyqt6";

  shellHook = ''
    export QT_PLUGIN_PATH="${pkgs.qt6.qtbase}/${pkgs.qt6.qtbase.qtPluginPrefix}:${pkgs.qt6.qtwayland}/${pkgs.qt6.qtbase.qtPluginPrefix}''${QT_PLUGIN_PATH:+:$QT_PLUGIN_PATH}"
  '';
}
