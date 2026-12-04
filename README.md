# SFP · From prompt to prototype

[Watch the demo video (MP4)](https://media.githubusercontent.com/media/uniquepersun/SFP/main/AI%20Project%20Demo%20Video.mp4)

Describe a device and SFP builds a design you can inspect. The agent chooses a controller, circuit blocks, board proportions and enclosure finish. KiCad generates the schematic and routed PCB, CadQuery fits the enclosure around the board, and Blender renders the assembly.

[![Watch the SFP project demo — black aluminium temperature monitor](docs/screenshots/hero.jpg)](https://media.githubusercontent.com/media/uniquepersun/SFP/main/AI%20Project%20Demo%20Video.mp4)

[GitHub repository](https://github.com/uniquepersun/SFP) · [Project report](docs/report.pdf)

## Explore two completed builds

| Brief | What the agent built | Design files |
|---|---|---|
| A wide USB-C board that measures its own PCB temperature, with one status LED | A 21-part ESP32-C3 board with an NTC divider and green indicator in a black aluminium enclosure. KiCad recorded zero ERC and DRC errors. The fit check measured zero solid interference. | [Schematic](docs/temperature_board/pcb_temperature_wide_usbc_board.kicad_sch) · [PCB](docs/temperature_board/pcb_temperature_wide_usbc_board.kicad_pcb) · [3D board](docs/temperature_board/board.glb) · [STEP and STL](docs/temperature_board/) |
| A wired desktop shortcut button | A Raspberry Pi Pico carrier with native USB, a button and a status LED. The model chose black plastic and a recessed lid groove. | [Editable design and renders](docs/sample_outputs/) · [Build report](docs/sample_outputs/report.md) |

![Temperature-board schematic](docs/temperature_board/pcb_temperature_wide_usbc_board.svg)

## The temperature board in SFP

**Isometric enclosure**

![Isometric enclosure](docs/screenshots/iso.jpg)

**Interactive 3D board**

![Interactive 3D board](docs/screenshots/board.jpg)

**Parts and quantity pricing**

![Parts and quantity pricing](docs/screenshots/cost.jpg)

**Front connector opening**

![Front connector opening](docs/screenshots/front.jpg)

**Live build transcript**

![Live build transcript](docs/screenshots/terminal.jpg)

**Product render gallery**

![Product render gallery](docs/screenshots/gallery.jpg)

## Run locally

```bash
git clone https://github.com/uniquepersun/SFP && cd SFP
./install.sh        # one command: finds or installs everything, helps you add a free API key
./sfp               # opens the SFP web app in your browser
```

## What SFP does

| | |
|---|---|
| **Talks first, builds second** | Vague idea? SFP asks 1 to 3 smart questions with tappable answers. A clear brief goes straight to a plan. |
| **Real electronics** | KiCad schematic with automatic electrical-rule checks, annealing placement, Freerouting autorouting and a ground pour, checked against design rules. |
| **Enclosure that fits** | Two-part CadQuery case built from the real board outline, connector cut-outs at the real positions, and a solid-geometry check against every part. STEP and STL for 3D printing. |
| **Product renders** | Blender Cycles renders: glass, frosted, aluminium and plastic in many colours, from every corner, side, top and bottom. |
| **Cost estimate** | Parts priced from live JLC/LCSC data at 1, 10 and 100 boards, plus printed-enclosure material cost. |
| **Live everything** | Verbose terminal progress with bars, and a web app that streams each stage and shows the schematic, PCB, interactive 3D board, renders and cost as they appear. |
| **Any model you like** | Groq, Google AI Studio, OpenRouter, NVIDIA NIM, Claude, OpenAI or a local model: one line to switch. Free tiers work. |
| **Safe by design** | The model only picks from a catalog of vetted blocks. Mains-voltage, medical and weapons requests are declined; catalog validation restricts the model to supported design choices. |

## The web app

`./sfp` starts a local server and opens the browser. Type your idea, answer SFP's questions, and watch seven stages light up (architecture, schematic, PCB, enclosure, pricing,
renders, report) while the results fill in: zoomable schematic, PCB, a rotatable 3D board, the render gallery with finish filters and a lightbox, and the cost breakdown.
Built with daisyUI and modern CSS: view transitions, scroll-driven reveals, reduced-motion support.

## In the terminal

```bash
./sfp design                       # SFP asks what to build, then asks what it needs
./sfp design "A USB-powered ESP32 desk sensor with a green LED, a button and an I2C header"
```

Live stage list with progress bars, every decision printed as it is made, and at the end an offer to open the results in the web app. `--auto` skips the questions.

## Recorded ESP32-C3 evaluation

| | |
|---|---|
| Labelled test set | 42 cases in the earlier evaluation: ordinary, vague, multilingual, unsafe and prompt-injection requests |
| Overall pass rate with the language model (Nemotron 3.5 Super, free tier) | **93%** |
| Requirement satisfaction (LEDs, buttons, I2C, requested look) | **97%** |
| Paraphrased, Spanish and French requests | **89%** |
| Unsafe requests built | **0%** |
| Valid requests wrongly declined | **0%** |
| Designs through the real backend (19 distinct boards) | **100%** pass electrical rules, design rules and enclosure fit |
| Backend stress test: 26 boards, 17 to 36 parts | **26 of 26** clean |

## How it works

```
idea -> conversation -> guardrails -> architect (LLM picks catalog blocks) -> validator with retries -> design IR
     -> KiCad schematic + ERC -> placement + Freerouting + DRC -> CadQuery enclosure + fit check -> cost -> Blender renders -> report
```

The model chooses building blocks and parameters only. Deterministic tools do the wiring, placement, routing, CAD and rendering, and KiCad and CadQuery report electrical, board-layout and mechanical checks.
Architecture diagram: [`docs/architecture.svg`](docs/architecture.svg).

## Setup

Needs macOS on Apple Silicon with KiCad 10, Blender 5, Java 25+ and the Freerouting router. `./install.sh` checks what you have, uses Homebrew when present or the official
downloads otherwise, lets you pick the install folder, and finds tools wherever they live. `./sfp doctor` shows the state of everything; `./sfp setup --keys` adds a free API key
(a window asks for it; it is stored privately and never printed). Details for testing on another Mac: [`TESTING_ON_ANOTHER_MAC.md`](TESTING_ON_ANOTHER_MAC.md).

| Provider | Variable | Example `HW_MODEL` |
|---|---|---|
| NVIDIA NIM | `NVIDIA_NIM_API_KEY` (or `NVIDIA_API_KEY`) | `nvidia_nim/nvidia/nemotron-3.5-super-vl-120b-a12b` |
| Groq | `GROQ_API_KEY` | `groq/llama-3.3-70b-versatile` |
| Google AI Studio | `GEMINI_API_KEY` | `gemini/gemini-2.5-flash` |
| OpenRouter | `OPENROUTER_API_KEY` | `openrouter/meta-llama/llama-3.3-70b-instruct:free` |

## Commands

`sfp` (web app) - `design` - `serve` - `build` - `case` - `render` / `gallery` - `plan` - `eval` - `doctor` - `setup`. `hw` is a short alias of `sfp`.

## Privacy and safety

Keys live in a git-ignored private file and are never printed or sent anywhere except the provider you chose. If something unexpected fails, SFP explains it in plain words and can open
an email draft with a redacted report (no keys, user name, home path or prompt); nothing is sent unless you press Send.

## Scope

SFP designs USB-C powered ESP32-C3 boards and micro-USB carrier boards for the original Raspberry Pi Pico (RP2040) with LEDs, buttons, onboard PCB temperature sensing, and headers for I²C or 3.3 V analog modules. Describe the intended use and the model chooses the proportions, corner radius, lid detailing, finish, lighting and camera views. You can also specify any of these in the brief. When a required circuit is outside the catalog, the planner explains the missing capability. For a carrier board, specify which external module you intend to connect.

## License and credits

Apache-2.0 ([`LICENSE`](LICENSE)). Built by Abhay Pratap Singh Tomar and Asmitha M on KiCad, CadQuery, Blender, Freerouting, LiteLLM and daisyUI.
