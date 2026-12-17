"""Uses a local folder in place of GitHub and a pretend gh command."""

import subprocess

import pytest

from spending_analyser import github


@pytest.fixture
def pretend(tmp_path, monkeypatch):
    server = tmp_path / "server.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(server)], check=True)
    state = {"private": True, "exists": False}
    real = github._run

    def run(command, folder=None):
        if command[0] == "gh":
            code, out = 0, ""
            if command[1:3] == ["api", "user"]:
                out = "jana\n"
            elif command[1:3] == ["repo", "create"]:
                assert "--private" in command
                state["exists"] = True
            elif command[1:3] == ["repo", "view"]:
                code = 0 if state["exists"] else 1
                out = '{"isPrivate": %s}' % str(state["private"]).lower()
            return subprocess.CompletedProcess(command, code, out, "")
        command = [str(server) if c.startswith("https://github.com/") else c for c in command]
        return real(command, folder)

    monkeypatch.setattr(github, "_run", run)
    monkeypatch.setattr(github, "is_installed", lambda: True)
    monkeypatch.setattr(github.DataRepository, "name", "jana/my-spending-data")
    state["server"] = server
    return state


def files_on(server):
    out = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", "main"], cwd=server, capture_output=True, text=True
    )
    return out.stdout.split()


def test_saves_everything_but_secrets(filled, pretend):
    filled.store.save_email_password("secret")
    github.DataRepository(filled.store.folder).connect()
    saved = files_on(pretend["server"])
    assert any(f.startswith("statements/") for f in saved) and "settings/settings.yaml" in saved
    assert not any("email-password" in f or f.startswith(".cache") for f in saved)


def test_never_uploads_to_a_public_repository(filled, pretend):
    pretend.update(exists=True, private=False)
    with pytest.raises(github.GitHubError, match="public"):
        github.DataRepository(filled.store.folder).connect()
    assert files_on(pretend["server"]) == []


def test_stops_if_the_repository_becomes_public_later(filled, pretend):
    repository = github.DataRepository(filled.store.folder)
    repository.connect()
    before = files_on(pretend["server"])
    pretend["private"] = False
    (filled.store.folder / "statements" / "new.txt").write_text("x")
    with pytest.raises(github.GitHubError, match="public"):
        repository.save()
    assert files_on(pretend["server"]) == before


def test_new_laptop_gets_the_data_and_changes_travel_back(filled, pretend, tmp_path):
    first = github.DataRepository(filled.store.folder)
    first.connect()

    from spending_analyser.machine import Machine
    from spending_analyser.service import Service

    laptop = Service(Machine(data_folder=str(tmp_path / "laptop"), set_up=True))
    laptop.store.save_settings(laptop.store.settings())
    second = github.DataRepository(laptop.store.folder)
    second.connect()
    assert laptop.store.load().months == filled.store.load().months

    txn = next(
        t for t in laptop.store.load().transactions_in("2026-03") if t.payee == "MODRY OBCHUDEK"
    )
    laptop.set_category("2026-03", txn.id, "Gifts", always=True)
    second.save()
    first.save()
    assert filled.store.rules().payees == {"MODRY OBCHUDEK": "Gifts"}


def test_conflicting_changes_keep_this_computers_version(filled, pretend, tmp_path):
    first = github.DataRepository(filled.store.folder)
    first.connect()
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(pretend["server"]), str(other)], check=True)
    second = github.DataRepository(other)
    for folder, limit in ((other, 111), (filled.store.folder, 222)):
        path = folder / "settings" / "settings.yaml"
        path.write_text(
            path.read_text().replace("large_transaction: 2000", f"large_transaction: {limit}")
        )
    second.save()
    first.save()
    assert filled.store.settings().large_transaction == 222
