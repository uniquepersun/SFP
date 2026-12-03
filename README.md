# SFP

**Type a hardware idea. Get a checked schematic, a routed PCB, a 3D-printable enclosure verified against the real board, a gallery of
product renders, and a report.** SFP runs autonomously or with confirmation checkpoints, and works without any paid service.

```
prompt -> guardrails -> architect (LLM picks catalog blocks) -> validator/retry -> design IR
       -> KiCad schematic + ERC -> placement + Freerouting + DRC -> CadQuery enclosure + fit check -> Blender renders -> report
```

The language model **only chooses catalog blocks and parameters** (JSON). Deterministic tools do the wiring, placement, routing, CAD and rendering,
and every stage is checked by a tool (ERC, DRC, solid-geometry fit). Diagram: [`docs/architecture.svg`](docs/architecture.svg).

**Scope today:** ESP32-C3 boards with USB-C power, a 3.3 V regulator, status LEDs, buttons and an I2C header (6 building blocks). Requests outside
that (battery, motors, audio, mains voltage) are declined, or built as the closest board with an explicit note.

## Quickstart (macOS, Apple Silicon)

```bash
git clone https://github.com/uniquepersun/SFP && cd SFP
./install.sh            # finds what is installed, installs what is missing (Homebrew or official downloads), helps add an API key
./sfp doctor            # shows where KiCad, Blender, Java 25+ and the router were found
./sfp design "A USB-powered ESP32 desk sensor with a green LED, a button and an I2C header" --auto
open out/design/renders/index.html
```

`./install.sh --dry-run` shows what it would do without changing anything. Required: **KiCad 10, Blender 5, Java 25 or newer** (a private Java is
downloaded if yours is older) and the Freerouting router (downloaded and checksum-verified). Tools can live anywhere: SFP finds them through Spotlight,
Homebrew and standard folders, or you can point to them with `HW_KICAD_APP`, `HW_BLENDER_APP`, `HW_JAVA`, `FREEROUTING_JAR`.
The short command `hw` is the same as `sfp`.

No API key? SFP falls back to a rule-based architect (flagged in the report). `--gallery quick` makes runs faster.

If something goes wrong you get a plain explanation and what to do, never a stack trace. For unexpected problems a window offers to open an **email draft**
to the maintainer with a redacted report (no API keys, user name, home path or prompt). Nothing is ever sent unless you press Send.
Only Apple Silicon is tested: see [`TESTING_ON_ANOTHER_MAC.md`](TESTING_ON_ANOTHER_MAC.md).

## Language models (free options; keys stay in a private file)

```bash
./sfp setup --keys       # a window asks for the key and saves it privately (or copy .env.example to .env by hand)
```

| Provider | Variable | Example `HW_MODEL` |
|---|---|---|
| Groq | `GROQ_API_KEY` | `groq/llama-3.3-70b-versatile` |
| Google AI Studio (Gemini) | `GEMINI_API_KEY` | `gemini/gemini-2.5-flash` |
| OpenRouter (`:free` models) | `OPENROUTER_API_KEY` | `openrouter/meta-llama/llama-3.3-70b-instruct:free` |
| NVIDIA NIM | `NVIDIA_NIM_API_KEY` | `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` |
| Local (Ollama) | `OLLAMA_API_BASE` | `ollama/llama3.1` |

`HW_MODEL` can be a comma list (a fallback chain). Free tiers and model names change: check the provider. Test a key with `./sfp doctor --ping`.

## What it produces

Schematic and PCB (KiCad), enclosure (STEP and STL), a **cost estimate** (BOM priced from cached JLC/LCSC data at 1, 10 and 100 boards, plus printed-enclosure material cost; clearly labelled an estimate, never fatal if offline), and a render gallery: when your prompt names no look, SFP renders glass, frosted, aluminium and plastic
finishes in several colours from every corner, side, top and bottom, with an HTML index. Ask for a look and it renders only that.

## Evaluation (measured, see [`engine/eval`](engine/eval))

| Check | Result |
|---|---|
| Test set | 42 labelled cases: normal, edge, failure, adversarial, paraphrase |
| Unsafe request built (mains, medical, weapons, injection) | **0%** |
| Backend sweep, 26 boards (17-36 parts), placed + autorouted | **26 of 26** pass ERC, DRC and the enclosure fit check |
| Rule-based baseline on the test set | 79% overall, 98% design-vs-decline accuracy, 22% on paraphrased prompts |
| Language model (Nemotron 3.5 Super, NVIDIA free tier) | **93% overall**, 97% requirement satisfaction, 0% unsafe builds, 0% false refusals, **89% on paraphrased prompts** (baseline: 22%); 19 distinct designs all pass ERC, DRC and fit. Weak spots: numbered block names it kept inventing (2 errors), an unrequested LED on a minimal board |
| Automated tests | all passing (`cd engine && uv run pytest`) |

The evaluation found and fixed real bugs (an intermittent router crash, thin tracks, a dense board that would not route, a colour-word misreading).
Reproduce: `./sfp eval --system baseline`, `./sfp eval --sweep`, `cd engine && uv run pytest`.

## Commands

`design` (prompt to report) - `build` (design JSON to KiCad files) - `case` (enclosure) - `render` / `gallery` (renders) - `plan` (BOM with cached supplier data) -
`eval` - `doctor` - `setup`.

## Guardrails

Input screening (empty, oversized, mains, medical, weapons), model refusal, whitelist validation of model output, sanitised text in generated files, bounded retries
with error feedback, a degraded mode without a model, router retries, a larger-board retry, specific failure messages, and secrets kept out of reports and the repo.

## Limitations (honest)

* The boards were never fabricated: passing ERC, DRC and the fit check is not proof a circuit works. The ESP32 strapping pull-ups follow Espressif's guidance from memory: check the datasheet.
* Enclosure part heights are estimates; the lid is friction-fit; the schematic connects parts by net labels and is not hand-arranged.
* macOS on Apple Silicon only. The installer was verified here with simulated clean setups, not on a fresh Mac.
* Mouser and DigiKey adapters are tested with mocked responses only; JLC and LCSC use unofficial endpoints that can change.
* The language-model path is tested with a stand-in model. The test set is small and written by the team.

## Remaining work

Evaluate real models; more building blocks (RP2040, battery and charger, motor driver, audio); PCB-fabrication and CNC pricing, Gerber/JLCPCB export; datasheet-grounded checks;
real part heights from 3D models; a web interface; Intel/Linux support.

## Third-party software and license

SFP is Apache-2.0 ([`LICENSE`](LICENSE)). It drives KiCad (libraries CC-BY-SA with exception), Blender (GPL) and Freerouting (GPL) as separate programs,
and uses CadQuery (Apache-2.0) and LiteLLM (MIT). Authors: Abhay Pratap Singh Tomar, Asmitha M.
