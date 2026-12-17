import shutil
from pathlib import Path

import pytest

from make_samples import make_samples
from spending_analyser.machine import Machine
from spending_analyser.service import Service


@pytest.fixture(scope="session")
def samples(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("samples")
    make_samples(folder)
    return folder


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """No test may touch the real settings, data, internet or GitHub account."""
    monkeypatch.setenv("SPENDING_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("SPENDING_DATA", str(tmp_path / "data"))

    def offline(*_, **__):
        raise OSError("tests are offline")

    monkeypatch.setattr("urllib.request.urlopen", offline)
    monkeypatch.setattr("smtplib.SMTP_SSL", offline)
    monkeypatch.setattr("smtplib.SMTP", offline)
    monkeypatch.setattr("spending_analyser.github.is_installed", lambda: False)


@pytest.fixture
def service(tmp_path) -> Service:
    return Service(Machine(data_folder=str(tmp_path / "data"), set_up=True))


@pytest.fixture(scope="session")
def filled_folder(samples, tmp_path_factory) -> Path:
    """Reading PDFs is slow, so it is done once and copied for each test."""
    folder = tmp_path_factory.mktemp("filled") / "data"
    service = Service(Machine(data_folder=str(folder), set_up=True))
    results = service.import_files((p.name, p.read_bytes()) for p in sorted(samples.glob("*.pdf")))
    assert not [r.error for r in results if r.error]
    return folder


@pytest.fixture
def filled(filled_folder, tmp_path) -> Service:
    folder = tmp_path / "filled"
    shutil.copytree(filled_folder, folder)
    return Service(Machine(data_folder=str(folder), set_up=True))
