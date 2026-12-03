# Idea-to-Hardware Agent

Type a hardware idea; get a checked schematic, a placed and routed PCB, a two-part 3D-printable enclosure verified against the real
board, a gallery of product renders (glass, frosted, aluminium, plastic, many colours and angles) and a report. Runs autonomously or with
confirmation checkpoints.

```
prompt -> guardrails -> architect (LLM picks catalog blocks) -> validator/retry -> design IR
       -> KiCad schematic + ERC -> placement + Freerouting + DRC -> CadQuery enclosure + fit check -> Blender renders -> report
```

The language model **only chooses catalog blocks and parameters** (JSON). Deterministic tools do wiring, placement, routing, CAD and rendering,
and every stage is checked by a tool (ERC, DRC, solid-geometry fit). Diagram: `docs/architecture.svg`. Report: `docs/report.pdf`.

**Scope today:** ESP32-C3 boards with USB-C power, 3.3 V regulator, status LEDs, buttons and an I2C header (6 blocks). Anything outside
(battery, motors, audio, mains) is declined or built as the closest board with an explicit note. See *Limitations*.

## Quickstart (macOS, tested)

Prerequisites: [KiCad 10](https://www.kicad.org/) in `/Applications`, [Blender](https://www.blender.org/) in `/Applications`, Java 17+, Python 3.12 with
[uv](https://docs.astral.sh/uv/), and the Freerouting jar (`~/.cache/hwagent/freerouting-2.6.0.jar`, from the
[Freerouting releases](https://github.com/freerouting/freerouting/releases); override with `FREEROUTING_JAR`).

```bash
cd engine && uv sync
uv run hw doctor                 # checks tools, suppliers, which model keys are present
uv run hw design "A USB-powered ESP32 desk sensor with a green LED, a button and an I2C header" --auto --out out/demo
open out/demo/renders/index.html # browse every finish and angle
```

No API key? `hw design` degrades to a rule-based architect (flagged in the report) so the whole pipeline still runs.
Use `--gallery quick` (4 views per finish) or `--gallery none` for faster runs; the full gallery is 13 finishes x 10 views.

## Models: free options (keys live in a git-ignored `.env`)

```bash
cp .env.example .env     # then fill ONE key; never commit .env
```

| Provider | Variable | Example `HW_MODEL` |
|---|---|---|
| Groq | `GROQ_API_KEY` | `groq/llama-3.3-70b-versatile` |
| Google AI Studio | `GEMINI_API_KEY` | `gemini/gemini-2.5-flash` |
| OpenRouter (`:free` models) | `OPENROUTER_API_KEY` | `openrouter/meta-llama/llama-3.3-70b-instruct:free` |
| NVIDIA NIM | `NVIDIA_NIM_API_KEY` | `nvidia_nim/meta/llama-3.1-70b-instruct` |
| Local (Ollama) | `OLLAMA_API_BASE` | `ollama/llama3.1` |

`HW_MODEL` may be a comma list (fallback chain); `HW_MODEL_ARCHITECTURE` overrides one stage. Free tiers and model names change: check the provider's
dashboard. Prove a key works with `uv run hw doctor --ping`.

## Evaluate

```bash
uv run hw eval --system baseline          # 42 labelled cases, rule-based architect (no key needed)
uv run hw eval --system model             # same cases with your configured model -> eval/results/model.json
uv run hw eval --sweep                    # 26 block combinations through the full backend (no model)
python3 ../docs/build_report.py           # rebuilds docs/report.pdf from the result files
uv run pytest                             # unit + integration tests (need KiCad; Blender/Freerouting tests skip if absent)
```

## Commands

`hw design` (prompt to report) - `hw build` (design JSON to KiCad files) - `hw case` (enclosure) - `hw render` / `hw gallery` (renders) -
`hw plan` (BOM with cached supplier data) - `hw eval` - `hw doctor`.

## Guardrails (summary)

Input screening (empty/oversize/mains/medical/weapons), model refusal, whitelist validation of model output, sanitised text in generated files,
bounded retries with error feedback, degraded mode without a model, router retries, larger-board retry, specific failure messages. Details and the
tests that verify them: report section 4.

## Limitations (honest)

* Never fabricated or powered up: ERC/DRC/fit-clean is not proof the circuit works. ESP32 strapping pull-ups follow Espressif guidance from memory: check the datasheet.
* Enclosure part heights are estimates, not 3D-model heights; lid is friction-fit.
* Hard-coded macOS tool paths (marked `shortcut:` in code); Linux/Windows and Docker are not done.
* Mouser/DigiKey adapters are tested with mocked responses only; JLC/LCSC use unofficial endpoints that can change.
* The language-model path is tested with a stand-in model; evaluate your own model with `hw eval --system model`.
* Test set is small and team-written. No Gerber/JLCPCB export, costed options or web UI yet.

## Third-party software

KiCad (libraries CC-BY-SA with exception; GPL tools run as separate processes), Blender (GPL), Freerouting (GPL), CadQuery (Apache-2.0), LiteLLM (MIT).
This project: Apache-2.0 (`LICENSE`).
