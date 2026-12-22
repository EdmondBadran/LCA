"""The program's server: who may talk to it, and that every button gets what it needs."""

import http.client
import io
import json
import threading

import pytest
from openpyxl import load_workbook
from pytest import approx

from lca.app import ACTIONS, start_server
from lca.form import study_to_form
from lca.library import example_study
from lca.study import LcaError


@pytest.fixture
def server(tmp_path):
    running = start_server(tmp_path / "my-studies", 0)
    thread = threading.Thread(target=running.serve_forever, daemon=True)
    thread.start()
    yield running
    running.shutdown()
    running.server_close()


def ask(server, method, path, body=None, **headers):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=30)
    sent = {"X-Token": server.token, **{key.replace("_", "-"): v for key, v in headers.items()}}
    connection.request(method, path, body if isinstance(body, bytes) else json.dumps(body or {}), sent)
    answer = connection.getresponse()
    content = answer.read()
    connection.close()
    return answer, content


def test_only_this_computer_is_answered(server):
    assert server.server_address[0] == "127.0.0.1"
    assert ask(server, "GET", "/")[0].status == 200
    assert ask(server, "GET", "/", Host="evil.example")[0].status == 403
    assert ask(server, "POST", "/calculate", X_Token="guess")[0].status == 403
    assert ask(server, "POST", "/calculate", Host="evil.example")[0].status == 403
    for path in ("/../pyproject.toml", "/study.yaml", "/save"):
        assert ask(server, "GET", path)[0].status == 404


def test_the_page_is_self_contained(server):
    answer, content = ask(server, "GET", "/")
    page = content.decode("utf-8")
    assert "default-src 'none'" in answer.headers["Content-Security-Policy"]
    assert 'src="http' not in page and "<link" not in page and "@import" not in page
    screens = page.split('<script id="start"')[0] + page.split("</script>", 1)[1]
    assert "laptop" not in screens.lower()  # this is for any product; only sources may name one
    assert "compliant" not in page.lower() and "certified" not in page.lower()


def test_the_buttons(server):
    kettle = study_to_form(example_study())
    result = json.loads(ask(server, "POST", "/calculate", {"form": kettle})[1])
    assert result["stages"]["Use"] == approx(212.164295)

    saved = json.loads(ask(server, "POST", "/save", {"form": kettle, "folder": None})[1])
    opened = json.loads(ask(server, "POST", "/open", {"folder": saved["folder"]})[1])
    assert opened["form"]["lines"] == kettle["lines"]

    book = load_workbook(io.BytesIO(ask(server, "POST", "/excel", {"form": kettle})[1]), data_only=True)
    assert book["Results"]["A6"].value == approx(result["total"])
    report = ask(server, "POST", "/report", {"form": kettle})[1].decode("utf-8")
    assert "Boiling water" in report


@pytest.mark.parametrize(("path", "body"), [
    ("/calculate", b"not json"), ("/calculate", b"[]"), ("/calculate", {"form": 3}),
    ("/open", {"folder": "../.."}), ("/open", {"folder": "missing"}), ("/open", {"folder": 7}),
    ("/save", {"form": {}, "folder": "../x"}), ("/excel", {"form": {}}), ("/report", {"form": {}}),
])
def test_bad_requests_get_a_readable_answer(server, path, body):
    answer, content = ask(server, "POST", path, body)
    assert answer.status == 400
    assert json.loads(content)["error"]


def test_strange_values_do_not_stop_the_program(server):
    lines = [{"line_id": 1, "part": "A", "stage": "Use", "factor_id": "STEEL", "quantity": "1e308",
              "per": "year"}, {"line_id": None}, "text", {"line_id": [1], "quantity": {}}]
    form = {"lines": lines, "service_years": "1e300", "scenarios": [{"lines": 4}, 5], "goal": ["x"]}
    answer, content = ask(server, "POST", "/calculate", {"form": form})
    assert answer.status in (200, 400) and json.loads(content)
    assert ask(server, "POST", "/calculate", {"form": {}})[0].status == 200


def test_a_fault_in_the_program_is_reported(server, monkeypatch):
    def broken(*_):
        raise KeyError("oops")

    monkeypatch.setitem(ACTIONS, "/calculate", broken)
    answer, content = ask(server, "POST", "/calculate", {"form": {}})
    assert answer.status == 500 and "still safe" in json.loads(content)["error"]


def test_an_impossible_port_is_explained(tmp_path):
    with pytest.raises(LcaError, match="port"):
        start_server(tmp_path, 70000)
