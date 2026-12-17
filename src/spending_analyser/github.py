"""Saves the data folder to a private repository in the person's own account.

Never to a fork of this project: forks of a public repository are public. The
repository is checked to be private before every upload.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

REPOSITORY = "my-spending-data"
BRANCH = "main"


class GitHubError(Exception):
    """Saving did not work. The message is shown to the user."""


def _run(command: List[str], folder: Optional[Path] = None) -> "subprocess.CompletedProcess[str]":
    return subprocess.run(
        command,
        cwd=folder,
        capture_output=True,
        text=True,
        timeout=180,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"},
    )


def is_installed() -> bool:
    return bool(shutil.which("gh") and shutil.which("git"))


def username() -> str:
    """The signed-in GitHub user, or "" when nobody is."""
    if not is_installed():
        return ""
    result = _run(["gh", "api", "user", "--jq", ".login"])
    return result.stdout.strip() if result.returncode == 0 else ""


class SignIn:
    """Signs in through the browser: the person types a short code on github.com."""

    def __init__(self) -> None:
        self.code = ""
        self._process: Optional["subprocess.Popen[str]"] = None

    def start(self) -> str:
        self.cancel()
        self._process = subprocess.Popen(
            [
                "gh",
                "auth",
                "login",
                "--hostname",
                "github.com",
                "--git-protocol",
                "https",
                "--web",
                "--skip-ssh-key",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            # Stops gh opening a browser itself; the app shows the link.
            env={**os.environ, "GH_BROWSER": "true", "BROWSER": "true"},
        )
        assert self._process.stdout
        for line in self._process.stdout:
            match = re.search(r"\b[A-Z0-9]{4}-[A-Z0-9]{4}\b", line)
            if match:
                self.code = match.group()
                return self.code
        raise GitHubError("GitHub sign-in could not be started.")

    def cancel(self) -> None:
        if self._process and self._process.poll() is None:
            self._process.terminate()
        self.code = ""


class DataRepository:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    @property
    def is_connected(self) -> bool:
        return (self.folder / ".git").exists() and bool(self._remote())

    def _remote(self) -> str:
        result = _run(["git", "remote", "get-url", "origin"], self.folder)
        return result.stdout.strip() if result.returncode == 0 else ""

    @property
    def name(self) -> str:
        match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", self._remote())
        return match.group(1) if match else ""

    def _git(self, *arguments: str, check: bool = True) -> str:
        user = getattr(self, "_user", "") or "spending-analyser"
        result = _run(
            [
                "git",
                "-c", f"user.name={user}",
                "-c", f"user.email={user}@users.noreply.github.com",
                "-c", "commit.gpgsign=false",
                "-c", "core.hooksPath=/dev/null",
                "-c", "credential.helper=",
                "-c", "credential.helper=!gh auth git-credential",
                *arguments,
            ],
            self.folder,
        )  # fmt: skip
        if check and result.returncode:
            raise GitHubError(
                "GitHub could not be reached, or it refused the upload. Your data is still safe on this computer."
            )
        return result.stdout.strip()

    def _require_private(self, name: str) -> None:
        result = _run(["gh", "repo", "view", name, "--json", "isPrivate"])
        if result.returncode:
            raise GitHubError("Your data repository could not be checked, so nothing was uploaded.")
        if not json.loads(result.stdout)["isPrivate"]:
            raise GitHubError(
                f"{name} is public, so anyone could read your statements. Nothing was uploaded. "
                "Make it private on GitHub, then try again."
            )

    def connect(self) -> None:
        """Set up the private repository, bringing back data already in it."""
        self._user = username()
        if not self._user:
            raise GitHubError("Sign in to GitHub first.")
        name = f"{self._user}/{REPOSITORY}"
        if _run(["gh", "repo", "view", name, "--json", "isPrivate"]).returncode:
            created = _run(
                [
                    "gh",
                    "repo",
                    "create",
                    name,
                    "--private",
                    "--description",
                    "Private data for Auto Spending Analyser",
                ]
            )
            if created.returncode:
                raise GitHubError("A private repository could not be created in your account.")
        self._require_private(name)
        if not (self.folder / ".git").exists():
            self._git("init", "-q", "-b", BRANCH)
        url = f"https://github.com/{name}.git"
        self._git("remote", "set-url" if self._remote() else "add", "origin", url)
        self.save()

    def save(self) -> None:
        """Upload changes, first merging any made on another computer."""
        if not self.is_connected:
            raise GitHubError("Connect to GitHub in Settings first.")
        self._user = username()
        if not self._user:
            raise GitHubError("Sign in to GitHub again in Settings.")
        self._require_private(self.name)

        is_new_here = not any((self.folder / "statements").rglob("*.pdf"))
        self._git("fetch", "-q", "origin")
        remote = f"origin/{BRANCH}"
        has_remote = bool(self._git("rev-parse", "--verify", "-q", remote, check=False))
        if has_remote and is_new_here:
            # A new laptop: what is on GitHub replaces the empty starting data.
            self._git("reset", "-q", "--hard", remote)
            return
        self._git("add", "-A")
        if self._git("status", "--porcelain"):
            self._git("commit", "-q", "-m", "Save spending data")
        if has_remote:
            # If both computers changed the same line, this one wins; the other
            # version stays in the history.
            self._git(
                "merge", "-q", "--no-edit", "--allow-unrelated-histories", "-X", "ours", remote
            )
        self._git("push", "-q", "origin", f"HEAD:{BRANCH}")
