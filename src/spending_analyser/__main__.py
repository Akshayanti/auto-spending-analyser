"""Command line: start the app, or do one job and exit."""

import argparse
import json
import logging
import socket
import sys
import threading
import urllib.request
import webbrowser
from pathlib import Path
from typing import Optional

from werkzeug.serving import make_server

from . import github, mailer
from .machine import Machine
from .money import format_money, month_name
from .service import Service
from .web import APP_NAME, create_app

FIRST_PORT = 8765


def _running_copy(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ping", timeout=1) as response:
            return json.load(response).get("app") == APP_NAME
    except (OSError, ValueError):
        return False


def _free_port() -> int:
    for port in range(FIRST_PORT, FIRST_PORT + 50):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)):
                return port
    raise SystemExit("No free port was found. Restart the computer and try again.")


def start(service: Service, open_browser: bool, port: Optional[int]) -> None:
    if port is None:
        if _running_copy(FIRST_PORT):
            print("The app is already running. Opening it in your browser.")
            webbrowser.open(f"http://127.0.0.1:{FIRST_PORT}/")
            return
        port = _free_port()
    url = f"http://127.0.0.1:{port}/"
    app = create_app(service, on_quit=lambda: server.shutdown())
    server = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=service.watch_forever, daemon=True).start()
    if open_browser:
        threading.Timer(0.5, webbrowser.open, (url,)).start()
    print(
        f"\n  Auto Spending Analyser is running: {url}\n  To stop it, press Quit in the app or close this window.\n"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    print("  Stopped. Your data is saved.")


def main() -> int:
    parser = argparse.ArgumentParser(prog="spending_analyser")
    commands = parser.add_subparsers(dest="command", required=True)
    start_command = commands.add_parser("start", help="open the app")
    start_command.add_argument("--no-browser", action="store_true")
    start_command.add_argument("--port", type=int)
    add = commands.add_parser("add", help="add statements")
    add.add_argument("files", nargs="+", type=Path)
    for name in ("report", "email"):
        command = commands.add_parser(name)
        command.add_argument("--month", default="", help="YYYY-MM, default the latest")
    commands.add_parser("save", help="save the data to your private GitHub repository")
    arguments = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s [%(name)s] %(message)s")
    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    service = Service(Machine.load())

    if arguments.command == "start":
        start(service, not arguments.no_browser, arguments.port)
        return 0
    try:
        if arguments.command == "add":
            results = service.import_files((f.name, f.read_bytes()) for f in arguments.files)
            for r in results:
                print(
                    f"{r.filename}: {r.error or ('already added' if r.already_imported else 'added')}"
                )
            return int(any(r.error for r in results))
        if arguments.command == "save":
            github.DataRepository(service.store.folder).save()
            print("Saved to your private GitHub repository.")
            return 0
        ledger = service.store.load()
        month = arguments.month or (ledger.months[0] if ledger.months else "")
        if month not in ledger.months:
            print("There is no data for that month. Add a statement first.")
            return 1
        if arguments.command == "email":
            print(f"Sent to {service.email_report(month)}.")
            return 0
        service.write_reports(ledger)
        summary, currency = ledger.summary(month), ledger.settings.currency
        print(f"{month_name(month)}")
        for name in ("income", "expenses", "put_aside", "net"):
            print(
                f"  {name.replace('_', ' ').capitalize():<10} {format_money(getattr(summary, name), currency):>18}"
            )
        print(f"  {service.report_path(month)}")
        return 0
    except (mailer.EmailError, github.GitHubError, OSError) as error:
        print(error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
