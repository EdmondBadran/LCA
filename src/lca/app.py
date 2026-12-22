"""The program with screens: a small web server that only this computer can reach.

The browser is the window; every calculation happens here, with the same code as the command line.
"""

import contextlib
import json
import secrets
import tempfile
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from lca.form import (
    calculate_form,
    empty_form,
    inside,
    save_form,
    saved_studies,
    slim_study,
    study_to_form,
)
from lca.library import example_study, library_rows, library_sources
from lca.report import gather, page_environment, write_report
from lca.screening import write_workbook
from lca.study import STAGES, LcaError, load_study

PORT = 14044  # after the standard; another free port is used when it is taken
LARGEST_REQUEST = 5_000_000  # bytes; a study is a few thousand
REPORT_RUNS = 5000
EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # on Windows, reuse would let two programs share one port

    def __init__(self, folder: Path, port: int):
        super().__init__(("127.0.0.1", port), Handler)
        self.folder = folder
        # Other websites can send requests to this address, but cannot read the page, so they do
        # not know this word. Requests without it are refused.
        self.token = secrets.token_urlsafe(24)

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_port}/"


class Handler(BaseHTTPRequestHandler):
    server: Server

    def do_GET(self):
        if not self.from_this_computer():
            self.send(403, b"Refused", "text/plain")
        elif self.path == "/":
            nonce = secrets.token_urlsafe(16)
            page = render_page(self.server, nonce)
            self.send(200, page.encode("utf-8"), "text/html; charset=utf-8", nonce)
        else:
            self.send(404, b"Not found", "text/plain")

    def do_POST(self):
        token = self.headers.get("X-Token", "")
        if not self.from_this_computer() or not secrets.compare_digest(
            token.encode("utf-8", "replace"), self.server.token.encode()
        ):
            self.close_connection = True
            self.send(403, b"Refused", "text/plain")
            return
        action = ACTIONS.get(self.path)
        if action is None:
            self.send(404, b"Not found", "text/plain")
            return
        try:
            content, kind = action(self.server, self.read_request())
        except LcaError as error:
            self.send_json({"error": str(error)}, 400)
        except (OverflowError, ValueError, ZeroDivisionError):
            self.send_json({"error": "a number is too large or too small to calculate with"}, 400)
        except OSError as error:
            self.send_json({"error": f"{error.strerror or error}: {error.filename or ''}"}, 400)
        except Exception as error:  # noqa: BLE001  a fault of the program must not lose typed text
            print(f"unexpected problem in {self.path}: {error!r}", flush=True)
            self.send_json({"error": "the program made a mistake here; your text is still safe. "
                                     "Save the study and report the problem"}, 500)
        else:
            self.send(200, content, kind)

    def from_this_computer(self) -> bool:
        """Refuse other host names, which a website could point at this computer."""
        port = self.server.server_port
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def read_request(self) -> dict:
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > LARGEST_REQUEST:
            self.close_connection = True
            raise LcaError("this study is too large for the program")
        try:
            request = json.loads(self.rfile.read(int(size)))
        except (ValueError, RecursionError):
            request = None
        if not isinstance(request, dict) or not isinstance(request.get("form", {}), dict):
            raise LcaError("the program could not read this request")
        return request

    def send_json(self, value: dict, status: int = 200):
        self.send(status, as_json(value)[0], "application/json")

    def send(self, status: int, content: bytes, kind: str, nonce: str = ""):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         f"default-src 'none'; script-src 'nonce-{nonce or 'none'}'; "
                         "style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; "
                         "form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *_):
        """Keep the window quiet."""


def render_page(server: Server, nonce: str) -> str:
    start = {
        "token": server.token, "stages": STAGES, "empty": empty_form(), "library": library_rows(),
        "sources": library_sources(), "studies": saved_studies(server.folder),
        "folder": str(server.folder.resolve()),
    }
    return page_environment().get_template("app.html.j2").render(start=start, nonce=nonce)


def as_json(value: dict) -> tuple[bytes, str]:
    return json.dumps(value, allow_nan=False).encode("utf-8"), "application/json"


def calculate_request(server: Server, request: dict):
    return as_json(calculate_form(request.get("form", {})))


def save_request(server: Server, request: dict):
    place = save_form(request.get("form", {}), request.get("folder"), server.folder)
    return as_json({
        "folder": place.name, "path": str(place.resolve()), "studies": saved_studies(server.folder),
    })


def open_request(server: Server, request: dict):
    if request.get("example"):
        return as_json({"form": study_to_form(example_study()), "folder": None})
    place = inside(server.folder, request.get("folder"))
    study = load_study(place)
    note = ("The change log and benchmarks of this study stay in its folder. "
            "Only the command 'lca report' shows them.") if study.changes or study.benchmarks else ""
    return as_json({"form": study_to_form(study), "folder": place.name, "note": note})


def excel_request(server: Server, request: dict):
    study = slim_study(request.get("form", {}))
    with tempfile.TemporaryDirectory() as folder:
        path = write_workbook(study, gather(study, REPORT_RUNS), Path(folder) / "study.xlsx")
        return path.read_bytes(), EXCEL_TYPE


def report_request(server: Server, request: dict):
    study = slim_study(request.get("form", {}))
    with tempfile.TemporaryDirectory() as folder:
        path = write_report(study, Path(folder), REPORT_RUNS)
        return path.read_bytes(), "text/html; charset=utf-8"


ACTIONS = {
    "/calculate": calculate_request,
    "/save": save_request,
    "/open": open_request,
    "/excel": excel_request,
    "/report": report_request,
}


def start_server(folder: Path, port: int | None = None) -> Server:
    if port is not None and not 0 <= port <= 65535:
        raise LcaError("the port must be a number up to 65535")
    if port is not None:
        return Server(folder, port)
    try:
        return Server(folder, PORT)
    except OSError:
        return Server(folder, 0)


def run_app(folder: Path, port: int | None = None, browser: bool = True) -> None:
    with start_server(folder, port) as server:
        print(f"The program is open in your browser: {server.address}")
        print(f"Studies are saved in {folder.resolve()}")
        print("Keep this window open while you work. Close it to stop the program.", flush=True)
        if browser:
            webbrowser.open(server.address)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
