import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from hwagent import converse, tools, web
from hwagent.cliview import Reporter
from hwagent.guardrails import Declined


def llm_says(*replies):
    r = list(replies)
    return lambda stage, msgs, **kw: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(r.pop(0) if len(r) > 1 else r[0]) if not isinstance(r[0], str) else (r.pop(0) if len(r) > 1 else r[0])))])


ASK = {"ready": False, "message": "Hi!", "questions": [{"q": "What should it do?", "options": ["Sense", "Light up"]}, {"q": "Which look?", "options": ["Glass", "Plastic"]}]}
READY = {"ready": True, "message": "I will design it.", "questions": []}


def test_a_greeting_gets_questions_and_a_detailed_request_does_not():
    r = converse.clarify([{"role": "user", "content": "hi"}], llm_says(ASK))
    assert not r["ready"] and len(r["questions"]) == 2 and r["questions"][0]["options"] == ["Sense", "Light up"]
    assert converse.clarify([{"role": "user", "content": "esp32 desk sensor with an LED"}], llm_says(READY))["ready"]


def test_it_never_interrogates_forever():
    hist = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "{}"}, {"role": "user", "content": "idk"}, {"role": "assistant", "content": "{}"}, {"role": "user", "content": "whatever"}]
    r = converse.clarify(hist, llm_says(ASK))  # the model keeps asking, but two rounds are the limit
    assert r["ready"] and r["questions"] == []


def test_unsafe_requests_are_declined_before_the_model_is_called():
    called = []
    with pytest.raises(Declined):
        converse.clarify([{"role": "user", "content": "a 230V mains dimmer"}], lambda *a, **k: called.append(1))
    assert not called


def test_garbled_model_output_is_retried_then_proceeds():
    r = converse.clarify([{"role": "user", "content": "x sensor"}], llm_says("not json at all", READY))
    assert r["ready"]
    r2 = converse.clarify([{"role": "user", "content": "x sensor"}], llm_says("garbage"))
    assert r2["ready"]  # never blocks the user on a model hiccup


def test_no_model_is_a_setup_message_not_a_crash():
    def down(*a, **k):
        raise ConnectionError("offline")
    with pytest.raises(tools.SetupError) as e:
        converse.clarify([{"role": "user", "content": "sensor"}], down)
    assert "sfp setup --keys" in e.value.fix


def test_answers_stay_attached_to_their_questions():
    b = converse.brief_from([{"role": "user", "content": "a sensor"}, {"role": "assistant", "content": "{}", "questions_text": "Which look?"}, {"role": "user", "content": "Glass"}])
    assert "a sensor" in b and "Glass  (answering: Which look?)" in b


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "ROOT", tmp_path)
    web.RUNS.clear()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def get(u):
    return urllib.request.urlopen(u, timeout=10)


def test_pages_assets_and_traversal(server):
    assert b"What shall" in get(server + "/").read() and get(server + "/web/app.js").status == 200
    for bad in ("/web/../web.py", "/runs/nope/x"):
        with pytest.raises(urllib.error.HTTPError) as e:
            get(server + bad)
        assert e.value.code in (403, 404)


def test_event_stream_replays_and_ends(server, tmp_path):
    run = web.Run("r1", tmp_path / "r1")
    run.out.mkdir()
    web.RUNS["r1"] = run
    run.emit("stage", id="schematic", state="start")
    run.emit("artifact", what="schematic", path="view/a.svg")  # a field called `what`, not `kind`: the event name stays intact
    run.done = True
    body = get(server + "/api/events/r1").read().decode()
    evs = [json.loads(l[5:]) for l in body.splitlines() if l.startswith("data:") and l != "data: {}"]
    assert [e["kind"] for e in evs] == ["stage", "artifact"] and evs[1]["what"] == "schematic" and "event: end" in body
    assert len((run.out / "events.jsonl").read_text().splitlines()) == 2
    assert web.load_run(run.out).events == run.events  # a finished run can be reopened later


def test_run_files_are_served_only_from_the_run_folder(server, tmp_path):
    run = web.Run("r2", tmp_path / "r2")
    (run.out / "view").mkdir(parents=True)
    (run.out / "view" / "a.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("nope")
    web.RUNS["r2"] = run
    assert get(server + "/runs/r2/view/a.svg").read() == b"<svg/>"
    with pytest.raises(urllib.error.HTTPError):
        get(server + "/runs/r2/../secret.txt")


def test_clarify_endpoint_reports_declines_and_setup_errors(server, monkeypatch):
    def post(body):
        return json.load(urllib.request.urlopen(urllib.request.Request(server + "/api/clarify", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=10))
    monkeypatch.setattr(web.converse, "clarify", lambda h: (_ for _ in ()).throw(Declined("not for me")))
    assert post({"history": []}) == {"declined": "not for me"}
    monkeypatch.setattr(web.converse, "clarify", lambda h: (_ for _ in ()).throw(tools.SetupError("No model.", "Run setup.")))
    assert "Run setup." in post({"history": []})["error"]


def test_terminal_reporter_records_events_for_the_web_replay(tmp_path):
    rep = Reporter(tmp_path)
    rep("stage", id="schematic", state="start")
    rep("artifact", what="schematic", path="a.svg")
    rep("stage", id="schematic", state="done", detail="ok")
    rep.stop()
    assert [json.loads(l)["kind"] for l in (tmp_path / "events.jsonl").read_text().splitlines()] == ["stage", "artifact", "stage"]


def test_page_can_start_a_new_project_and_drops_the_previous_run_stream():
    html, js = (web.STATIC / "index.html").read_text(), (web.STATIC / "app.js").read_text()
    assert 'id="new"' in html and "function newProject" in js  # a visible way back to the prompt, with state reset
    assert "es && es.close()" in js and "mine === es" in js  # the old run's EventSource can never feed the new run


def test_download_contains_only_finished_run_design_files(server, tmp_path):
    import io
    import zipfile

    run = web.Run("download-check", tmp_path)
    web.RUNS[run.id] = run
    endpoint = server + "/api/download/" + run.id
    with pytest.raises(urllib.error.HTTPError) as exc:
        get(endpoint)
    assert exc.value.code == 409
    (tmp_path / "board.kicad_pcb").write_bytes(b"board data")
    (tmp_path / ".env").write_bytes(b"local configuration")
    run.emit("done", out=str(tmp_path))
    with get(endpoint) as response:
        assert response.headers.get_content_type() == "application/zip"
        with zipfile.ZipFile(io.BytesIO(response.read())) as bundle:
            assert bundle.namelist() == ["board.kicad_pcb"]
            assert bundle.read("board.kicad_pcb") == b"board data"
