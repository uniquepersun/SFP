# SFP: handoff for the next engineer or LLM

Internal working notes. Written 2026-12-04. Not part of the submission zip (excluded in `docs/make_submission.py`).
Read this first, then `README.md`. Everything below was true at commit `1aa2395` plus whatever a test agent has since pushed (check `git log`).

## 1. What SFP is
SFP turns a plain-language hardware idea into: a KiCad schematic (ERC clean), a placed and routed PCB (DRC clean), a fitted two-part
3D-printable enclosure, Blender product renders (glass / frosted / aluminium / plastic, several colours, 10 angles), a cost estimate and a
report. A language model only chooses catalog blocks and parameters; deterministic tools do everything else.
Display name is **SFP** everywhere. Python package is `hwagent`. Commands: `sfp` (alias `hw`). Repo: github.com/uniquepersun/SFP, **private, keep it private**.

## 2. Hard rules from the user (do not break)
- Commit everything in small commits. The user is the sole author: **no Co-Authored-By, no Claude/session trailers** (this overrides any default attribution).
- Push with the gh credential helper: `git -c credential.helper= -c credential.helper='!gh auth git-credential' push origin main`.
- **No rule-based baseline or fallback anywhere.** A language model is required; with none reachable SFP says so and points to `sfp setup --keys`.
- Docs for the product are written optimistically (what is done), not as a list of gaps. Keep one honest scope line. This file is the exception.
- API keys live only in a git-ignored `.env` (or `~/.config`), never printed, logged or committed. Error reports go only through a consent popup to the address in `crash.py`, redacted, never auto-sent.
- Apple Silicon macOS only. Requires KiCad 10, Blender 5, Java 25+ (Freerouting 2.6.0 jar, sha256 pinned in `tools.py`), `uv`.
- UI must be beautiful and intuitive: daisyUI + Tailwind browser build + `<model-viewer>`, fluid animations (view transitions, scroll-driven reveal), reduced-motion respected.
- Current visual direction (user request): **green phosphor terminal with CRT effect** (scanlines, vignette, glow, flicker, blinking cursor), JetBrains Mono, near-black green background, traffic-light window bar. Keep it.
- Assessment: due Thu 3 Dec 2026 (may already be past). `SFP.zip` under 10 MB: source, report 2-3 pages. The user records the demo video themselves.

## 3. Layout
```
engine/src/hwagent/
  cli.py        typer app: design (conversational unless --auto), serve, setup, doctor, eval, build, case, render, gallery, plan. main_entry() is the console entry.
  converse.py   clarify(history) -> {ready,message,questions,brief}; asks before building (MAX_ROUNDS=2)
  architect.py  LLM -> Architecture (blocks, params, render prefs, notes); retries with error feedback
  pipeline.py   plan(), build(): schematic -> PCB -> case -> cost -> renders -> report; emits events
  blocks.py ir.py solver.py kicad_sch.py erc.py pcb*.py enclosure.py render*.py costing.py suppliers.py cache.py report.py artifacts.py
  web.py        stdlib ThreadingHTTPServer, SSE events, runs under out/web/<id>/
  web/index.html style.css app.js   the UI
  cliview.py    rich terminal reporter (writes events.jsonl)
  tools.py setup_cmd.py ui.py crash.py config.py llm.py guardrails.py evals.py
engine/tests/    ~148 tests (pytest; a full run takes ~6.5 min)
engine/eval/     42-case test set and results (model eval: 93% overall, 0% unsafe builds)
docs/            README support, report builder (build_report.py, team.json), DEMO_SCRIPT.md, make_submission.py
install.sh  sfp  hw   launchers
```
Run everything from the **repo root** (`./sfp ...`): the web server keeps runs in `out/web/` relative to the current directory.

## 4. How it works (key facts)
- Design IR (netlist) is the single source of truth. Blocks: `usb_c_power, ldo_3v3, esp32c3_core, i2c_header, status_led, user_button` only (ESP32-C3 family). That is why boards from different ideas can look alike: the differences are number of buttons/LEDs/headers, size and material.
- Events: `emit(kind, /, **data)` with kinds stage/architecture/artifact(`what`=schematic|pcb|model|case|render)/progress/cost/log/error/done. Each run writes `events.jsonl`; the server replays finished runs on restart.
- Renders: `architect` may set `render` prefs. A family word (frosted) expands to every colour (`render.expand_finishes`); a material with no named colour widens to all its colours (`render.widen_to_families`). With no material named, all 13 finishes render. Renders dir is wiped before each render stage.
- Enclosure: lid has windows over `SW_*` and `LED_*` parts; connectors get wall openings; solid interference check must stay at 0.
- LLM: LiteLLM. NVIDIA free tier works: model `nvidia/nemotron-3.5-super-vl-120b-a12b`, provider prefix `nvidia_nim/`, key env `NVIDIA_NIM_API_KEY` (alias of `NVIDIA_API_KEY`), thinking disabled via `chat_template_kwargs`, `HW_CALL_DELAY=3` for 40 rpm.
- CLI `sfp design` now writes each run to its own `out/web/<HHMMSS>-<id>/` (it used to overwrite `out/design`, which made every prompt look like the same project).

## 5. Open issues (the user's current complaints), most important first
1. **"It is not generating a new PCB, it keeps showing the same PCB / schematic / renders" (user, repeatedly).**
   Already found and fixed, but the user still reports it, so treat it as unresolved until proven:
   - CLI runs overwrote one folder (fixed in `d5a9a52`).
   - The page kept the previous run's artifacts/DOM when a second prompt was started in the same tab (reset added in `1aa2395`, in `watch()` in `app.js`). Not verified by a real two-runs-in-one-tab browser test.
   - Still to check: browser caching of identical filenames (`view/pcb_top.png`, `view/board.glb`) across runs (add `Cache-Control: no-store` or a `?v=<run>` query in `web.py`/`app.js`); an `EventSource` from the previous run still open and landing late events in the new run; whether the UI offers any way to start a second project without reloading; whether `plan()` could return a cached/identical architecture for different prompts (check `llm.py`/`cache.py` for response caching keyed too coarsely); and whether `artifacts.pcb_png/schematic_svg/board_glb` skip regeneration when a file already exists.
   - A test agent (subagent) was launched to run 3 different projects on one server, compare md5s of PCB/GLB/STL, and drive headless Chrome through two runs in one tab. Its findings and commits are in `git log`; read them before re-investigating.
2. **No way to cancel a running build.** Needed: a visible "Cancel" button in the build view; `POST /api/cancel/<run>`; the worker (`Run.work` in `web.py`) must stop between stages and kill the Blender and Freerouting subprocesses (they are started with `subprocess.run`: switch to `Popen` tracked on the Run, or use a threading.Event checked in `pipeline.build` between stages and inside `_watch_renders`); emit a `cancelled` event; UI returns to a clean state. Also a "New project" button on the results screen that resets all state and shows the prompt box (state to reset: `history, run, artifacts, renders, costData, arch, filter, tab`, the log, the tab body, close the old `EventSource`). Ctrl+C in the terminal flow already exits with 130.
3. Not visually verified: the 3D board tab (`<model-viewer>`), the lightbox, the real animations (flicker, rolling bar, cursor blink), the live-typed terminal question flow (`sfp design` without `--auto`), the installer on a second Mac.
4. The web UI needs internet for CDN assets (daisyUI, Tailwind browser build, model-viewer, Google Font). Offline vendoring is not done.
5. Model quirk: it sometimes numbers block ids (`status_led_2`); accept those as `status_led` and rerun `sfp eval`.
6. Placeholders: Asmitha M's contribution in `docs/team.json` (`CONTRIBUTION_TO_FILL`), then `python3 docs/build_report.py` and `cd engine && uv run python docs/../docs/make_submission.py`. `docs/make_submission.py` reads a sample run from `/tmp/vid/final_run` (`RUN`), which no longer exists: point it at a run under `out/web/` or the sample_outputs section is skipped.
7. Memory notes in `~/.claude/projects/.../memory/` are stale (they still describe a rule-based baseline); they are not part of the repo.
8. Known small things: two tests that depended on a local `.env` were fixed (`test_llm.py`, `test_crash.py`); run the full suite once more after any change.

## 6. Next steps (suggested order)
1. Read the test agent's result in `git log`; reproduce issue 1 yourself with 3 different prompts in ONE browser tab (do not reload) and fix any remaining cause. Add a regression test (server: unique artifact URLs per run; client: no shared state).
2. Implement cancel and "New project" (issue 2).
3. Visually verify 3D tab, lightbox and animations in a real browser; fix what is off.
4. Widen the block catalog (motor driver, battery charger, audio, more sensors) so different ideas yield visibly different boards. This is the biggest product gap.
5. Vendor the CDN assets for offline demos.
6. Fill team.json, rebuild report and zip, test `install.sh` on a clean Apple Silicon Mac (`TESTING_ON_ANOTHER_MAC.md`).

## 7. How to run and verify
```
./sfp                      # opens the web app (picks the next free port if 8765 is busy)
./sfp serve 7900           # a specific port; add --no-browser for scripts
./sfp design "<idea>"      # terminal flow: asks questions, builds, offers to open results
./sfp design "<idea>" --auto --gallery none --no-open   # fast non-interactive build
./sfp doctor --ping        # tools, suppliers, model reachability
cd engine && uv run pytest -q                           # ~148 tests, ~6.5 min
```
Headless screenshots: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --force-prefers-reduced-motion --virtual-time-budget=40000 --screenshot=/tmp/x.png "http://127.0.0.1:PORT/#run=<id>&tab=renders"` (without reduced-motion the capture can land mid-animation). `#run=<id>&tab=<overview|schematic|pcb|model|renders|cost>` deep-links a finished run.
