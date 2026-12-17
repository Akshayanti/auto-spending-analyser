"""The app's pages, served only to this computer."""

import io
import json
import os
import threading
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, List
from urllib.parse import urlsplit

from flask import (
    Flask,
    Response,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

from .. import github, mailer
from ..banks import READERS
from ..categories import BUILT_IN, CategoryRules, normalise
from ..money import SYMBOLS, format_money, month_name
from ..service import Service

APP_NAME = "auto-spending-analyser"
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
EMAIL_SERVERS = {
    "gmail.com": ("smtp.gmail.com", 465),
    "googlemail.com": ("smtp.gmail.com", 465),
    "icloud.com": ("smtp.mail.me.com", 587),
    "me.com": ("smtp.mail.me.com", 587),
    "seznam.cz": ("smtp.seznam.cz", 465),
    "email.cz": ("smtp.seznam.cz", 465),
    "yahoo.com": ("smtp.mail.yahoo.com", 465),
}


def create_app(service: Service, on_quit: Callable[[], None] = lambda: None) -> Flask:
    app = Flask(__name__)
    app.secret_key = os.urandom(32)
    app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024
    app.jinja_env.filters.update(money=format_money, month_name=month_name)
    sign_in = github.SignIn()

    @app.before_request
    def only_this_computer() -> None:
        """Stop other websites from reading or changing data through the browser."""
        if urlsplit(f"//{request.host}").hostname not in LOCAL_HOSTS:
            abort(403)
        origin = request.headers.get("Origin")
        if request.method != "GET" and origin and urlsplit(origin).netloc != request.host:
            abort(403)

    @app.before_request
    def first_run() -> Any:
        allowed = {
            "setup",
            "finish_setup",
            "folders",
            "restore",
            "ping",
            "static",
            "quit_app",
            "github_start",
            "github_finish",
        }
        if not service.machine.set_up and request.endpoint not in allowed:
            return redirect(url_for("setup"))
        return None

    @app.context_processor
    def shared() -> Dict[str, Any]:
        notices = list(service.notices)
        service.notices.clear()
        return {"notices": notices, "banks": [b.name for b in READERS]}

    @app.get("/ping")
    def ping() -> Response:
        return jsonify(app=APP_NAME)

    # --- first run ------------------------------------------------------------

    @app.get("/setup")
    def setup() -> str:
        home = Path.home()
        suggestions = [
            str(home / n) for n in ("Downloads", "Desktop", "Documents") if (home / n).is_dir()
        ]
        return render_template(
            "setup.html",
            data_folder=service.machine.data_folder,
            suggestions=suggestions,
            currencies=["CZK", *SYMBOLS],
            github_ready=github.is_installed(),
        )

    @app.post("/setup")
    def finish_setup() -> Any:
        form = request.form
        data_folder = Path(form["data_folder"]).expanduser()
        watch_folder = form.get("watch_folder", "")
        problem = _folder_problem(data_folder, watch_folder)
        if problem:
            flash(problem, "error")
            return redirect(url_for("setup"))
        try:
            service.use_folder(data_folder)
        except OSError:
            flash("That data folder cannot be used. Choose another one.", "error")
            return redirect(url_for("setup"))
        settings = service.store.settings()
        settings.currency = form.get("currency", settings.currency)
        _read_email(form, settings)
        service.store.save_settings(settings)
        service.machine.watch_folder = watch_folder
        service.machine.set_up = True
        service.machine.save()
        service.check_watch_folder()
        if form.get("next") == "github":
            return redirect(url_for("settings") + "#github")
        return redirect(url_for("home"))

    @app.get("/folders")
    def folders() -> Response:
        """List folders, because a browser cannot tell the app a folder's path."""
        path = Path(request.args.get("path") or Path.home()).expanduser()
        try:
            children = sorted(
                (p for p in path.iterdir() if p.is_dir() and not p.name.startswith(".")),
                key=lambda p: p.name.casefold(),
            )
        except OSError:
            path, children = Path.home(), []
        return jsonify(
            path=str(path),
            parent=str(path.parent),
            folders=[{"name": p.name, "path": str(p)} for p in children],
        )

    # --- months ---------------------------------------------------------------

    @app.get("/")
    def home() -> str:
        ledger = service.store.load()
        months = [
            {
                "summary": ledger.summary(m),
                "unbalanced": any(s.is_balanced is False for s in ledger.statements_for(m)),
            }
            for m in ledger.months
        ]
        return render_template(
            "home.html",
            months=months,
            currency=ledger.settings.currency,
            watch_folder=service.machine.watch_folder,
            month_count=len(months),
        )

    @app.get("/news")
    def news() -> Response:
        """Lets an open page notice statements added from the watched folder."""
        return jsonify(waiting=bool(service.notices))

    @app.post("/import")
    def import_statements() -> Any:
        files = [
            (f.filename or "file", f.read()) for f in request.files.getlist("files") if f.filename
        ]
        results = service.import_files(files)
        added = [r for r in results if r.statement and not r.already_imported]
        if added:
            flash(f"Added {len(added)} statement{'s' if len(added) > 1 else ''}.", "success")
        repeated = sum(r.already_imported for r in results)
        if repeated:
            flash(
                f"{repeated} already added before, so nothing changed for {'those' if repeated > 1 else 'it'}.",
                "info",
            )
        for r in results:
            if r.error:
                flash(f"{r.filename}: {r.error}", "error")
        if not results:
            flash("Choose at least one PDF statement.", "info")
        return redirect(url_for("home"))

    @app.get("/month/<month>")
    def month_page(month: str) -> str:
        ledger = service.store.load()
        if month not in ledger.months:
            abort(404)
        position = ledger.months.index(month)
        return render_template(
            "month.html",
            month=month,
            summary=ledger.summary(month),
            transactions=ledger.transactions_in(month),
            statements=ledger.statements_for(month),
            settings=ledger.settings,
            categories=ledger.rules.names,
            newer=ledger.months[position - 1] if position else None,
            older=ledger.months[position + 1] if position + 1 < len(ledger.months) else None,
        )

    @app.post("/month/<month>/category")
    def change_category(month: str) -> Any:
        data = request.get_json()
        try:
            service.set_category(month, data["id"], data["category"], bool(data["always"]))
        except (KeyError, ValueError):
            abort(400)
        return jsonify(ok=True)

    @app.get("/month/<month>/report")
    def view_report(month: str) -> Any:
        try:
            path = service.report_path(month)
        except ValueError:
            abort(404)
        if not path.exists():
            service.write_reports()
        if not path.exists():
            abort(404)
        return send_file(path, as_attachment="download" in request.args)

    @app.post("/month/<month>/email")
    def email_report(month: str) -> Any:
        try:
            recipient = service.email_report(month)
            flash(f"Report sent to {recipient}.", "success")
        except mailer.EmailError as error:
            flash(str(error), "error")
        return redirect(url_for("month_page", month=month))

    # --- categories -----------------------------------------------------------

    @app.get("/categories")
    def categories() -> str:
        rules = service.store.rules()
        names = [n for n in rules.names if n not in BUILT_IN or rules.keywords.get(n)]
        return render_template(
            "categories.html", rules=rules, names=names, all_names=rules.names, built_in=BUILT_IN
        )

    @app.post("/categories")
    def save_categories() -> Any:
        data = json.loads(request.form["data"])
        keywords: Dict[str, List[str]] = {}
        renamed: Dict[str, str] = {}
        for item in data["categories"]:
            name = " ".join(str(item["name"]).split())
            if not name:
                continue
            words = [w.strip() for w in str(item["keywords"]).replace("\n", ",").split(",")]
            keywords.setdefault(name, []).extend(w for w in words if w)
            if item.get("was") and item["was"] != name:
                renamed[item["was"]] = name
        payees = {
            p["payee"]: renamed.get(p["category"], p["category"])
            for p in data["payees"]
            if p["category"]
        }
        with service.lock:
            service.store.save_rules(CategoryRules(keywords, payees))
            corrections = service.store.corrections()
            service.store.save_corrections({k: renamed.get(v, v) for k, v in corrections.items()})
            service.write_reports()
        flash("Categories saved and all reports updated.", "success")
        return redirect(url_for("categories"))

    # --- settings -------------------------------------------------------------

    @app.get("/settings")
    def settings() -> str:
        repository = github.DataRepository(service.store.folder)
        return render_template(
            "settings.html",
            settings=service.store.settings(),
            machine=service.machine,
            has_password=bool(service.store.email_password()),
            currencies=["CZK", *SYMBOLS],
            github_installed=github.is_installed(),
            repository=repository.name if repository.is_connected else "",
        )

    @app.post("/settings")
    def save_settings() -> Any:
        form = request.form
        with service.lock:
            current = service.store.settings()
            try:
                current.large_transaction = max(0.0, float(form["large_transaction"]))
                current.history_months = min(60, max(1, int(form["history_months"])))
                current.max_transfer_days = min(31, max(0, int(form["max_transfer_days"])))
            except ValueError:
                flash("Please use plain numbers.", "error")
                return redirect(url_for("settings"))
            current.currency = form["currency"]
            current.also_show = form.getlist("also_show")
            current.accounts = {
                number.strip(): {
                    "name": name.strip(),
                    "kind": "savings" if kind == "savings" else "current",
                }
                for number, name, kind in zip(
                    form.getlist("account_number"),
                    form.getlist("account_name"),
                    form.getlist("account_kind"),
                )
                if number.strip()
            }
            _read_email(form, current)
            watch_folder = form.get("watch_folder", "")
            problem = _folder_problem(service.store.folder, watch_folder)
            if problem:
                flash(problem, "error")
                return redirect(url_for("settings"))
            service.store.save_settings(current)
            service.machine.watch_folder = watch_folder
            service.machine.save()
            service.write_reports()
        flash("Settings saved and all reports updated.", "success")
        return redirect(url_for("settings"))

    def _read_email(form: Any, current: Any) -> None:
        current.email_from = form.get("email_from", "").strip()
        current.email_to = form.get("email_to", "").strip()
        current.email_automatically = "email_automatically" in form
        known = EMAIL_SERVERS.get(current.email_from.rpartition("@")[2].lower())
        server, port = form.get("email_server", "").strip(), form.get("email_port", "")
        if server and port.isdigit():
            current.email_server, current.email_port = server, int(port)
        elif known:
            current.email_server, current.email_port = known
        password = form.get("email_password", "").strip()
        if password:
            # Google shows app passwords in groups of four; the spaces are not part of it.
            is_gmail = current.email_server == "smtp.gmail.com"
            service.store.save_email_password(password.replace(" ", "") if is_gmail else password)

    def _folder_problem(data_folder: Path, watch_folder: str) -> str:
        if not watch_folder:
            return ""
        watched = Path(watch_folder).expanduser().resolve()
        if not watched.is_dir():
            return "The folder to watch does not exist."
        data = data_folder.expanduser().resolve()
        if watched == data or data in watched.parents:
            return "Watch a different folder from the one the app keeps its data in."
        return ""

    @app.post("/settings/test-email")
    def test_email() -> Any:
        try:
            recipient = mailer.send(
                service.store.settings(),
                service.store.email_password(),
                "Auto Spending Analyser is connected",
                "<p>Email works. Your spending reports will arrive like this.</p>",
            )
            flash(f"Test email sent to {recipient}.", "success")
        except mailer.EmailError as error:
            flash(str(error), "error")
        return redirect(url_for("settings") + "#email")

    # --- another computer -----------------------------------------------------

    @app.get("/backup")
    def backup() -> Any:
        return send_file(
            io.BytesIO(service.store.create_backup()),
            as_attachment=True,
            download_name=f"spending-backup-{date.today()}.zip",
        )

    @app.post("/restore")
    def restore() -> Any:
        upload = request.files.get("backup")
        try:
            if not upload or not upload.filename:
                raise ValueError("Choose a backup file first.")
            with service.lock:
                if request.form.get("data_folder"):
                    service.use_folder(Path(request.form["data_folder"]).expanduser())
                service.store.restore_backup(upload.stream)  # type: ignore[arg-type]
                service.write_reports()
            service.machine.set_up = True
            service.machine.save()
        except (ValueError, OSError) as error:
            flash(str(error), "error")
            return redirect(request.referrer or url_for("home"))
        flash(
            "Your backup is restored. For safety the email password is not included, so add it again in Settings.",
            "success",
        )
        return redirect(url_for("home"))

    @app.post("/github/start")
    def github_start() -> Response:
        try:
            if github.username():
                return jsonify(signed_in=True)
            return jsonify(code=sign_in.start(), url="https://github.com/login/device")
        except github.GitHubError as error:
            return jsonify(error=str(error))

    @app.post("/github/finish")
    def github_finish() -> Response:
        """Asked repeatedly until the person has typed the code on github.com."""
        if not github.username():
            return jsonify(waiting=True)
        repository = github.DataRepository(service.store.folder)
        try:
            with service.lock:
                repository.connect()
                service.write_reports()
        except github.GitHubError as error:
            return jsonify(error=str(error))
        flash(f"Connected. Your data is saved privately in {repository.name}.", "success")
        return jsonify(done=True)

    @app.post("/github/save")
    def github_save() -> Any:
        try:
            with service.lock:
                github.DataRepository(service.store.folder).save()
                service.write_reports()
            flash("Saved to GitHub.", "success")
        except github.GitHubError as error:
            flash(str(error), "error")
        return redirect(request.referrer or url_for("home"))

    @app.post("/quit")
    def quit_app() -> str:
        # After this reply has reached the browser.
        threading.Timer(0.5, on_quit).start()
        return render_template("quit.html")

    @app.errorhandler(404)
    def not_found(_: Exception) -> Any:
        return (
            render_template("message.html", title="Page not found", text="There is nothing here."),
            404,
        )

    @app.errorhandler(500)
    def broken(_: Exception) -> Any:
        return (
            render_template(
                "message.html",
                title="Something went wrong",
                text="Your data is safe. Go back and try again.",
            ),
            500,
        )

    app.add_template_global(normalise, "normalise")
    return app
